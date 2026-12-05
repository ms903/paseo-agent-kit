#!/usr/bin/env python3
"""Private transaction primitives and precise rollback for paseo-agent-kit."""
import argparse
import copy
import hashlib
import json
import os
import pwd
import re
import stat
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROBE = ROOT / "scripts/probe_capabilities.mjs"


def isolated_paseo_home(home):
    parts = home.parts
    for i in range(len(parts) - 4):
        if (parts[i:i + 3] == ("plugin-data", "antigravity-accounts", "profiles")
                and len(parts) == i + 5 and parts[-1] == "kit-home"):
            return Path(*parts[:i])
    return None


def default_paseo_home(env=os.environ):
    return env.get("PASEO_HOME") or str(isolated_paseo_home(Path.home()) or Path.home() / ".paseo")


def default_home_dir(paseo_home=None, env=os.environ):
    home = Path.home()
    paseo = Path(paseo_home or default_paseo_home(env)).expanduser()
    if (isolated_paseo_home(home) is not None
            or home.is_relative_to(paseo / "plugin-data/antigravity-accounts/profiles")):
        state = paseo / "kit-state.json"
        if state.is_file():
            value = read_json(state).get("homeDir")
            if isinstance(value, str) and value.strip():
                return value
        return pwd.getpwuid(os.getuid()).pw_dir
    return str(home)


def agent_tools_enabled(daemon, paseo_version):
    mcp = daemon.get("mcp")
    mcp = mcp if isinstance(mcp, dict) else {}
    legacy_disabled = mcp.get("enabled") is False or mcp.get("injectIntoAgents") is False
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", paseo_version or "")
    modern = match and tuple(map(int, match.groups())) >= (0, 19, 0)
    if not modern:
        return not legacy_disabled and mcp.get("injectIntoAgents") is True
    tools = daemon.get("tools")
    if isinstance(tools, dict):
        if tools.get("enabled") is False or (isinstance(tools.get("groups"), dict)
                                             and tools["groups"].get("orchestration") is False):
            return False
        if tools.get("enabled") is True:
            return True
    return not legacy_disabled


class KitError(RuntimeError):
    """An output-safe failure code; never carries subprocess/config contents."""


