#!/usr/bin/env python3
"""Inspect, preview, apply, repair or roll back a kit installation."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
import install as installer
from rollback import default_home_dir, ROOT, KitError, read_json, rollback_from_journal
from verify_setup import verify


def git(*args):
    try:
        result = subprocess.run(["git", "--no-optional-locks", "-C", str(ROOT), *args],
                                capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise KitError("GIT_UNAVAILABLE") from error
    if result.returncode:
        raise KitError("GIT_COMMAND_FAILED")
    return result.stdout.strip()


def git_succeeds(*args):
    try:
        return subprocess.run(["git", "--no-optional-locks", "-C", str(ROOT), *args],
                              capture_output=True, timeout=180).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as error:
        raise KitError("GIT_UNAVAILABLE") from error


def ref_exists(ref):
    return git_succeeds("show-ref", "--verify", "--quiet", ref)


def is_ancestor(older, newer):
    return git_succeeds("merge-base", "--is-ancestor", older, newer)


def current_state(home):
    path = home / "kit-state.json"
    if path.exists():
        return read_json(path)
    receipts = sorted((home / "kit-receipts").glob("*.receipt.json"), reverse=True)
    for path in receipts:
        receipt = read_json(path)
        journal = Path(receipt.get("journal", ""))
        if receipt.get("ok") and journal.is_file() and read_json(journal).get("status") != "rolled_back":
            transaction = read_json(journal)
            external = any(".external" in item.get("target", "")
                           for item in transaction.get("links", []))
            return {"kitVersion": "1.0.0", "packs": receipt.get("packs", ["core"]),
                    "externalSkillsEnabled": receipt.get("externalSkillsEnabled", external),
                    "disableAutoArchive": receipt.get("disableAutoArchive",
                        transaction.get("owned", {}).get("autoArchive") is not None),
                    "managed": {"providers": receipt.get("providers", []),
                                "profileIds": [p["id"] for p in receipt.get("profiles", [])],
                                "localSkills": sorted({i["skill"] for i in transaction.get("links", [])
                                                       if ".external" not in i.get("target", "")}),
                                "externalSkills": sorted({i["skill"] for i in transaction.get("links", [])
                                                          if ".external" in i.get("target", "")})}}
    config = read_json(home / "config.json") if (home / "config.json").exists() else {}
    installed = any(p.get("id", "").startswith("kit_")
                    for p in config.get("daemon", {}).get("agentProfiles", []))
    return {"kitVersion": "1.0.0" if installed else None, "packs": ["core"]}


def inherit(args, state):
    args = copy.copy(args)
    args.packs = args.packs if args.packs is not None else ",".join(state.get("packs", ["core"]))
    for key, stored in (("install_external_skills", "externalSkillsEnabled"),
                        ("disable_auto_archive", "disableAutoArchive")):
        if getattr(args, key) is None:
            setattr(args, key, state.get(stored, False))
    args.check_external_skills = args.install_external_skills
    return args


def target_json(ref, path):
    return json.loads(git("show", ref + ":" + path)) if ref else read_json(ROOT / path)


def inspect(args, state):
    head = git("rev-parse", "HEAD")
    if args.fetch:
        raise KitError("READONLY_FETCH_REFUSED")
    target = args.to
    lock = target_json(target, "kit.lock.json")
    profiles = target_json(target, "config/agent-profiles.template.json")
    agy_template = (target_json(target, "config/agy-permissions.template.json")
                    if not target or git_succeeds("cat-file", "-e", target + ":config/agy-permissions.template.json")
                    else None)
    agy_plan = installer.agy_settings_plan(
        Path(args.paseo_home).expanduser().resolve(), Path(args.home_dir).expanduser().resolve(),
        state.get("managed", {}), agy_template) if agy_template is not None else []
    workers = target_json(target, "config/worker-providers.template.json")
    config_path = Path(args.paseo_home) / "config.json"
    config = read_json(config_path) if config_path.exists() else {}
    existing = {p["id"]: p for p in config.get("daemon", {}).get("agentProfiles", [])}
    names = list(dict.fromkeys(part.strip() for part in args.packs.split(",") if part.strip()))
    if not names or any(n not in lock["packs"] for n in names):
        raise KitError("INVALID_PACKS")
    packs = [lock["packs"][n] for n in names]
    external = installer.locked_external(packs, args.install_external_skills)
    local = sorted({s for p in packs for s in p["localSkills"]})
    desired = {p["id"] for p in profiles}
    obsolete = set(lock.get("deprecatedProfileIds", [])) | {
        p for p in state.get("managed", {}).get("profileIds", []) if p.startswith("kit_") and p not in desired}
    broken = []
    for relative in installer.SKILL_ROOTS.values():
        directory = Path(args.home_dir) / relative
        if directory.is_dir():
            broken.extend(str(p) for p in directory.iterdir() if p.is_symlink() and not p.exists())
    for item in installer.antigravity_profile_skill_links(
            Path(args.paseo_home).expanduser(), Path(args.home_dir).expanduser()):
        path = Path(item["path"])
        if path.is_symlink() and not path.exists():
            broken.append(str(path))
    try:
        verification = verify(args)
    except KitError as error:
        verification = {"ok": False, "errors": [str(error)]}
    old_skills = set(state.get("managed", {}).get("localSkills", []) + state.get("managed", {}).get("externalSkills", []))
    skills = set(local) | {s["name"] for s in external}
    configured = config.get("agents", {}).get("providers", {})
    return {"ok": True, "status": "plan" if args.plan or args.dry_run else "checked",
            "fromVersion": state.get("kitVersion"), "toVersion": lock["kitVersion"],
            "repository": {"commit": head, "tag": git("tag", "--points-at", "HEAD"),
                           "clean": not bool(git("status", "--porcelain"))},
            "profiles": {"add": sorted(desired - existing.keys()),
                         "update": [p["id"] for p in profiles if p["id"] in existing and any(existing[p["id"]].get(k) != v for k, v in p.items())],
                         "remove": sorted(obsolete & existing.keys())},
            "providers": {"add": sorted(workers.keys() - configured.keys()),
                          "update": sorted(k for k in workers if k in configured and any(configured[k].get(f) != v for f, v in workers[k].items())),
                          "remove": sorted(set(lock.get("deprecatedProviders", [])) & configured.keys())},
            "skills": {"add": sorted(skills - old_skills), "update": sorted(skills & old_skills),
                       "remove": sorted(old_skills - skills | set(lock.get("deprecatedSkills", [])))},
            "externalCache": [{"skill": s["name"], "hit": installer.cache_valid(
                installer.cache_path(Path(args.paseo_home), s), [s])} for s in external],
            "agySettings": installer.agy_plan_summary(agy_plan),
            "brokenLinks": sorted(broken), "verification": verification}


def cleanup(home, keep):
    """Retain rollback dependencies recursively, then remove unreferenced cache trees."""
    journals = sorted((home / "kit-receipts").glob("*.journal.json"), reverse=True)
    protected = set()
    cache_references = set()
    visited = set()
    def references(value):
        if isinstance(value, dict):
            for v in value.values():
                references(v)
        elif isinstance(value, list):
            for v in value:
                references(v)
        elif isinstance(value, str):
            path = Path(value)
            if path.is_absolute() and path.is_relative_to(home / "kit-cache/external"):
                parts = path.relative_to(home / "kit-cache/external").parts
                if parts:
                    cache_references.add(parts[0])
            if path.is_absolute() and path.is_relative_to(home / "kit-receipts") and path.is_file():
                protected.add(path)
                if path not in visited and path.suffix == ".json":
                    visited.add(path)
                    references(read_json(path))
    references(read_json(home / "kit-state.json"))
    for path in journals[:keep]:
        references(str(path))
    for path in (home / "kit-receipts").iterdir():
        if path not in protected and (path.name.endswith((".journal.json", ".receipt.json", ".config.bak.json"))
                or (".agy-" in path.name and path.name.endswith(".bak"))):
            path.unlink()
    # Current links and retained journals both keep a cache alive.
    state = read_json(home / "kit-state.json")
    for relative in installer.SKILL_ROOTS.values():
        directory = Path(state["homeDir"]) / relative
        if directory.is_dir():
            for path in directory.iterdir():
                if path.is_symlink():
                    references(str(path.resolve()))
    cache = home / "kit-cache/external"
    if cache.is_dir():
        for path in cache.iterdir():
            if path.is_dir() and not path.is_symlink() and path.name not in cache_references:
                shutil.rmtree(path)


def run(args):
    if args.home_dir is None:
        args.home_dir = default_home_dir(args.paseo_home)
    home = Path(args.paseo_home).expanduser().resolve()
    state = current_state(home)
    args = inherit(args, state)
    if args.check or args.plan or args.dry_run:
        return inspect(args, state)
    if args.rollback:
        candidates = [Path(h["journal"]) for h in reversed(state.get("history", []))]
        candidates += sorted((home / "kit-receipts").glob("*.journal.json"), reverse=True)
        for path in dict.fromkeys(candidates):
            if path.exists() and read_json(path).get("status") != "rolled_back":
                return rollback_from_journal(path, paseo_bin=args.paseo_bin, probe_script=args.probe_script)
        raise KitError("NO_ROLLBACK_HISTORY")
    if args.apply or args.repair:
        installer.require_runtime(args.paseo_bin)
    previous = git("rev-parse", "HEAD")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    previous_ref = branch if branch != "HEAD" else previous
    switched = False
    moved_branch = None
    created_branch = None

    def restore_checkout():
        nonlocal switched, moved_branch, created_branch
        if moved_branch:
            # Detach before restoring: the moved branch may also be the original branch.
            git("checkout", "--detach", previous)
            git("branch", "-f", moved_branch[0], moved_branch[1])
        if switched or moved_branch:
            git("checkout", previous_ref)
        if created_branch:
            git("branch", "-D", created_branch)
        switched = False
        moved_branch = None
        created_branch = None

    def require_clean():
        if git("status", "--porcelain"):
            raise KitError("DIRTY_REPO")

    try:
        origin = git_succeeds("remote", "get-url", "origin") if args.apply else False
        if args.apply and args.to:
            local_branch = ref_exists("refs/heads/" + args.to)
            resolved = git_succeeds("rev-parse", "--verify", args.to + "^{commit}")
            if not args.no_fetch and origin and (args.fetch or not resolved or local_branch):
                require_clean()
                git("fetch", "--tags", "origin")
            remote = "refs/remotes/origin/" + args.to
            if (not git_succeeds("rev-parse", "--verify", args.to + "^{commit}")
                    and ref_exists(remote)):
                require_clean()
                git("checkout", "-b", args.to, remote)
                created_branch = args.to
                switched = True
            else:
                target = git("rev-parse", "--verify", args.to + "^{commit}")
                if local_branch and ref_exists(remote) and target != git("rev-parse", remote):
                    if is_ancestor(target, remote):
                        require_clean()
                        git("checkout", args.to)
                        switched = True
                        moved_branch = (args.to, target)
                        git("merge", "--ff-only", remote)
                    elif not is_ancestor(remote, target):
                        raise KitError("NON_FAST_FORWARD")
                if not switched and target != previous:
                    require_clean()
                    git("checkout", args.to)
                    switched = True
        elif args.apply and not args.no_fetch and branch != "HEAD" and origin:
            if args.fetch:
                git("fetch", "--tags", "origin")
                fetched = True
            else:
                fetched = git_succeeds("fetch", "--tags", "origin")
            remote = "refs/remotes/origin/" + branch
            if fetched and ref_exists(remote) and previous != git("rev-parse", remote):
                if is_ancestor(previous, remote):
                    require_clean()
                    moved_branch = (branch, previous)
                    git("merge", "--ff-only", remote)
                elif not is_ancestor(remote, previous):
                    raise KitError("NON_FAST_FORWARD")
        if args.apply and not args.skip_tests:
            # Capture output: fixtures can contain sensitive config and must not reach stdout.
            tests = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s",
                                    str(ROOT / "tests"), "-p", "test_kit_scripts.py", "-v"],
                                   capture_output=True, timeout=600, cwd=ROOT)
            if tests.returncode:
                raise KitError("PREFLIGHT_TESTS_FAILED")
        # Use the checked-out target's installer, not modules imported before checkout.
        command = [sys.executable, "-B", str(ROOT / "scripts/install.py"), "--verify", "--json",
                   "--paseo-home", str(home), "--home-dir", args.home_dir, "--cwd", args.cwd,
                   "--packs", args.packs, "--paseo-bin", args.paseo_bin, "--probe-script", args.probe_script]
        if args.install_external_skills:
            command.append("--install-external-skills")
        if args.disable_auto_archive:
            command.append("--disable-auto-archive")
        result = subprocess.run(command, capture_output=True, text=True, timeout=900)
        try:
            receipt = json.loads(result.stdout)
        except ValueError as error:
            raise KitError("INSTALL_INVALID_RESPONSE") from error
        if not receipt.get("ok"):
            restore_checkout()
            return {"ok": False, "status": "upgrade_rolled_back" if receipt.get("rollback", {}).get("ok") else "upgrade_failed",
                    "error": receipt.get("error", "INSTALL_FAILED"), "installation": receipt,
                    "previousRef": previous_ref, "previousCommit": previous}
        cleanup(home, args.keep_history)
        return {"ok": True, "status": "repaired" if args.repair else "upgraded",
                "previousRef": previous_ref, "previousCommit": previous, "installation": receipt}
    except (KitError, OSError, ValueError, subprocess.TimeoutExpired):
        restore_checkout()
        raise


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group(required=True)
    for name in ("check", "plan", "dry-run", "apply", "repair", "rollback"):
        action.add_argument("--" + name, action="store_true")
    p.add_argument("--to")
    p.add_argument("--fetch", action="store_true", help="Explicit network fetch (writes Git metadata)")
    p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--skip-tests", action="store_true")
    p.add_argument("--keep-history", type=int, default=5)
    defaults = installer.parser().parse_args([])
    for name in ("paseo-home", "home-dir", "cwd", "paseo-bin", "probe-script"):
        p.add_argument("--" + name, default=getattr(defaults, name.replace("-", "_")))
    p.add_argument("--packs")
    p.add_argument("--install-external-skills", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--disable-auto-archive", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(lock_file=str(ROOT / "kit.lock.json"))
    return p


def main():
    args = parser().parse_args()
    try:
        if args.keep_history < 1:
            raise KitError("INVALID_KEEP_HISTORY")
        receipt = run(args)
    except (KitError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        receipt = {"ok": False, "status": "preflight_failed",
                   "error": str(error) if isinstance(error, KitError) else type(error).__name__}
    print(json.dumps(receipt, ensure_ascii=False, indent=None if args.json else 2))
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
