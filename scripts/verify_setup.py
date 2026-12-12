#!/usr/bin/env python3
"""Read-only, redacted verification of the kit's config and skill directories."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import sys

sys.dont_write_bytecode = True
from rollback import default_paseo_home, default_home_dir, agent_tools_enabled
from rollback import (DEFAULT_PROBE, ROOT, KitError, probe, read_json, schema_check,
                      agy_settings_targets, read_agy_settings, render_agy_rules)
from install import SKILL_ROOTS, profile_readiness, provider_catalog, selected_packs, PROVIDER_CLIS

PROTECTED_SKILLS = ("frontend-design", "deep-learning-training", "cityu-hpc", "eehpc", "codex-ppt")


def safe_boolean(value):
    return value if isinstance(value, bool) else None


def multi_agent_setting(options):
    features = options.get("features")
    return features.get("multi_agent_v2") if isinstance(features, dict) else None


def skill_state(path):
    if path.is_symlink():
        kind = "symlink" if path.exists() else "broken_symlink"
    elif path.is_dir():
        kind = "preserved_host_dir"
    elif path.exists():
        kind = "preserved_host_file"
    else:
        kind = "absent"
    readable = path.is_dir() and os.access(path, os.R_OK | os.X_OK)
    return {"path": str(path), "state": kind, "readable": readable,
            "skillFileReadable": (path / "SKILL.md").is_file() and os.access(path / "SKILL.md", os.R_OK),
            "discovery": "directory_readable_discovery_unverified" if readable else "directory_unreadable"}


def profile_summary(profile, capabilities, template=None, available_clis=None, cli_models=None):
    summary = {key: profile[key] for key in ("id", "name", "provider", "model", "modeId", "thinkingOptionId")
               if key in profile}
    options = profile.get("options", {})
    public_options = {}
    if isinstance(options.get("auto_accept"), bool):
        public_options["auto_accept"] = options["auto_accept"]
    if options.get("sandbox_mode") in ("read-only", "workspace-write", "danger-full-access"):
        public_options["sandbox_mode"] = options["sandbox_mode"]
    multi = multi_agent_setting(options)
    if isinstance(multi, bool):
        public_options["multi_agent_v2"] = multi
    summary["options"] = public_options
    summary.update(profile_readiness(profile, capabilities, cli_models=cli_models, template=template, available_clis=available_clis))
    return summary


def profile_security_errors(profile, template):
    reasons = []
    options = profile.get("options", {})
    if profile["provider"] != template["provider"]:
        reasons.append("provider_mismatch")
    if profile["id"] == "kit_researcher_grok":
        if options.get("auto_accept") is not False:
            reasons.append("auto_accept_not_false")
    if template["provider"] == "codex":
        tier = profile.get("thinkingOptionId")
        if tier in ("ultra", "persistent"):
            reasons.append(f"{tier}_delegation_forbidden")
        if template["id"] != "kit_orchestrator_astra" and profile.get("modeId") == "full-access":
            reasons.append("full_access_mode")
        if multi_agent_setting(options) is not False:
            reasons.append("multi_agent_v2_not_false")
        sandbox = template["options"].get("sandbox_mode")
        if sandbox is not None and options.get("sandbox_mode") != sandbox:
            reasons.append("sandbox_mode_mismatch")
    if profile["id"] in ("kit_worker_neon", "kit_frontend_carbon", "kit_frontend_gemini", "kit_fast_worker_hydrogen") and profile.get("modeId") == "full-access":
        reasons.append("full_access_mode")
    return ["PROFILE_SECURITY_DRIFT:" + profile["id"] + ":" + reason for reason in reasons]


def verify(args, cli_models=None):
    if args.home_dir is None:
        args.home_dir = default_home_dir(args.paseo_home)
    _, packs = selected_packs(args.packs, args.lock_file)
    home = Path(args.paseo_home).expanduser().resolve()
    home_dir = Path(args.home_dir).expanduser().resolve()
    config_path = home / "config.json"
    exists = config_path.is_file()
    config = read_json(config_path) if exists else {}
    mode = stat.S_IMODE(config_path.stat().st_mode) if exists else None
    available = {name: shutil.which(args.paseo_bin if name == "paseo" else name) is not None
                 for name in ("agy", "codex", "grok", "paseo", "node")}
    if not exists:
        validation = {"ok": False, "errors": [{"code": "CONFIG_MISSING"}]}
    elif not available["node"]:
        validation = {"ok": False, "errors": [{"code": "CLI_MISSING"}]}
    else:
        validation = schema_check(config_path, args.probe_script)
    capabilities = probe(home, args.cwd, args.probe_script, readonly=True) if available["node"] else {}
    daemon = config.get("daemon", {})
    errors = []
    agy_settings = []
    try:
        targets = agy_settings_targets(home, home_dir)
        agy_template = read_json(ROOT / "config/agy-permissions.template.json")
        for path in targets:
            codes = []
            try:
                data, raw = read_agy_settings(path)
                if raw is None:
                    codes.append("AGY_SETTINGS_MISSING")
                else:
                    if stat.S_IMODE(path.stat().st_mode) != 0o600:
                        codes.append("AGY_SETTINGS_PERMISSIONS")
                    rules = render_agy_rules(agy_template, home, home_dir, path)
                    if any(not set(value) <= set(data.get("permissions", {}).get(key, []))
                           for key, value in rules.items()):
                        codes.append("AGY_SETTINGS_DRIFT")
                    if (("toolPermission" in agy_template and data.get("toolPermission") not in
                         (agy_template["toolPermission"], "strict")) or
                        ("allowNonWorkspaceAccess" in agy_template and data.get("allowNonWorkspaceAccess")
                         is not agy_template["allowNonWorkspaceAccess"])):
                        if "AGY_SETTINGS_DRIFT" not in codes:
                            codes.append("AGY_SETTINGS_DRIFT")
                    if data.get("toolPermission") == "strict":
                        codes.append("AGY_SETTINGS_STRICT_CONFLICT")
            except KitError as error:
                codes.append(str(error))
                if str(error) == "AGY_SETTINGS_INVALID_JSON":
                    codes.append("AGY_SETTINGS_DRIFT")
            errors.extend(codes)
            agy_settings.append({"path": str(path), "ok": not codes, "errors": codes})
    except KitError as error:
        errors.append(str(error))
    core_ready = any(available[cli] for cli in PROVIDER_CLIS.values())
    if not core_ready:
        errors.append("CORE_NOT_READY")
    if not (available["paseo"] and available["node"]):
        errors.append("CLI_MISSING")
    if not validation.get("ok"):
        errors.append("CONFIG_SCHEMA_INVALID")
    if mode != 0o600:
        errors.append("CONFIG_PERMISSIONS")
    if not capabilities.get("daemonReachable"):
        errors.append("DAEMON_UNREACHABLE")
    if not agent_tools_enabled(daemon, capabilities.get("paseoVersion")):
        errors.append("MCP_INJECTION_NOT_ENABLED")
    catalog = provider_catalog(capabilities)
    def provider_ready(prov):
        return (available.get(PROVIDER_CLIS.get(prov), True)
                and catalog.get(prov, {}).get("enabled") is True
                and catalog.get(prov, {}).get("status") in ("ready", "available")
                and not catalog.get(prov, {}).get("error"))

    effective_cli_models = cli_models
    if cli_models is None:
        effective_cli_models = capabilities.get("cliModels") if isinstance(capabilities.get("cliModels"), dict) else None

    workers = []
    configured = config.get("agents", {}).get("providers", {})
    templates = read_json(ROOT / "config/worker-providers.template.json")
    for provider_id in read_json(args.lock_file).get("deprecatedProviders", []):
        if provider_id in configured:
            errors.append("DEPRECATED_KIT_PROVIDER:" + provider_id)
    for worker in templates:
        entry, measured = configured.get(worker, {}), catalog.get(worker, {})
        valid = all(entry.get(key) == value for key, value in templates[worker].items())
        if worker == "codex-worker" and "env" in entry:
            valid = False
        workers.append({"provider": worker, "configured": worker in configured,
                        "configurationValid": valid,
                        "paseoToolsDisabled": entry.get("paseoTools", {}).get("enabled") is False,
                        "enabled": safe_boolean(measured.get("enabled")), "status": measured.get("status"),
                        "modes": [m["id"] for m in measured.get("modes", [])],
                        "models": [{"id": m["id"], "thinkingOptions": [t["id"] for t in m.get("thinkingOptions", [])]}
                                   for m in measured.get("models", [])]})
        if not valid:
            errors.append("WORKER_CONFIG_INVALID:" + worker)
        if measured.get("status") not in ("ready", "available") or not measured.get("enabled") or measured.get("error"):
            errors.append("WORKER_PENDING:" + worker)
    profiles = daemon.get("agentProfiles", [])
    expected = {p["id"]: p for p in read_json(ROOT / "config/agent-profiles.template.json")}
    kit_profiles = [profile_summary(p, capabilities, template=expected.get(p["id"]), available_clis=available, cli_models=effective_cli_models)
                    for p in profiles if p["id"].startswith("kit_")]
    if not expected.keys() <= {p["id"] for p in kit_profiles}:
        errors.append("KIT_PROFILES_MISSING")
    for profile in profiles:
        if profile["id"] in expected:
            errors.extend(profile_security_errors(profile, expected[profile["id"]]))
    enabled_profiles = [p for p in kit_profiles if p["status"] == "enabled"]
    pending_providers = sorted({p["provider"] for p in kit_profiles
        if p["status"] == "pending_enable" and not provider_ready(p["provider"])})
    if capabilities.get("daemonReachable") and (not enabled_profiles or any(
            p["status"] == "pending_enable" and provider_ready(p["provider"]) for p in kit_profiles)):
        errors.append("PROFILES_PENDING_ENABLE")
    for identifier in read_json(args.lock_file).get("deprecatedProfileIds", []):
        if any(p["id"] == identifier for p in profiles):
            errors.append("DEPRECATED_KIT_PROFILE:" + identifier)
    state_path = home / "kit-state.json"
    state = read_json(state_path) if state_path.is_file() else {}
    state_summary = {"exists": state_path.is_file(),
                     "permissions": oct(stat.S_IMODE(state_path.stat().st_mode)) if state_path.exists() else None,
                     **{k: state.get(k) for k in ("kitVersion", "kitCommit", "repoPath")},
                     "historyCount": len(state.get("history", []))}
    if state_path.exists() and state_summary["permissions"] != "0o600":
        errors.append("KIT_STATE_PERMISSIONS")
    directories = {}
    required = {name for pack in packs for name in pack["localSkills"]}
    if args.check_external_skills:
        required.update(skill["name"] for pack in packs for skill in pack["externalSkills"])
    for cli, relative in {**SKILL_ROOTS, "agents": ".agents/skills"}.items():
        directory = home_dir / relative
        names = required | set(PROTECTED_SKILLS)
        if directory.is_dir():
            names.update(p.name for p in directory.iterdir())
        items = [{"skill": name, **skill_state(directory / name)} for name in sorted(names)]
        directories[cli] = {**skill_state(directory), "items": items}
        if cli != "agents":
            for item in items:
                if item["skill"] in required and not (item["readable"] and item["skillFileReadable"]):
                    errors.append("SKILL_UNREADABLE:" + cli + ":" + item["skill"])
    antigravity_profiles = []
    profiles_root = home / "plugin-data/antigravity-accounts/profiles"
    if profiles_root.is_dir():
        for profile_dir in sorted(profiles_root.iterdir()):
            if profile_dir.is_symlink() or not profile_dir.is_dir():
                continue
            kit_home = profile_dir / "kit-home"
            if kit_home.is_symlink() or not kit_home.is_dir():
                continue
            skills_dir = kit_home / ".gemini/config/skills"
            state = skill_state(skills_dir)
            missing = []
            for name in sorted(required):
                skill = skill_state(skills_dir / name)
                if not (skill["readable"] and skill["skillFileReadable"]):
                    missing.append(name)
            antigravity_profiles.append({"profile": profile_dir.name, "path": str(skills_dir),
                                         "state": state["state"], "readable": state["readable"],
                                         "missingSkills": missing})
            if not state["readable"] or missing:
                errors.append("ANTIGRAVITY_PROFILE_SKILLS_UNREADABLE:" + profile_dir.name)
    receipts = home / "kit-receipts"

    def latest(suffix):
        paths = sorted(receipts.glob("*" + suffix)) if receipts.is_dir() else []
        return str(paths[-1]) if paths else None

    return {"ok": not errors, "status": "CORE_NOT_READY" if not core_ready else "failed" if errors else "ready",
            "kitState": state_summary, "paseoHome": str(home), "paseoVersion": capabilities.get("paseoVersion", validation.get("paseoVersion")),
            "daemonVersion": capabilities.get("daemonVersion"), "configExists": exists,
            "configPermissions": oct(mode) if mode is not None else None,
            "schema": validation, "injectIntoAgents": safe_boolean(daemon.get("mcp", {}).get("injectIntoAgents")),
            "agentToolsEnabled": agent_tools_enabled(daemon, capabilities.get("paseoVersion")),
            "autoArchiveAfterMerge": safe_boolean(daemon.get("autoArchiveAfterMerge")),
            "availableCommands": available, "daemonReachable": capabilities.get("daemonReachable", False),
            "agySettings": agy_settings, "workers": workers, "kitProfiles": kit_profiles, "pendingProviders": pending_providers,
            "legacyProfiles": [{key: p[key] for key in ("id", "name", "provider") if key in p}
                               for p in profiles if not p["id"].startswith("kit_")],
            "antigravityProfiles": antigravity_profiles, "skillDirectories": directories, "latestJournal": latest(".journal.json"),
            "latestReceipt": latest(".receipt.json"), "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paseo-home", default=default_paseo_home())
    parser.add_argument("--home-dir", default=None)
    parser.add_argument("--cwd", default=str(ROOT))
    parser.add_argument("--packs", default="core")
    parser.add_argument("--lock-file", default=str(ROOT / "kit.lock.json"))
    parser.add_argument("--check-external-skills", action="store_true")
    parser.add_argument("--paseo-bin", default="paseo")
    parser.add_argument("--probe-script", default=str(DEFAULT_PROBE))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        receipt = verify(args)
    except (KitError, OSError, ValueError, KeyError, TypeError) as error:
        receipt = {"ok": False, "status": "failed",
                   "error": str(error) if isinstance(error, KitError) else type(error).__name__}
    print(json.dumps(receipt, ensure_ascii=False, indent=None if args.json else 2))
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