def read_json(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def private_json(path, value):
    """Atomic private write, including the very first journal write."""
    path = Path(path)
    fd, temporary = tempfile.mkstemp(prefix=".kit-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


AGY_SCALARS = ("toolPermission", "allowNonWorkspaceAccess")
AGY_BUCKETS = ("allow", "ask", "deny")


def refuse_agy_symlinks(path):
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise KitError("AGY_SETTINGS_SYMLINK_REFUSED")


def agy_settings_targets(paseo_home, home_dir):
    targets = [home_dir / ".gemini/antigravity-cli/settings.json"]
    root = paseo_home / "plugin-data/antigravity-accounts/profiles"
    refuse_agy_symlinks(root)
    if root.is_dir():
        for profile in sorted(root.iterdir()):
            kit_home = profile / "kit-home"
            if (profile.is_symlink() or not profile.is_dir()
                    or kit_home.is_symlink() or not kit_home.is_dir()):
                continue
            targets.append(kit_home / ".gemini/antigravity-cli/settings.json")
    return list(dict.fromkeys(targets))


def reject_json_constant(value):
    raise ValueError("NON_JSON_CONSTANT")


def read_agy_settings(path):
    refuse_agy_symlinks(path)
    if not path.exists():
        return {}, None
    try:
        raw = path.read_bytes()
        data = json.loads(raw, parse_constant=reject_json_constant)
        if not isinstance(data, dict):
            raise ValueError()
        if "toolPermission" in data and not isinstance(data["toolPermission"], str):
            raise ValueError()
        if "allowNonWorkspaceAccess" in data and not isinstance(data["allowNonWorkspaceAccess"], bool):
            raise ValueError()
        if "permissions" in data:
            permissions = data["permissions"]
            if not isinstance(permissions, dict):
                raise ValueError()
            for key in AGY_BUCKETS:
                if key in permissions and (not isinstance(permissions[key], list)
                        or any(not isinstance(rule, str) for rule in permissions[key])):
                    raise ValueError()
        return data, raw
    except (OSError, ValueError, UnicodeError) as error:
        raise KitError("AGY_SETTINGS_INVALID_JSON") from error


def render_agy_rules(template, paseo_home, home_dir, target):
    values = {"HOME": home_dir, "PASEO_HOME": paseo_home,
              "TARGET_GEMINI": target.parent.parent, "TARGET_GEMINI_CLI": target.parent}
    rendered = {}
    for key in AGY_BUCKETS:
        rules = []
        for rule in template["permissions"][key]:
            for name, path in values.items():
                rule = rule.replace("{{" + name + "}}", path.as_posix())
            rules.append(rule)
        rendered[key] = list(dict.fromkeys(rules))
    return rendered


def private_bytes(path, raw, mode=0o600):
    fd, temporary = tempfile.mkstemp(prefix=".agy-", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def rollback_agy_settings(items):
    conflicts = []
    for item in reversed(items):
        if not item.get("started") or item.get("rolledBack"):
            continue
        path = Path(item["path"])
        try:
            current, raw = read_agy_settings(path)
            if raw is None:
                if item["existed"]:
                    conflicts.append(str(path))
                else:
                    item["rolledBack"] = True
                continue
            # started records intent; an atomic write may have failed before replacement.
            if (item["existed"] and Path(item["backup"]).is_file()
                    and raw == Path(item["backup"]).read_bytes()):
                if stat.S_IMODE(path.stat().st_mode) != item["previousMode"]:
                    os.chmod(path, item["previousMode"])
                item["rolledBack"] = True
                continue
            if hashlib.sha256(raw).hexdigest() == item["afterHash"]:
                if item["existed"]:
                    private_bytes(path, Path(item["backup"]).read_bytes(), item["previousMode"])
                    os.utime(path, ns=(item["previousAtimeNs"], item["previousMtimeNs"]))
                else:
                    path.unlink()
            else:
                for key, meta in item.get("scalars", {}).items():
                    if meta.get("changed") and current.get(key) == meta.get("installed"):
                        if meta.get("present"):
                            current[key] = meta["previous"]
                        else:
                            current.pop(key, None)
                permissions = current.get("permissions", {})
                for key in AGY_BUCKETS:
                    rules = permissions.get(key, [])
                    rules = [rule for rule in rules if rule not in item["added"][key]]
                    for removed in item["removed"][key]:
                        if removed["value"] not in rules:
                            rules.insert(min(removed["index"], len(rules)), removed["value"])
                    if rules or key in item["previousBuckets"]:
                        permissions[key] = rules
                    else:
                        permissions.pop(key, None)
                if permissions:
                    current["permissions"] = permissions
                if not permissions and not item["previousPermissions"]:
                    current.pop("permissions", None)
                if not current and not item["existed"]:
                    path.unlink()
                else:
                    private_json(path, current)
            item["rolledBack"] = True
        except (KitError, OSError, ValueError):
            conflicts.append(str(path))
    return conflicts


def command_json(arguments, label, *, allow_failure=False):
    try:
        result = subprocess.run([str(arg) for arg in arguments], capture_output=True,
                                text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise KitError(label + "_UNAVAILABLE") from error
    try:
        data = json.loads(result.stdout)
    except ValueError as error:
        raise KitError(label + "_INVALID_RESPONSE") from error
    if result.returncode and not allow_failure:
        raise KitError(label + "_FAILED")
    return data


def schema_check(path, probe_script=DEFAULT_PROBE):
    return command_json(["node", probe_script, "--validate-config", path],
                        "SCHEMA", allow_failure=True)


def validated_write(path, config, probe_script=DEFAULT_PROBE, *, optional_schema=False):
    path = Path(path)
    fd, temporary = tempfile.mkstemp(prefix=".kit-validate-", dir=path.parent)
    os.close(fd)
    try:
        private_json(temporary, config)
        try:
            validation = schema_check(temporary, probe_script)
        except KitError:
            if not optional_schema:
                raise
            validation = {"ok": False, "errors": [{"code": "SCHEMA_UNAVAILABLE"}]}
        unavailable = any(item.get("code") == "SCHEMA_UNAVAILABLE"
                          for item in validation.get("errors", []))
        if not validation.get("ok") and not (optional_schema and unavailable):
            raise KitError("CONFIG_SCHEMA_REJECTED")
        os.replace(temporary, path)
        return validation
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def reload_daemon(home, paseo_bin="paseo"):
    command_json([paseo_bin, "reload", "--home", home, "--json"], "RELOAD")


def probe(home, cwd, probe_script=DEFAULT_PROBE, *, readonly=False):
    arguments = ["node", probe_script, "--home", home, "--cwd", cwd]
    if readonly:
        arguments.append("--read-only")
    return command_json(arguments, "PROBE")


def snapshot(mapping, key):
    return {"present": key in mapping, **({"value": copy.deepcopy(mapping[key])}
                                         if key in mapping else {})}


def restore(mapping, key, previous):
    if previous["present"]:
        mapping[key] = copy.deepcopy(previous["value"])
    else:
        mapping.pop(key, None)


def config_matches(config, journal):
    """Check only items this transaction attempted to change."""
    owned = journal["owned"]
    providers = config.get("agents", {}).get("providers", {})
    daemon = config.get("daemon", {})
    if journal.get("providers_started"):
        if any(snapshot(providers, key) != old for key, old in owned["providers"].items()):
            return False
    if journal.get("profiles_started"):
        if owned["autoArchive"] is not None:
            if snapshot(daemon, "autoArchiveAfterMerge") != owned["autoArchive"]:
                return False
        profile_state = owned["profiles"]
        affected = [p for p in daemon.get("agentProfiles", []) if p["id"] in profile_state["ids"]]
        if affected != [item["value"] for item in profile_state["original"]]:
            return False
    return True


def rollback_from_journal(journal_path, *, no_reload=False, paseo_bin=None, probe_script=None):
    journal_path = Path(journal_path).resolve()
    journal = read_json(journal_path)
    if journal.get("status") == "rolled_back":
        return {"ok": True, "status": "rolled_back", "journal": str(journal_path)}
    home = Path(journal["paseoHome"])
    config_path = home / "config.json"
    paseo_bin = paseo_bin or journal.get("paseoBin", "paseo")
    probe_script = probe_script or journal.get("probeScript", str(DEFAULT_PROBE))
    journal["status"] = "rolling_back"
    private_json(journal_path, journal)
    try:
        config = read_json(config_path) if config_path.exists() else {}
        owned = journal["owned"]
        changed = journal.get("providers_started") or journal.get("profiles_started")
        if journal.get("providers_started"):
            providers = config.setdefault("agents", {}).setdefault("providers", {})
            for key, previous in owned["providers"].items():
                restore(providers, key, previous)
        if journal.get("profiles_started"):
            daemon = config.setdefault("daemon", {})
            if owned["autoArchive"] is not None:
                restore(daemon, "autoArchiveAfterMerge", owned["autoArchive"])
            state = owned["profiles"]
            profiles = [p for p in daemon.get("agentProfiles", []) if p["id"] not in state["ids"]]
            for item in state["original"]:
                profiles.insert(min(item["index"], len(profiles)), copy.deepcopy(item["value"]))
            if profiles or state["present"]:
                daemon["agentProfiles"] = profiles
            else:
                daemon.pop("agentProfiles", None)
        # Remove containers created by us only if they are still empty.
        for parts in reversed(owned["absentContainers"]):
            parent = config
            for key in parts[:-1]:
                parent = parent.get(key, {})
            if parent.get(parts[-1]) == {}:
                parent.pop(parts[-1])
        validation = None
        if changed:
            validation = validated_write(config_path, config, probe_script, optional_schema=True)
        conflicts = []
        for item in reversed(journal["links"]):
            if not item.get("started"):
                continue
            path = Path(item["path"])
            if path.is_symlink():
                current = os.readlink(path)
                previous = item["previous"]
                if previous["kind"] == "symlink" and current == previous["target"]:
                    continue
                if current != item["target"]:
                    conflicts.append(str(path))
                    continue
                path.unlink()
                if previous["kind"] == "symlink":
                    path.symlink_to(previous["target"], target_is_directory=True)
            elif item.get("action") == "unlink" and not path.exists():
                path.symlink_to(item["previous"]["target"], target_is_directory=True)
            elif path.exists() or item["previous"]["kind"] == "symlink":
                # An operator replaced our link with an entity. Preserve it and report failure.
                conflicts.append(str(path))
        settings_conflicts = rollback_agy_settings(journal.get("agySettings", []))
        if settings_conflicts:
            journal["settingsConflicts"] = settings_conflicts
            raise KitError("ROLLBACK_SETTINGS_CONFLICT")
        for directory in reversed(journal["createdParents"]):
            path = Path(directory)
            if path.is_dir() and not path.is_symlink() and not any(path.iterdir()):
                path.rmdir()
        if conflicts:
            raise KitError("ROLLBACK_LINK_CONFLICT")
        if journal.get("state_started"):
            previous = journal["previousState"]
            if previous["present"]:
                private_json(home / "kit-state.json", previous["value"])
            else:
                (home / "kit-state.json").unlink(missing_ok=True)
        if not no_reload:
            reload_daemon(home, paseo_bin)
        actual = read_json(config_path) if config_path.exists() else {}
        if not config_matches(actual, journal):
            raise KitError("ROLLBACK_READBACK_MISMATCH")
        journal["status"] = "rolled_back"
        journal["rollbackSchema"] = {"ok": validation.get("ok")} if validation else None
        private_json(journal_path, journal)
        return {"ok": True, "status": "rolled_back", "journal": str(journal_path),
                "reloaded": not no_reload, "schemaValidated": bool(validation and validation.get("ok"))}
    except (KitError, OSError, ValueError, KeyError, TypeError) as error:
        journal["status"] = "rollback_failed"
        journal["error"] = str(error) if isinstance(error, KitError) else type(error).__name__
        private_json(journal_path, journal)
        raise KitError(journal["error"]) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal")
    parser.add_argument("--no-reload", action="store_true")
    parser.add_argument("--paseo-bin")
    parser.add_argument("--probe-script")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        receipt = rollback_from_journal(args.journal, no_reload=args.no_reload,
                                        paseo_bin=args.paseo_bin, probe_script=args.probe_script)
    except (KitError, OSError, ValueError, KeyError, TypeError) as error:
        receipt = {"ok": False, "status": "rollback_failed",
                   "error": str(error) if isinstance(error, KitError) else type(error).__name__}
    print(json.dumps(receipt, ensure_ascii=False, indent=None if args.json else 2))
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
