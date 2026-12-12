#!/usr/bin/env python3
"""Install the selected kit packs with private journals and owned-item rollback."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

from rollback import default_paseo_home, default_home_dir, agent_tools_enabled
from rollback import (DEFAULT_PROBE, ROOT, KitError, command_json, private_json, probe,
                      read_json, reload_daemon, rollback_from_journal, snapshot,
                      validated_write)

from rollback import (AGY_BUCKETS, AGY_SCALARS, agy_settings_targets, read_agy_settings,
                      render_agy_rules, private_bytes)

PROVIDER_CLIS = {"antigravity": "agy", "codex": "codex", "grok": "grok"}

SKILL_ROOTS = {"codex": ".codex/skills", "antigravity": ".gemini/config/skills",
               "grok": ".grok/skills"}
LEGACY_PROFILE_NAMES = ("Orchestrator", "Orchestrator-Carbon", "Developer", "Validator")
FAIL_STEPS = ("after_backup", "after_providers_write", "after_reload1", "after_probe",
              "after_profiles_write", "after_reload2", "after_skills_link", "after_agy_settings_write")


def validate_skill_name(name):
    if (not isinstance(name, str) or not name or name != name.strip()
            or "/" in name or "\\" in name or "\x00" in name or name in (".", "..")
            or Path(name).is_absolute() or Path(name).parts != (name,)):
        raise KitError("INVALID_SKILL_NAME")


def selected_packs(csv, lock_path=None):
    lock = read_json(lock_path if lock_path is not None else ROOT / "kit.lock.json")
    names = list(dict.fromkeys(part.strip() for part in csv.split(",") if part.strip()))
    if not names or any(name not in lock["packs"] for name in names):
        raise KitError("INVALID_PACKS")
    packs = [lock["packs"][name] for name in names]
    for pack in packs:
        for name in pack["localSkills"]:
            validate_skill_name(name)
        for skill in pack["externalSkills"]:
            validate_skill_name(skill.get("name"))
    return names, packs


def locked_external(packs, enabled):
    if not enabled:
        return []
    skills = [skill for pack in packs for skill in pack["externalSkills"]]
    for skill in skills:
        commit, subdir = skill.get("pinnedCommit"), skill.get("skillSubdir")
        if (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", commit)
                or not isinstance(subdir, str) or not subdir.strip() or "\x00" in subdir
                or Path(subdir).is_absolute() or ".." in Path(subdir).parts
                or skill.get("lockStatus") != "pinned"):
            raise KitError("EXTERNAL_SKILL_NOT_LOCKED")
    return skills


def link_plan(home, skills, owned_roots=None):
    for name in skills:
        validate_skill_name(name)
    roots = [root.resolve() for root in (ROOT, *(owned_roots or ()))]
    plan = []
    for cli, relative in SKILL_ROOTS.items():
        for name, source in skills.items():
            target = home / relative / name
            previous = {"kind": "absent"}
            status = "linked"
            if target.is_symlink():
                previous = {"kind": "symlink", "target": os.readlink(target)}
                if not any(target.resolve().is_relative_to(root) for root in roots):
                    status = "preserved_external_symlink"
            elif target.exists():
                status = "preserved_host_dir" if target.is_dir() else "preserved_host_file"
            plan.append({"cli": cli, "skill": name, "path": str(target), "target": str(source),
                         "previous": previous, "status": status})
    return plan


def antigravity_profile_skill_links(paseo_home, home_dir, owned_roots=None):
    profiles_root = paseo_home / "plugin-data/antigravity-accounts/profiles"
    if not profiles_root.is_dir():
        return []
    source = home_dir / ".gemini/config/skills"
    roots = [root.resolve() for root in (source, *(owned_roots or ()))]
    links = []
    for profile_dir in sorted(profiles_root.iterdir()):
        if profile_dir.is_symlink() or not profile_dir.is_dir():
            continue
        kit_home = profile_dir / "kit-home"
        if kit_home.is_symlink() or not kit_home.is_dir():
            continue
        target = kit_home / ".gemini/config/skills"
        previous = {"kind": "absent"}
        status = "linked"
        if target.is_symlink():
            previous = {"kind": "symlink", "target": os.readlink(target)}
            if not any(target.resolve().is_relative_to(root) for root in roots):
                status = "preserved_external_symlink"
        elif target.exists():
            status = "preserved_host_dir" if target.is_dir() else "preserved_host_file"
        links.append({"cli": "antigravity-profile:" + profile_dir.name, "skill": "skills",
                      "path": str(target), "target": str(source), "previous": previous,
                      "status": status})
    return links


def provider_catalog(capabilities):
    return {item["provider"]: item for item in capabilities.get("providers", [])}


def thinking_ids(model):
    if "thinkingOptionIds" in model:
        return model["thinkingOptionIds"]
    values = model.get("thinkingOptions", [])
    if isinstance(values, str):
        return [part.strip() for part in values.split(",")
                if part.strip() and part.strip().lower() != "none"]
    return [item["id"] if isinstance(item, dict) else item for item in values]


def valid_thinking(profile, model):
    ids = thinking_ids(model)
    thinking = profile.get("thinkingOptionId")
    return (thinking in ids) if ids else (thinking is None)


def provider_ready(provider, capabilities, available_clis):
    measured = provider_catalog(capabilities).get(provider, {})
    return (available_clis.get(PROVIDER_CLIS.get(provider), True)
            and measured.get("enabled") is True
            and measured.get("status") in ("ready", "available")
            and not measured.get("error"))


def require_runtime(paseo_bin):
    if shutil.which(paseo_bin) is None or shutil.which("node") is None:
        raise KitError("CLI_MISSING")


def probe_cli_models(providers, home, paseo_bin, available_clis):
    catalogs = {}
    for provider in dict.fromkeys(providers):
        catalogs[provider] = []
        if not available_clis.get(PROVIDER_CLIS.get(provider), True):
            continue
        try:
            catalogs[provider] = command_json(
                [paseo_bin, "provider", "models", provider, "--thinking", "--json", "--home", home],
                "MODEL_CATALOG")
        except KitError:
            pass
    return catalogs


def profile_readiness(profile, capabilities, cli_models=None, template=None, available_clis=None):
    catalog = provider_catalog(capabilities)
    provider = catalog.get(profile["provider"], {})
    reasons = []
    if available_clis is not None and not available_clis.get(PROVIDER_CLIS.get(profile["provider"]), True):
        reasons.append("cli_missing")
    if (not capabilities.get("daemonReachable") or not provider.get("enabled")
            or provider.get("status") not in ("ready", "available") or provider.get("error")):
        reasons.append("provider_unavailable")
    model = next((item for item in provider.get("models", []) if item["id"] == profile.get("model")), None)
    if model is None:
        reasons.append("model_unverified")
    elif not valid_thinking(profile, model):
        reasons.append("thinking_unverified")
    modes = [mode["id"] for mode in provider.get("modes", [])]
    mode = profile.get("modeId")
    if template and template.get("modeId"):
        mode_unverified = mode != template["modeId"] or mode not in modes
    else:
        mode_unverified = bool(mode) and mode not in modes
    if mode_unverified:
        reasons.append("mode_unverified")
    if cli_models is not None and profile["provider"] in cli_models:
        measured = cli_models[profile["provider"]]
        match = next((m for m in measured if m["id"] == profile.get("model")), None)
        if match is None or not valid_thinking(profile, match):
            reasons.append("cli_catalog_unverified")
    return {"id": profile["id"], "provider": profile["provider"],
            "status": "pending_enable" if reasons else "enabled", "reasons": reasons}


def measured_profiles(templates, capabilities, cli_models, available_clis=None):
    profiles = copy.deepcopy(templates)
    catalog = provider_catalog(capabilities)
    for profile in profiles:
        modes = [item["id"] for item in catalog.get(profile["provider"], {}).get("modes", [])]
        if profile.get("modeId") not in modes:
            profile.pop("modeId", None)
        if profile["id"] == "kit_researcher_grok":
            profile.pop("modeId", None)
    summaries = [profile_readiness(p, capabilities, cli_models, template=template, available_clis=available_clis)
                 for p, template in zip(profiles, templates)]
    return profiles, summaries


def make_parents(directory, journal, journal_path):
    missing = []
    while not directory.exists():
        missing.append(directory)
        directory = directory.parent
    for path in reversed(missing):
        journal["createdParents"].append(str(path))
        private_json(journal_path, journal)
        path.mkdir(mode=0o700)


def cache_path(home, skill):
    digest = hashlib.sha256(skill["repo"].encode("utf-8")).hexdigest()
    return home / "kit-cache" / "external" / f"{digest[:16]}-{skill['pinnedCommit'][:12]}"


def cache_valid(path, skills):
    if not path.is_dir():
        return False
    try:
        head = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=30)
        branch = subprocess.run(["git", "-C", str(path), "symbolic-ref", "-q", "HEAD"],
                                capture_output=True, timeout=30)
        return (head.returncode == 0 and head.stdout.strip() == skills[0]["pinnedCommit"]
                and branch.returncode == 1 and all(
                    (path / s["skillSubdir"]).resolve().is_relative_to(path.resolve())
                    and (path / s["skillSubdir"] / "SKILL.md").is_file() for s in skills))
    except (OSError, subprocess.TimeoutExpired):
        return False


def download_external(skills, home):
    """Validate each shared immutable checkout before reuse or atomic publication."""
    groups = {}
    for skill in skills:
        groups.setdefault((skill["repo"], skill["pinnedCommit"]), []).append(skill)
    result = {}
    for (repo, commit), group in groups.items():
        checkout = cache_path(home, group[0])
        if not cache_valid(checkout, group):
            checkout.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            temporary = Path(tempfile.mkdtemp(prefix=".fetch-", dir=checkout.parent))
            try:
                for arguments in (["git", "clone", "--no-checkout", "--", repo, str(temporary)],
                                  ["git", "-C", str(temporary), "checkout", "--detach", commit]):
                    try:
                        completed = subprocess.run(arguments, capture_output=True, timeout=180)
                    except (OSError, subprocess.TimeoutExpired) as error:
                        raise KitError("EXTERNAL_FETCH_UNAVAILABLE") from error
                    if completed.returncode:
                        raise KitError("EXTERNAL_FETCH_FAILED")
                if not cache_valid(temporary, group):
                    raise KitError("EXTERNAL_SKILL_SUBDIR_INVALID")
                if checkout.exists():
                    # Keep the invalid checkout until the replacement is validated.
                    displaced = temporary.parent / (temporary.name + ".old")
                    os.replace(checkout, displaced)
                    try:
                        os.replace(temporary, checkout)
                    except OSError:
                        os.replace(displaced, checkout)
                        raise
                    shutil.rmtree(displaced)
                else:
                    os.replace(temporary, checkout)
            finally:
                if temporary.exists():
                    shutil.rmtree(temporary)
        result.update({s["name"]: (checkout / s["skillSubdir"]).resolve() for s in group})
    return result


def agy_settings_plan(home, home_dir, managed, template=None):
    template = template or read_json(ROOT / "config/agy-permissions.template.json")
    previous = {item["path"]: item["rules"] for item in managed.get("agySettings", [])}
    plan = []
    # Complete preflight before creating receipts, directories or any config.
    for path in agy_settings_targets(home, home_dir):
        current, raw = read_agy_settings(path)
        rules = render_agy_rules(template, home, home_dir, path)
        result = copy.deepcopy(current)
        scalars = {}
        for key in AGY_SCALARS:
            if key not in template:
                continue
            if not (key == "toolPermission" and current.get(key) == "strict"):
                result[key] = template[key]
            scalars[key] = {"present": key in current, "previous": current.get(key),
                            "installed": result.get(key),
                            "changed": key not in current or current.get(key) != result.get(key)}
        permissions = result.setdefault("permissions", {})
        added, removed = {}, {}
        old = previous.get(str(path), {})
        for key in AGY_BUCKETS:
            existing = permissions.get(key, [])
            retired = set(old.get(key, [])) - set(rules[key])
            removed[key] = [{"index": i, "value": rule} for i, rule in enumerate(existing) if rule in retired]
            kept = [rule for rule in existing if rule not in retired]
            added[key] = [rule for rule in rules[key] if rule not in kept]
            permissions[key] = list(dict.fromkeys(kept + rules[key]))
        plan.append({"path": str(path), "existed": raw is not None,
                     "previousMode": stat.S_IMODE(path.stat().st_mode) if raw is not None else None,
                     "previousMtimeNs": path.stat().st_mtime_ns if raw is not None else None,
                     "previousAtimeNs": path.stat().st_atime_ns if raw is not None else None,
                     "previousPermissions": "permissions" in current,
                     "previousBuckets": list(current.get("permissions", {})),
                     "added": added, "removed": removed, "rules": rules, "scalars": scalars,
                     "afterHash": hashlib.sha256(json_bytes(result)).hexdigest(),
                     "data": result, "raw": raw})
    return plan


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def agy_plan_summary(plan):
    return [{"path": item["path"], "existed": item["existed"],
             "scalarsUpdated": sorted(k for k, v in item.get("scalars", {}).items() if v.get("changed")),
             "permissionsRepair": item["previousMode"] != 0o600,
             "added": {key: len(value) for key, value in item["added"].items()},
             "removed": {key: len(value) for key, value in item["removed"].items()}}
            for item in plan]


def install(args):
    if args.home_dir is None:
        args.home_dir = default_home_dir(args.paseo_home)
    names, packs = selected_packs(args.packs, args.lock_file)
    external = locked_external(packs, args.install_external_skills)  # Before any writes.
    home, home_dir = Path(args.paseo_home).expanduser().resolve(), Path(args.home_dir).expanduser().resolve()
    config_path = home / "config.json"
    config = read_json(config_path) if config_path.exists() else {}
    workers = read_json(ROOT / "config/worker-providers.template.json")
    templates = read_json(ROOT / "config/agent-profiles.template.json")
    local = list(dict.fromkeys(skill for pack in packs for skill in pack["localSkills"]))
    skills = {name: ROOT / "skills" / name for name in local}
    if any(not (source / "SKILL.md").is_file() for source in skills.values()):
        raise KitError("LOCAL_SKILL_MISSING")
    lock = read_json(args.lock_file)
    state_path = home / "kit-state.json"
    previous_state = read_json(state_path) if state_path.exists() else None
    managed = (previous_state or {}).get("managed", {})
    agy_plan = agy_settings_plan(home, home_dir, managed)
    owned_roots = [home / "kit-receipts", home / "kit-cache"]
    if (previous_state or {}).get("repoPath"):
        owned_roots.append(Path(previous_state["repoPath"]))
    if previous_state is None:
        for path in sorted((home / "kit-receipts").glob("*.journal.json"), reverse=True):
            old_journal = read_json(path)
            if old_journal.get("status") != "rolled_back":
                if old_journal.get("probeScript"):
                    owned_roots.append(Path(old_journal["probeScript"]).parents[1])
                break
    links = link_plan(home_dir, skills, owned_roots)
    remove_ids = {part.strip() for part in args.remove_profile_ids.split(",") if part.strip()}
    deprecated_ids = set(lock.get("deprecatedProfileIds", []))
    current_ids = {p["id"] for p in templates}
    remove_ids.update(deprecated_ids)
    remove_ids.update(i for i in managed.get("profileIds", []) if i.startswith("kit_") and i not in current_ids)
    obsolete = set(lock.get("deprecatedSkills", []))
    obsolete.update(set(managed.get("localSkills", []) + managed.get("externalSkills", []))
                    - set(skills) - {s["name"] for s in external})
    for item in link_plan(home_dir, {n: ROOT / "skills" / n for n in obsolete}, owned_roots):
        if item["status"] == "linked" and item["previous"]["kind"] == "symlink":
            item["action"] = "unlink"
            links.append(item)
    profile_owned_roots = []
    if (previous_state or {}).get("homeDir"):
        profile_owned_roots.append(Path(previous_state["homeDir"]) / ".gemini/config/skills")
    profile_links = antigravity_profile_skill_links(home, home_dir, profile_owned_roots)
    links.extend(profile_links)
    available_clis = {cli: shutil.which(cli) is not None for cli in PROVIDER_CLIS.values()}
    core_ready = any(available_clis.values())
    receipt = {"ok": True, "status": "ready" if core_ready else "CORE_NOT_READY",
               "paseoHome": str(home), "packs": names, "coreReady": core_ready,
               "agySettings": agy_plan_summary(agy_plan),
               "externalSkillsEnabled": args.install_external_skills,
               "disableAutoArchive": args.disable_auto_archive,
               "injectIntoAgents": config.get("daemon", {}).get("mcp", {}).get("injectIntoAgents"),
               "agentToolsEnabled": agent_tools_enabled(config.get("daemon", {}), None),
               "providers": list(workers), "profiles": [{"id": p["id"], "status": "pending_probe"} for p in templates],
               "skills": [{k: item[k] for k in ("cli", "skill", "path", "status")} for item in links]}
    if args.dry_run:
        receipt.update(dryRun=True, externalSkills=[item["name"] for item in external],
                       replaceLegacyProfiles=args.replace_legacy_profiles,
                       removeProfileIds=sorted(remove_ids),
                       disableAutoArchive=args.disable_auto_archive)
        return receipt

    require_runtime(args.paseo_bin)
    deprecated_providers = set(lock.get("deprecatedProviders", []))
    old_providers = config.get("agents", {}).get("providers", {})
    for worker, parent in (("antigravity-worker", "antigravity"), ("grok-worker", "grok")):
        environment = old_providers.get(parent, {}).get("env")
        if worker in workers and environment:
            workers[worker]["env"] = copy.deepcopy(environment)
    old_profiles = config.get("daemon", {}).get("agentProfiles", [])
    ids = {p["id"] for p in templates}
    ids.update(remove_ids)
    legacy_names = {p["name"] for p in templates} | set(LEGACY_PROFILE_NAMES)
    if args.replace_legacy_profiles:
        ids.update(p["id"] for p in old_profiles if p.get("name") in legacy_names)
    absent_containers = []
    for parts in (("agents",), ("agents", "providers"), ("daemon",)):
        node = config
        for part in parts:
            if part not in node:
                absent_containers.append(list(parts))
                break
            node = node[part]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = home / "kit-receipts"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    journal_path = directory / (stamp + ".journal.json")
    backup = directory / (stamp + ".config.bak.json")
    receipt_path = directory / (stamp + ".receipt.json")
    private_json(backup, config)
    journal = {"format": 1, "status": "prepared", "paseoHome": str(home),
               "paseoBin": args.paseo_bin, "probeScript": str(Path(args.probe_script).resolve()),
               "backup": str(backup), "previousState": snapshot({"state": previous_state} if previous_state is not None else {}, "state"), "owned": {
                   "providers": {key: snapshot(old_providers, key) for key in set(workers) | deprecated_providers},
                   "autoArchive": snapshot(config.get("daemon", {}), "autoArchiveAfterMerge")
                   if args.disable_auto_archive else None,
                   "profiles": {"present": "agentProfiles" in config.get("daemon", {}), "ids": sorted(ids),
                                "original": [{"index": i, "value": copy.deepcopy(p)}
                                             for i, p in enumerate(old_profiles) if p["id"] in ids]},
                   "absentContainers": absent_containers}, "links": links, "createdParents": [], "agySettings": []}
    private_json(journal_path, journal)
    receipt.update(journal=str(journal_path), receipt=str(receipt_path), backup=str(backup))

    def stage(name, **updates):
        journal.update(status=name, **updates)
        private_json(journal_path, journal)

    def fail_at(name):
        if args.simulate_fail_at == name:
            raise KitError("SIMULATED_" + name.upper())

    try:
        fail_at("after_backup")
        stage("writing_agy_settings")
        for idx, item in enumerate(agy_plan):
            path = Path(item["path"])
            entry = {k: v for k, v in item.items() if k not in ("data", "raw", "rules")}
            if item["existed"]:
                entry["backup"] = str(directory / f"{stamp}.agy-{idx}.bak")
                private_bytes(Path(entry["backup"]), item["raw"])
            else:
                make_parents(path.parent, journal, journal_path)
            entry["started"] = True
            journal["agySettings"].append(entry)
            private_json(journal_path, journal)
            if item["raw"] != json_bytes(item["data"]) or item["previousMode"] != 0o600:
                private_json(path, item["data"])
        fail_at("after_agy_settings_write")
        stage("writing_providers", providers_started=True)
        provider_config = config.setdefault("agents", {}).setdefault("providers", {})
        for key in deprecated_providers - workers.keys():
            provider_config.pop(key, None)
        provider_config.update(workers)
        validated_write(config_path, config, args.probe_script)
        fail_at("after_providers_write")
        stage("reloading_providers")
        reload_daemon(home, args.paseo_bin)
        fail_at("after_reload1")
        stage("probing")
        capabilities = probe(home, args.cwd, args.probe_script)
        receipt["agentToolsEnabled"] = agent_tools_enabled(config.get("daemon", {}), capabilities.get("paseoVersion"))
        cli_models = probe_cli_models((p["provider"] for p in templates), home, args.paseo_bin, available_clis)
        profiles, summaries = measured_profiles(templates, capabilities, cli_models, available_clis)
        receipt["profiles"] = summaries
        receipt["paseoVersion"] = capabilities.get("paseoVersion")
        fail_at("after_probe")
        stage("writing_profiles", profiles_started=True)
        # Read current config again so unrelated edits during daemon probing survive.
        config = read_json(config_path)
        daemon = config.setdefault("daemon", {})
        replacement = {p["id"]: p for p in profiles}
        merged = []
        for profile in daemon.get("agentProfiles", []):
            if profile["id"] in replacement:
                merged.append(replacement.pop(profile["id"]))
            elif profile["id"] not in ids:
                merged.append(profile)
        merged.extend(replacement.values())
        daemon["agentProfiles"] = merged
        if args.disable_auto_archive:
            daemon["autoArchiveAfterMerge"] = False
        validated_write(config_path, config, args.probe_script)
        fail_at("after_profiles_write")
        stage("reloading_profiles")
        reload_daemon(home, args.paseo_bin)
        fail_at("after_reload2")
        stage("verifying")
        actual = read_json(config_path)
        actual_profiles = {p["id"]: p for p in actual.get("daemon", {}).get("agentProfiles", [])}
        if (any(actual.get("agents", {}).get("providers", {}).get(key) != value for key, value in workers.items())
                or any(actual_profiles.get(p["id"]) != p for p in profiles)
                or (args.disable_auto_archive and actual.get("daemon", {}).get("autoArchiveAfterMerge") is not False)):
            raise KitError("INSTALL_READBACK_MISMATCH")
        effective = probe(home, args.cwd, args.probe_script)
        receipt["profiles"] = [profile_readiness(p, effective, cli_models, template=template, available_clis=available_clis)
                               for p, template in zip(profiles, templates)]
        receipt["daemonReachable"] = effective.get("daemonReachable", False)
        if external:
            stage("fetching_external_skills")
            sources = download_external(external, home)
            # Profile links come last, including after external skill links.
            index = len(journal["links"]) - len(profile_links)
            journal["links"][index:index] = link_plan(home_dir, sources, owned_roots)
        stage("linking_skills")
        for item in journal["links"]:
            if item["status"] != "linked":
                continue
            path = Path(item["path"])
            make_parents(path.parent, journal, journal_path)
            item["started"] = True
            private_json(journal_path, journal)
            if path.is_symlink():
                path.unlink()
            if item.get("action") != "unlink":
                path.symlink_to(item["target"], target_is_directory=True)
        fail_at("after_skills_link")
        receipt["skills"] = [{key: item[key] for key in ("cli", "skill", "path", "status")}
                              for item in journal["links"]]
        receipt["pendingProviders"] = sorted({p["provider"] for p in receipt["profiles"]
            if p["status"] == "pending_enable" and not provider_ready(p["provider"], effective, available_clis)})
        if core_ready and (not any(p["status"] == "enabled" for p in receipt["profiles"])
                or any(p["status"] == "pending_enable" and provider_ready(p["provider"], effective, available_clis)
                       for p in receipt["profiles"])):
            receipt["status"] = "pending_enable"
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                capture_output=True, text=True).stdout.strip() if shutil.which("git") else None
        history = list((previous_state or {}).get("history", []))
        history.append({"journal": str(journal_path), "receipt": str(receipt_path),
                        "backup": str(backup), "kitVersion": lock["kitVersion"], "kitCommit": commit})
        state = {"format": 1, "kitVersion": lock["kitVersion"], "kitCommit": commit,
                 "repoPath": str(ROOT), "paseoHome": str(home), "homeDir": str(home_dir),
                 "packs": names, "externalSkillsEnabled": args.install_external_skills,
                 "disableAutoArchive": args.disable_auto_archive,
                 "keepExistingProfiles": args.keep_existing_profiles,
                 "managed": {"providers": list(workers), "profileIds": [p["id"] for p in templates],
                             "localSkills": local, "externalSkills": [s["name"] for s in external],
                             "agySettings": [{"path": i["path"], "rules": i["rules"]} for i in agy_plan]},
                 "history": history[-5:]}
        stage("writing_state", state_started=True)
        private_json(state_path, state)
        if getattr(args, "verify", False):
            from verify_setup import verify
            check_args = copy.copy(args)
            check_args.check_external_skills = args.install_external_skills
            receipt["verification"] = verify(check_args, cli_models=cli_models)
            if not receipt["verification"]["ok"]:
                raise KitError("POST_VERIFY_FAILED")
        stage("installed")
        private_json(receipt_path, receipt)
        return receipt
    except (KitError, OSError, ValueError, KeyError, TypeError) as error:
        receipt.update(ok=False, status="install_failed",
                       error=str(error) if isinstance(error, KitError) else type(error).__name__)
        stage("failed", error=receipt["error"])
        if not args.no_auto_rollback:
            try:
                receipt["rollback"] = rollback_from_journal(journal_path)
            except KitError as rollback_error:
                receipt["rollback"] = {"ok": False, "error": str(rollback_error)}
        private_json(receipt_path, receipt)
        return receipt


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--packs", default="core")
    result.add_argument("--lock-file", default=str(ROOT / "kit.lock.json"))
    profiles = result.add_mutually_exclusive_group()
    profiles.add_argument("--keep-existing-profiles", action="store_true", default=True)
    profiles.add_argument("--replace-legacy-profiles", action="store_true")
    result.add_argument("--remove-profile-ids", default="")
    result.add_argument("--disable-auto-archive", action="store_true")
    result.add_argument("--install-external-skills", action="store_true")
    result.add_argument("--paseo-home", default=default_paseo_home())
    result.add_argument("--home-dir", default=None)
    result.add_argument("--cwd", default=str(ROOT))
    result.add_argument("--paseo-bin", default="paseo")
    result.add_argument("--probe-script", default=str(DEFAULT_PROBE))
    result.add_argument("--dry-run", action="store_true")
    result.add_argument("--simulate-fail-at", choices=FAIL_STEPS)
    result.add_argument("--verify", action="store_true")
    result.add_argument("--no-auto-rollback", action="store_true")
    result.add_argument("--json", action="store_true")
    return result


def main():
    args = parser().parse_args()
    try:
        receipt = install(args)
    except (KitError, OSError, ValueError, KeyError, TypeError) as error:
        receipt = {"ok": False, "status": "preflight_failed",
                   "error": str(error) if isinstance(error, KitError) else type(error).__name__}
    print(json.dumps(receipt, ensure_ascii=False, indent=None if args.json else 2))
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
