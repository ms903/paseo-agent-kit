"""Public CLI contract tests. All writable homes and mock daemons are temporary."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
KIT_VERSION = json.loads((ROOT / "kit.lock.json").read_text())["kitVersion"]
NODE = shutil.which("node")
REAL_CLI = Path(os.environ.get("PASEO_CLI_DIR", str(Path(shutil.which("paseo")).resolve().parents[1])))
SECRET = "KIT_CANARY_API_KEY_DO_NOT_PRINT_123456789"
PASSWORD = "$2b$12$" + "PasswordCanaryDoNotPrint".ljust(53, "x")
FAIL_STEPS = ("after_backup", "after_providers_write", "after_reload1", "after_probe",
              "after_profiles_write", "after_reload2", "after_skills_link", "after_agy_settings_write")


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def tree_snapshot(root):
    result = {}
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root))
        mode = stat.S_IMODE(path.lstat().st_mode)
        if path.is_symlink():
            result[relative] = ("symlink", os.readlink(path), mode)
        elif path.is_dir():
            result[relative] = ("dir", mode)
        else:
            result[relative] = ("file", hashlib.sha256(path.read_bytes()).hexdigest(), mode,
                                path.stat().st_mtime_ns)
    return result


class KitScriptsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="paseo-kit-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.home = self.root / "operator"
        self.paseo_home = self.root / "daemon"
        self.bin = self.root / "bin"
        for directory in (self.home, self.paseo_home, self.bin):
            directory.mkdir()
        self.config_path = self.paseo_home / "config.json"
        self.old_profiles = [{"id": "legacy-" + str(i), "name": name, "provider": "codex",
                              "model": "old-model", "options": {"local_note": i}}
                             for i, name in enumerate(("Orchestrator", "Developer", "Fast-Worker",
                                                       "Planner-GPT", "Researcher-Grok"))]
        self.original = {"version": 1, "daemon": {"auth": {"password": PASSWORD},
                          "mcp": {"injectIntoAgents": True}, "autoArchiveAfterMerge": True,
                          "agentProfiles": copy.deepcopy(self.old_profiles)},
                         "agents": {"providers": {
                             "antigravity": {"extends": "acp", "label": "Antigravity", "command": ["agy", "acp"],
                                             "env": {"API_KEY": SECRET, "ENDPOINT": "private-endpoint"}},
                             "grok": {"extends": "acp", "label": "Grok", "command": ["grok", "agent", "stdio"], "env": {}},
                             "codex": {"env": {"CODEX_TEST_KEY": SECRET}}}}}
        write_json(self.config_path, self.original)
        self.config_path.chmod(0o600)
        self.templates = json.loads((ROOT / "config/agent-profiles.template.json").read_text())
        self.capabilities = {"daemonReachable": True, "paseoVersion": "0.18.1", "daemonVersion": "0.18.1",
                             "providers": []}
        for provider in ("antigravity", "codex", "grok"):
            models = {}
            for profile in self.templates:
                if profile["provider"] == provider:
                    model = models.setdefault(profile["model"], {"id": profile["model"], "thinkingOptions": []})
                    option = {"id": profile["thinkingOptionId"]} if "thinkingOptionId" in profile else None
                    if option and option not in model["thinkingOptions"]:
                        model["thinkingOptions"].append(option)
            modes = {"antigravity": ["default", "accept-edits", "plan", "full-access"],
                     "codex": ["auto-review", "full-access"], "grok": []}[provider]
            self.capabilities["providers"].append({"provider": provider, "enabled": True, "status": "ready",
                                                  "modes": [{"id": mode} for mode in modes],
                                                  "models": list(models.values())})
        self.catalog_path = self.root / "catalog.json"
        write_json(self.catalog_path, self.capabilities)
        self.probe_path = self.root / "probe.mjs"
        self.probe_path.write_text("""
import {readFileSync} from 'node:fs';
const args = process.argv.slice(2);
if (args.includes('--validate-config')) {
  await import(process.env.KIT_REAL_PROBE);
} else {
  if (args[args.indexOf('--cwd')+1] !== process.env.KIT_EXPECT_CWD) process.exit(4);
  let catalog = process.env.KIT_TEST_CATALOG;
  if (process.env.KIT_TEST_INITIAL_CATALOG) {
    const reloads = readFileSync(process.env.PASEO_HOME + '/reload-calls', 'utf8').trim().split(String.fromCharCode(10));
    if (reloads.length === 1) catalog = process.env.KIT_TEST_INITIAL_CATALOG;
  }
  const data = JSON.parse(readFileSync(catalog, 'utf8'));
  if (data.daemonReachable) {
    data.cliModels ??= Object.fromEntries(data.providers.map(provider => [provider.provider,
      provider.models.map(model => ({id: model.id,
        thinkingOptionIds: (model.thinkingOptions ?? []).map(option => option.id)}))]));
    if (process.env.KIT_CLI_MODEL_MISMATCH) {
      data.cliModels = Object.fromEntries(data.providers.map(provider => [provider.provider, []]));
    }
  }
  console.log(JSON.stringify(data));
}
""", encoding="utf-8")
        self.paseo_bin = self.bin / "paseo"
        self.paseo_bin.write_text("#!/usr/bin/python3\n" + """
import json, os, pathlib, sys
args = sys.argv[1:]
home = pathlib.Path(args[args.index('--home') + 1])
assert home == pathlib.Path(os.environ.get('PASEO_HOME', str(pathlib.Path(os.environ['KIT_TEST_CATALOG']).parent / 'daemon')))
if not (home / 'cli-client-id').exists():
    fd = os.open(home / 'cli-client-id', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream: stream.write('fixture-client-id')
if args[0] == 'reload':
    with open(home / 'reload-calls', 'a') as stream: stream.write('reload\\n')
    print(json.dumps({'ok': True}))
elif args[:2] == ['provider', 'models']:
    catalog = json.loads(pathlib.Path(os.environ['KIT_TEST_CATALOG']).read_text())
    assert catalog['daemonReachable'], 'offline catalog must not be queried'
    provider = next(p for p in catalog['providers'] if p['provider'] == args[2])
    models = [{'id': m['id'], 'thinkingOptionIds': [t['id'] for t in m['thinkingOptions']]}
              for m in provider['models']]
    if os.environ.get('KIT_CLI_NONE'):
        models = [{'id': m['id'], 'thinkingOptions': 'none' if not m['thinkingOptionIds'] else ','.join(m['thinkingOptionIds'])} for m in models]
    if os.environ.get('KIT_CLI_MODEL_MISMATCH'): models = []
    print(json.dumps(models))
else: sys.exit(3)
""", encoding="utf-8")
        self.paseo_bin.chmod(0o755)
        (self.bin / "node").symlink_to(NODE)
        (self.bin / "git").symlink_to(shutil.which("git"))
        for name in ("agy", "codex", "grok"):
            tool = self.bin / name
            tool.write_text("#!/bin/sh\nexit 0\n")
            tool.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), PASEO_HOME=str(self.paseo_home),
                        PATH=str(self.bin), PASEO_CLI_DIR=str(REAL_CLI),
                        KIT_REAL_PROBE=str(SCRIPTS / "probe_capabilities.mjs"),
                        KIT_TEST_CATALOG=str(self.catalog_path), KIT_EXPECT_CWD=str(self.root),
                        PYTHONDONTWRITEBYTECODE="1")
        # Other providers' real credentials are never consulted by the mocks.
        self.env.pop("PASEO_HOST", None)
        self.env.pop("PASEO_PASSWORD", None)

    def run_script(self, name, *args, expected=0):
        command = [sys.executable, "-B", str(SCRIPTS / name)]
        if name != "rollback.py":
            command += ["--paseo-home", str(self.paseo_home), "--home-dir", str(self.home),
                        "--cwd", str(self.root)]
        command += [str(arg) for arg in args]
        command += ["--paseo-bin", str(self.paseo_bin), "--probe-script", str(self.probe_path), "--json"]
        result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=60)
        for canary in (SECRET, PASSWORD, "private-endpoint"):
            self.assertNotIn(canary, result.stdout + result.stderr)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def install(self, *args, expected=0):
        return self.run_script("install.py", "--packs", "core", "--disable-auto-archive", *args, expected=expected)

    def config(self):
        return json.loads(self.config_path.read_text())

    def assert_original_owned(self):
        self.assertEqual(self.config(), self.original)
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for name in ("paseo-orchestrate", "human-output-gate"):
                self.assertFalse((self.home / relative / name).is_symlink())

    def test_dry_run_has_no_file_changes(self):
        before = tree_snapshot(self.root)
        receipt = self.install("--dry-run", "--keep-existing-profiles")
        self.assertTrue(receipt["dryRun"])
        self.assertEqual(before, tree_snapshot(self.root))

    def antigravity_profiles(self):
        profiles = self.paseo_home / "plugin-data/antigravity-accounts/profiles"
        for name, child in (("p1", "config"), ("p2", "antigravity-cli")):
            kit_home = profiles / name / "kit-home"
            (kit_home / ".gemini" / child).mkdir(parents=True)
            kit_home.chmod(0o700)
            (kit_home / ".gemini").chmod(0o700)
        return profiles

    def test_antigravity_profiles_install_verify_repair_rollback(self):
        profiles = self.antigravity_profiles()
        before = tree_snapshot(profiles)
        preview = self.install("--dry-run")
        self.assertEqual(tree_snapshot(profiles), before)
        self.assertEqual([s["cli"] for s in preview["skills"] if s["cli"].startswith("antigravity-profile:")],
                         ["antigravity-profile:p1", "antigravity-profile:p2"])
        # Host-provided external skills, including pptx, must also be visible.
        lock = json.loads((ROOT / "kit.lock.json").read_text())
        external = {s["name"] for pack in ("core", "docs")
                    for s in lock["packs"][pack]["externalSkills"]}
        self.assertIn("pptx", external)
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for name in external:
                path = self.home / relative / name
                path.mkdir(parents=True)
                (path / "SKILL.md").write_text("host skill")
        receipt = self.install("--packs", "core,docs")
        for name in ("p1", "p2"):
            kit_home = profiles / name / "kit-home"
            link = kit_home / ".gemini/config/skills"
            self.assertTrue(link.is_symlink())
            self.assertEqual(os.readlink(link), str(self.home / ".gemini/config/skills"))
            for directory in (kit_home, kit_home / ".gemini"):
                self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((profiles / "p2/kit-home/.gemini/config").stat().st_mode), 0o700)
        flags = ("--packs", "core,docs", "--check-external-skills")
        verified = self.run_script("verify_setup.py", *flags)
        self.assertEqual(len(verified["antigravityProfiles"]), 2)
        for profile in verified["antigravityProfiles"]:
            self.assertEqual(profile["state"], "symlink")
            self.assertTrue(profile["readable"])
            self.assertEqual(profile["missingSkills"], [])
        pptx = self.home / ".gemini/config/skills/pptx/SKILL.md"
        pptx.unlink()
        missing = self.run_script("verify_setup.py", *flags, expected=1)
        self.assertTrue(all("pptx" in p["missingSkills"] for p in missing["antigravityProfiles"]))
        pptx.write_text("host skill")
        link = profiles / "p1/kit-home/.gemini/config/skills"
        link.unlink()
        missing = self.run_script("verify_setup.py", *flags, expected=1)
        self.assertIn("ANTIGRAVITY_PROFILE_SKILLS_UNREADABLE:p1", missing["errors"])
        repaired = self.run_script("upgrade.py", "--repair")
        self.assertTrue(self.run_script("verify_setup.py", *flags)["ok"])
        self.run_script("rollback.py", repaired["installation"]["journal"])
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(tree_snapshot(profiles), before)

    def test_antigravity_profiles_preserve_entities_and_external_symlinks(self):
        profiles = self.antigravity_profiles()
        directory = profiles / "p1/kit-home/.gemini/config/skills"
        directory.mkdir()
        (directory / "important").write_text("operator data")
        link = profiles / "p2/kit-home/.gemini/config/skills"
        link.parent.mkdir()
        link.symlink_to(self.root / "third-party-missing")
        before = tree_snapshot(profiles)
        receipt = self.install()
        statuses = {s["cli"]: s["status"] for s in receipt["skills"]}
        self.assertEqual(statuses["antigravity-profile:p1"], "preserved_host_dir")
        self.assertEqual(statuses["antigravity-profile:p2"], "preserved_external_symlink")
        for action in ("--check", "--plan"):
            snapshot = tree_snapshot(self.root)
            result = self.run_script("upgrade.py", action)
            self.assertIn(str(link), result["brokenLinks"])
            self.assertEqual(tree_snapshot(self.root), snapshot)
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(tree_snapshot(profiles), before)

    def test_antigravity_profiles_core_only_skips_symlinked_directories(self):
        profiles = self.antigravity_profiles()
        (profiles / "alias").symlink_to(profiles / "p1")
        (profiles / "linked-home").mkdir()
        (profiles / "linked-home/kit-home").symlink_to(profiles / "p1/kit-home")
        (profiles / "file").write_text("not a profile")
        (profiles / "legacy-only/home").mkdir(parents=True)
        receipt = self.install()
        verified = self.run_script("verify_setup.py")
        self.assertEqual([p["profile"] for p in verified["antigravityProfiles"]], ["p1", "p2"])
        self.run_script("rollback.py", receipt["journal"])

    def test_antigravity_profile_old_home_link_repair_and_restore(self):
        profiles = self.antigravity_profiles()
        first = self.install()
        state_path = self.paseo_home / "kit-state.json"
        state = json.loads(state_path.read_text())
        old_home = self.root / "old-home"
        state["homeDir"] = str(old_home)
        write_json(state_path, state)
        link = profiles / "p1/kit-home/.gemini/config/skills"
        link.unlink()
        link.symlink_to(old_home / ".gemini/config/skills")
        repaired = self.run_script("upgrade.py", "--repair")
        self.assertEqual(link.resolve(), self.home / ".gemini/config/skills")
        self.run_script("rollback.py", repaired["installation"]["journal"])
        self.assertEqual(os.readlink(link), str(old_home / ".gemini/config/skills"))
        # Restore the original transaction's link before rolling it back.
        link.unlink()
        link.symlink_to(self.home / ".gemini/config/skills")
        self.run_script("rollback.py", first["journal"])

    def test_complete_install_permissions_profiles_environment_and_links(self):
        receipt = self.install("--keep-existing-profiles")
        self.assertTrue(receipt["ok"])
        self.assertEqual(receipt["status"], "ready")
        config = self.config()
        self.assertEqual(config["daemon"]["agentProfiles"][:5], self.old_profiles)
        profiles = {p["id"]: p for p in config["daemon"]["agentProfiles"][5:]}
        self.assertEqual(len(profiles), 13)
        self.assertEqual(profiles["kit_fast_worker_hydrogen"]["modeId"], "accept-edits")
        self.assertEqual(profiles["kit_frontend_gemini"]["modeId"], "accept-edits")
        self.assertEqual(profiles["kit_frontend_gemini"]["model"], "gemini-4-neon")
        self.assertEqual(profiles["kit_frontend_gemini"]["thinkingOptionId"], "xhigh")
        self.assertNotIn("options", profiles["kit_frontend_gemini"])
        self.assertNotIn("modeId", profiles["kit_researcher_grok"])
        self.assertFalse(config["daemon"]["autoArchiveAfterMerge"])
        providers = config["agents"]["providers"]
        self.assertEqual(providers, self.original["agents"]["providers"])
        self.assertEqual(receipt["providers"], [])
        for key in ("backup", "journal", "receipt"):
            self.assertEqual(stat.S_IMODE(Path(receipt[key]).stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.config_path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.paseo_home / "kit-receipts").stat().st_mode), 0o700)
        self.assertEqual((self.paseo_home / "reload-calls").read_text().splitlines(), ["reload", "reload"])
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for skill in ("paseo-orchestrate", "human-output-gate"):
                path = self.home / relative / skill
                self.assertTrue(path.is_symlink())
                self.assertEqual(path.resolve(), ROOT / "skills" / skill)
        for canary in (SECRET, PASSWORD, "private-endpoint"):
            self.assertNotIn(canary, Path(receipt["receipt"]).read_text())

    def test_host_entity_and_external_symlink_preserved_by_install_and_rollback(self):
        skill_root = self.home / ".codex/skills"
        skill_root.mkdir(parents=True)
        for name in ("paseo-orchestrate", "frontend-design", "deep-learning-training", "cityu-hpc", "eehpc", "codex-ppt"):
            directory = skill_root / name
            directory.mkdir()
            (directory / "SKILL.md").write_text("host content " + name)
        external = self.root / "external"
        external.mkdir()
        (external / "SKILL.md").write_text("external content")
        (skill_root / "human-output-gate").symlink_to(external)
        before = tree_snapshot(skill_root)
        receipt = self.install()
        self.assertEqual(before, tree_snapshot(skill_root))
        states = {s["skill"]: s["status"] for s in receipt["skills"] if s["cli"] == "codex"}
        self.assertEqual(states["paseo-orchestrate"], "preserved_host_dir")
        self.assertEqual(states["human-output-gate"], "preserved_external_symlink")
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(before, tree_snapshot(skill_root))

    def test_owned_rollback_preserves_unrelated_edits_and_user_profile(self):
        receipt = self.install()
        config = self.config()
        user_profile = {"id": "custom-profile", "name": "User Custom", "provider": "codex"}
        config["daemon"]["agentProfiles"].append(user_profile)
        config["plugins"] = {"user-added": {"source": "directory", "path": "/tmp/user-plugin", "enabled": True}}
        config["agents"]["providers"]["user-worker"] = {"extends": "codex", "label": "User Worker"}
        config["daemon"]["mcp"]["enabled"] = True
        write_json(self.config_path, config)
        self.run_script("rollback.py", receipt["journal"])
        actual = self.config()
        expected = copy.deepcopy(self.original)
        expected["daemon"]["agentProfiles"].append(user_profile)
        expected["plugins"] = config["plugins"]
        expected["agents"]["providers"]["user-worker"] = {"extends": "codex", "label": "User Worker"}
        expected["daemon"]["mcp"]["enabled"] = True
        self.assertEqual(actual, expected)
        self.assertEqual(json.loads(Path(receipt["journal"]).read_text())["status"], "rolled_back")
        for relative in (".codex", ".gemini", ".grok"):
            self.assertFalse((self.home / relative).exists())

    def test_every_failure_stage_automatically_rolls_back(self):
        for step in FAIL_STEPS:
            with self.subTest(step=step):
                receipt = self.install("--simulate-fail-at", step, expected=1)
                self.assertEqual(receipt["error"], "SIMULATED_" + step.upper())
                self.assertTrue(receipt["rollback"]["ok"])
                self.assert_original_owned()
                self.assertNotIn(SECRET, Path(receipt["receipt"]).read_text())

    def test_no_auto_rollback_leaves_journal_for_explicit_rollback(self):
        receipt = self.install("--simulate-fail-at", "after_skills_link", "--no-auto-rollback", expected=1)
        self.assertNotIn("rollback", receipt)
        self.assertEqual(len(self.config()["daemon"]["agentProfiles"]), 18)
        self.run_script("rollback.py", receipt["journal"], "--no-reload")
        self.assert_original_owned()
        again = self.run_script("rollback.py", receipt["journal"], "--no-reload")
        self.assertEqual(again["status"], "rolled_back")

    def test_unlocked_external_skills_rejected_before_any_write(self):
        lock = json.loads((ROOT / "kit.lock.json").read_text())
        lock["packs"]["core"]["externalSkills"][0].update(
            pinnedCommit=None, skillSubdir=None, lockStatus="unpinned_pending_stage3")
        lock_path = self.root / "unlocked-kit.lock.json"
        write_json(lock_path, lock)
        before = tree_snapshot(self.root)
        receipt = self.install("--install-external-skills", "--lock-file", lock_path, expected=1)
        self.assertEqual(receipt["error"], "EXTERNAL_SKILL_NOT_LOCKED")
        self.assertEqual(before, tree_snapshot(self.root))

    def test_invalid_local_and_external_skill_names_rejected_before_any_write(self):
        lock_path = self.root / "invalid-name-kit.lock.json"
        invalid_names = ("../../escaped-link", "/tmp/abs", "a/b", ".", "..", "a\\b", "nul\x00name",
                         "", " leading", "trailing ", None, 7, ["skill"], {"name": "skill"})
        for field in ("localSkills", "externalSkills"):
            for name in invalid_names:
                with self.subTest(field=field, name=name):
                    lock = json.loads((ROOT / "kit.lock.json").read_text())
                    if field == "localSkills":
                        lock["packs"]["core"][field] = [name]
                    else:
                        lock["packs"]["core"][field][0]["name"] = name
                    write_json(lock_path, lock)
                    before = tree_snapshot(self.root)
                    for script, flags in (("install.py", ()),
                                          ("install.py", ("--install-external-skills",)),
                                          ("verify_setup.py", ("--check-external-skills",))):
                        receipt = self.run_script(script, "--lock-file", lock_path, *flags, expected=1)
                        self.assertFalse(receipt["ok"])
                        self.assertEqual(receipt["error"], "INVALID_SKILL_NAME")
                        self.assertEqual(before, tree_snapshot(self.root))

    def test_kit_lock_all_external_skills_pinned_valid(self):
        lock = json.loads((ROOT / "kit.lock.json").read_text())
        self.assertEqual(lock["kitVersion"], KIT_VERSION)
        skills = [skill for pack in lock["packs"].values() for skill in pack["externalSkills"]]
        self.assertEqual(len(skills), 10)
        self.assertEqual(len({skill["name"] for skill in skills}), 10)
        for skill in skills:
            with self.subTest(skill=skill["name"]):
                self.assertRegex(skill["pinnedCommit"], r"\A[0-9a-fA-F]{40}\Z")
                subdir = skill["skillSubdir"]
                self.assertIsInstance(subdir, str)
                self.assertTrue(subdir.strip())
                self.assertFalse(Path(subdir).is_absolute())
                self.assertNotIn("..", Path(subdir).parts)
                self.assertEqual(skill["lockStatus"], "pinned")

    def test_locked_external_skills_install_dedup_idempotent_and_rollback(self):
        git = shutil.which("git")
        repo = self.root / "skill-repo"
        repo.mkdir()
        nested = repo / "skills/nested"
        nested.mkdir(parents=True)
        (repo / "SKILL.md").write_text("root pinned content\n")
        (nested / "SKILL.md").write_text("nested pinned content\n")

        def git_run(*arguments):
            result = subprocess.run([git, "-C", str(repo), *arguments], env=self.env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout.strip()

        git_run("init")
        git_run("add", ".")
        git_run("-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-m", "Pinned skills")
        commit = git_run("rev-parse", "HEAD")
        # The pinned commit differs from HEAD, so checkout must actually run.
        (repo / "SKILL.md").write_text("new unpinned content\n")
        git_run("add", ".")
        git_run("-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-m", "Later content")
        calls_path = self.root / "git-calls.jsonl"
        git_wrapper = self.bin / "git"
        git_wrapper.unlink()
        git_wrapper.write_text(f"#!{sys.executable}\n" + f"""
import json, os, sys
with open({str(calls_path)!r}, 'a') as stream:
    stream.write(json.dumps(sys.argv[1:]) + '\\n')
os.execv({git!r}, [{git!r}, *sys.argv[1:]])
""")
        git_wrapper.chmod(0o755)
        skills = [{"name": name, "repo": str(repo), "pinnedCommit": commit,
                   "skillSubdir": subdir, "lockStatus": "pinned"}
                  for name, subdir in (("external-root", "."), ("external-nested", "skills/nested"))]
        lock = json.loads((ROOT / "kit.lock.json").read_text())
        lock["packs"]["core"]["externalSkills"] = [skills[0]]
        lock["packs"]["docs"]["externalSkills"] = [skills[1]]
        lock_path = self.root / "local-kit.lock.json"
        write_json(lock_path, lock)
        arguments = ("--packs", "core,docs", "--lock-file", lock_path)
        original_home = tree_snapshot(self.home)
        first = self.install(*arguments, "--install-external-skills")
        self.assertTrue(first["ok"])
        first_config, first_links = self.config(), tree_snapshot(self.home)
        receipt_root = self.paseo_home / "kit-receipts"
        checkouts = list((self.paseo_home / "kit-cache/external").glob("*"))
        self.assertEqual(len(checkouts), 1)
        checkout = checkouts[0]
        self.assertFalse((checkout / ".git/HEAD").read_text().startswith("ref:"))
        self.assertEqual((checkout / ".git/HEAD").read_text().strip(), commit)
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for skill, source in (("external-root", checkout), ("external-nested", checkout / "skills/nested")):
                link = self.home / relative / skill
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.resolve(), source)
                self.assertEqual((link / "SKILL.md").read_text(),
                                 "root pinned content\n" if skill == "external-root" else "nested pinned content\n")
        before = tree_snapshot(self.root)
        verified = self.run_script("verify_setup.py", *arguments, "--check-external-skills")
        self.assertTrue(verified["ok"])
        self.assertEqual(before, tree_snapshot(self.root))
        for cli, relative in (("codex", ".codex/skills"), ("antigravity", ".gemini/config/skills"),
                              ("grok", ".grok/skills")):
            for skill in skills:
                with self.subTest(cli=cli, missing=skill["name"]):
                    link = self.home / relative / skill["name"]
                    target = os.readlink(link)
                    link.unlink()
                    missing = self.run_script("verify_setup.py", *arguments, "--check-external-skills", expected=1)
                    self.assertIn("SKILL_UNREADABLE:" + cli + ":" + skill["name"], missing["errors"])
                    link.symlink_to(target, target_is_directory=True)
        skill_file = checkout / "skills/nested/SKILL.md"
        content = skill_file.read_text()
        skill_file.unlink()
        missing = self.run_script("verify_setup.py", *arguments, "--check-external-skills", expected=1)
        for cli in ("codex", "antigravity", "grok"):
            self.assertIn("SKILL_UNREADABLE:" + cli + ":external-nested", missing["errors"])
        self.assertTrue(self.run_script("verify_setup.py", *arguments)["ok"])
        skill_file.write_text(content)
        second = self.install(*arguments, "--install-external-skills")
        self.assertEqual(self.config(), first_config)
        self.assertTrue(all(item["status"] == "linked" for item in second["skills"]))
        self.assertEqual(tree_snapshot(self.home), first_links)
        self.assertTrue(self.run_script("verify_setup.py", *arguments, "--check-external-skills")["ok"])
        checkouts = list((self.paseo_home / "kit-cache/external").glob("*"))
        self.assertEqual(len(checkouts), 1)
        calls = [json.loads(line) for line in calls_path.read_text().splitlines()]
        self.assertEqual(sum(call[0] == "clone" for call in calls), 1)
        self.assertEqual(sum(call[-3:] == ["checkout", "--detach", commit] for call in calls), 1)
        for receipt in (first, second):
            for key in ("backup", "journal", "receipt"):
                self.assertEqual(stat.S_IMODE(Path(receipt[key]).stat().st_mode), 0o600)
        self.run_script("rollback.py", second["journal"])
        self.assertEqual(self.config(), first_config)
        self.assertEqual(tree_snapshot(self.home), first_links)
        self.run_script("rollback.py", first["journal"])
        self.assert_original_owned()
        self.assertEqual(tree_snapshot(self.home), original_home)

    def test_remove_profile_ids_and_rollback_restores_order(self):
        remove = {"id": "custom-legacy", "name": "Old Custom Role", "provider": "codex"}
        keep = {"id": "custom-keep", "name": "My Role", "provider": "codex"}
        self.original["daemon"]["agentProfiles"].insert(1, remove)
        self.original["daemon"]["agentProfiles"].insert(4, keep)
        write_json(self.config_path, self.original)
        for flags in ((), ("--replace-legacy-profiles",)):
            with self.subTest(flags=flags):
                receipt = self.install(*flags, "--remove-profile-ids", " custom-legacy, absent-id, ")
                profiles = self.config()["daemon"]["agentProfiles"]
                self.assertNotIn(remove, profiles)
                self.assertIn(keep, profiles)
                if flags:
                    self.assertFalse(any(p["id"].startswith("legacy-") for p in profiles))
                else:
                    self.assertEqual(profiles[:6], [p for p in self.original["daemon"]["agentProfiles"]
                                                   if p != remove])
                owned = json.loads(Path(receipt["journal"]).read_text())["owned"]["profiles"]
                self.assertIn(remove["id"], owned["ids"])
                self.assertNotIn(keep["id"], owned["ids"])
                self.assertIn({"index": 1, "value": remove}, owned["original"])
                self.run_script("rollback.py", receipt["journal"])
                self.assert_original_owned()

    def test_replace_legacy_profiles_restores_original_order_and_keeps_custom(self):
        custom = {"id": "mine", "name": "Different Role", "provider": "codex"}
        self.original["daemon"]["agentProfiles"].insert(2, custom)
        write_json(self.config_path, self.original)
        receipt = self.install("--replace-legacy-profiles")
        profiles = self.config()["daemon"]["agentProfiles"]
        self.assertEqual(len(profiles), 14)  # Thirteen kit profiles plus the preserved custom profile.
        self.assertEqual(profiles[0], custom)
        self.assertFalse(any(p["id"].startswith("legacy-") for p in profiles))
        self.run_script("rollback.py", receipt["journal"])
        self.assert_original_owned()

    def test_repeated_install_is_idempotent_and_second_rollback_restores_first(self):
        first = self.install()
        config = self.config()
        links = tree_snapshot(self.home)
        second = self.install()
        self.assertEqual(self.config(), config)
        self.assertEqual(tree_snapshot(self.home), links)
        self.run_script("rollback.py", second["journal"])
        self.assertEqual(self.config(), config)
        self.assertEqual(tree_snapshot(self.home), links)
        self.run_script("rollback.py", first["journal"])
        self.assert_original_owned()

    def test_verify_normal_and_missing_agy_are_readonly_and_redacted(self):
        installed = self.install()
        self.assertEqual(installed["status"], "ready")
        self.assertTrue(all(p["status"] == "enabled" and p["reasons"] == [] for p in installed["profiles"]))
        for missing in (False, True):
            with self.subTest(missing_agy=missing):
                if missing:
                    (self.bin / "agy").unlink()
                before = tree_snapshot(self.root)
                receipt = self.run_script("verify_setup.py")
                self.assertTrue(receipt["ok"])
                self.assertEqual(receipt["status"], "ready")
                self.assertEqual(len(receipt["kitProfiles"]), 13)
                self.assertEqual(receipt["pendingProviders"], ["antigravity"] if missing else [])
                for p in receipt["kitProfiles"]:
                    self.assertEqual(p["status"], "pending_enable" if missing and p["provider"] == "antigravity" else "enabled")
                self.assertEqual(len(receipt["legacyProfiles"]), 5)
                planner = next(p for p in receipt["kitProfiles"] if p["id"] == "kit_planner_gpt")
                self.assertEqual(planner["options"]["sandbox_mode"], "read-only")
                self.assertFalse(planner["options"]["multi_agent_v2"])
                self.assertEqual(before, tree_snapshot(self.root))
                item = receipt["skillDirectories"]["codex"]
                self.assertEqual(item["discovery"], "directory_readable_discovery_unverified")

    def test_empty_modes_omit_mode_and_offline_or_missing_model_is_pending(self):
        for provider in self.capabilities["providers"]:
            if provider["provider"] == "antigravity":
                provider["modes"] = []
            if provider["provider"] == "grok":
                provider["status"] = "unavailable"
                provider["models"] = []
        write_json(self.catalog_path, self.capabilities)
        receipt = self.install()
        self.assertEqual(receipt["status"], "pending_enable")
        profiles = {p["id"]: p for p in self.config()["daemon"]["agentProfiles"]}
        for name in ("kit_fast_worker_hydrogen", "kit_frontend_gemini", "kit_researcher_grok"):
            self.assertNotIn("modeId", profiles[name])
            self.assertEqual(next(p for p in receipt["profiles"] if p["id"] == name)["status"], "pending_enable")
            if name != "kit_researcher_grok":
                self.assertIn("mode_unverified", next(p for p in receipt["profiles"] if p["id"] == name)["reasons"])

    def test_verify_rejects_profile_security_drift(self):
        self.install()
        baseline = self.config()
        missing = object()
        cases = [(p["id"], ("provider",), "grok" if p["provider"] == "codex" else "codex", "provider_mismatch") for p in self.templates]
        for profile_id in ("kit_researcher_grok",):
            cases.extend((profile_id, ("options", "auto_accept"), value, "auto_accept_not_false")
                         for value in (True, 0, missing))
        for profile_id in ("kit_developer_sol61", "kit_validator_sol61", "kit_planner_gpt", "kit_specialist_astra"):
            cases.extend((profile_id, ("options", "features", "multi_agent_v2"), value, "multi_agent_v2_not_false")
                         for value in (True, 0, missing))
        for profile_id in ("kit_planner_gpt", "kit_validator_sol61"):
            cases.extend((profile_id, ("options", "sandbox_mode"), value, "sandbox_mode_mismatch")
                         for value in ("danger-full-access", missing))
        for profile_id, keys, value, reason in cases:
            with self.subTest(profile=profile_id, field=keys, value="missing" if value is missing else value):
                config = copy.deepcopy(baseline)
                profile = next(p for p in config["daemon"]["agentProfiles"] if p["id"] == profile_id)
                target = profile
                for key in keys[:-1]:
                    target = target[key]
                if value is missing:
                    target.pop(keys[-1])
                else:
                    target[keys[-1]] = value
                write_json(self.config_path, config)
                before = tree_snapshot(self.root)
                receipt = self.run_script("verify_setup.py", expected=1)
                self.assertTrue(receipt["schema"]["ok"])
                self.assertFalse(receipt["ok"])
                self.assertIn("PROFILE_SECURITY_DRIFT:" + profile_id + ":" + reason, receipt["errors"])
                self.assertEqual(before, tree_snapshot(self.root))

    def test_verify_rejects_acp_full_access_even_when_advertised(self):
        self.install()
        baseline = self.config()
        provider = next(p for p in self.capabilities["providers"] if p["provider"] == "antigravity")
        provider["modes"].append({"id": "full-access"})
        write_json(self.catalog_path, self.capabilities)
        for profile_id in ("kit_worker_neon", "kit_fast_worker_hydrogen", "kit_frontend_gemini"):
            with self.subTest(profile=profile_id):
                config = copy.deepcopy(baseline)
                profile = next(p for p in config["daemon"]["agentProfiles"] if p["id"] == profile_id)
                profile["modeId"] = "full-access"
                write_json(self.config_path, config)
                receipt = self.run_script("verify_setup.py", expected=1)
                self.assertTrue(receipt["schema"]["ok"])
                self.assertIn("PROFILE_SECURITY_DRIFT:" + profile_id + ":full_access_mode", receipt["errors"])

    def test_final_install_receipt_clears_transient_probe_errors(self):
        initial = copy.deepcopy(self.capabilities)
        for provider in initial["providers"]:
            provider.update(status="loading", models=[], error="COLD_CACHE")
        initial_path = self.root / "initial-catalog.json"
        write_json(initial_path, initial)
        self.env["KIT_TEST_INITIAL_CATALOG"] = str(initial_path)
        receipt = self.install()
        self.assertEqual(receipt["status"], "ready")
        self.assertTrue(all(p["status"] == "enabled" and p["reasons"] == [] for p in receipt["profiles"]))

    def test_nonempty_modes_without_required_modes_stay_pending(self):
        for provider in self.capabilities["providers"]:
            if provider["provider"] != "grok":
                provider["modes"] = [{"id": "unsupported"}]
        write_json(self.catalog_path, self.capabilities)
        receipt = self.install()
        self.assertEqual(receipt["status"], "pending_enable")
        profiles = {p["id"]: p for p in self.config()["daemon"]["agentProfiles"]}
        verified = self.run_script("verify_setup.py", expected=1)
        self.assertFalse(verified["ok"])
        self.assertIn("PROFILES_PENDING_ENABLE", verified["errors"])
        for summaries in (receipt["profiles"], verified["kitProfiles"]):
            for summary in summaries:
                if summary["provider"] != "grok":
                    self.assertEqual(summary["status"], "pending_enable")
                    self.assertIn("mode_unverified", summary["reasons"])
                    self.assertNotIn("modeId", profiles[summary["id"]])
                else:
                    self.assertEqual(summary["status"], "enabled")
                    self.assertNotIn("mode_unverified", summary["reasons"])

    def test_verify_rejects_advertised_modes_outside_profile_requirements(self):
        self.install()
        config = self.config()
        for provider in self.capabilities["providers"]:
            provider["modes"].append({"id": "unsupported"})
        write_json(self.catalog_path, self.capabilities)
        for profile in config["daemon"]["agentProfiles"]:
            if profile["id"].startswith("kit_"):
                profile["modeId"] = "unsupported"
        write_json(self.config_path, config)
        receipt = self.run_script("verify_setup.py", expected=1)
        self.assertFalse(receipt["ok"])
        self.assertIn("PROFILES_PENDING_ENABLE", receipt["errors"])
        for summary in receipt["kitProfiles"]:
            if summary["id"] == "kit_researcher_grok":
                self.assertEqual(summary["status"], "enabled")
                self.assertNotIn("mode_unverified", summary["reasons"])
            else:
                self.assertEqual(summary["status"], "pending_enable")
                self.assertIn("mode_unverified", summary["reasons"])

    def test_removed_modes_remain_unverified_after_catalog_recovers(self):
        initial = copy.deepcopy(self.capabilities)
        for provider in initial["providers"]:
            if provider["provider"] in ("codex", "antigravity"):
                provider.update(status="loading", modes=[])
        initial_path = self.root / "initial-catalog.json"
        write_json(initial_path, initial)
        self.env["KIT_TEST_INITIAL_CATALOG"] = str(initial_path)
        receipt = self.install()
        self.assertEqual(receipt["status"], "pending_enable")
        for summary in receipt["profiles"]:
            if summary["provider"] in ("codex", "antigravity"):
                self.assertEqual(summary["status"], "pending_enable")
                self.assertEqual(summary["reasons"], ["mode_unverified"])
            else:
                self.assertEqual(summary["status"], "enabled")

    def test_cli_model_mismatch_marks_profiles_pending(self):
        self.env["KIT_CLI_MODEL_MISMATCH"] = "1"
        receipt = self.install()
        workers = [p for p in receipt["profiles"] if p["id"].startswith("kit_")]
        self.assertTrue(all(p["status"] == "pending_enable" for p in workers))

    def test_existing_worker_and_kit_profile_are_restored(self):
        self.original["agents"]["providers"]["codex-worker"] = {"extends": "codex", "label": "Existing Worker"}
        previous = copy.deepcopy(self.templates[2])
        previous["name"] = "Existing Kit Developer"
        self.original["daemon"]["agentProfiles"].insert(1, previous)
        write_json(self.config_path, self.original)
        receipt = self.install()
        self.run_script("rollback.py", receipt["journal"])
        self.assert_original_owned()

    def test_no_auto_archive_flag_keeps_original_value(self):
        receipt = self.run_script("install.py")
        self.assertTrue(self.config()["daemon"]["autoArchiveAfterMerge"])
        self.run_script("rollback.py", receipt["journal"])
        self.assert_original_owned()

    def test_absent_containers_and_auto_archive_restore_cleanly(self):
        self.original = {"version": 1}
        write_json(self.config_path, self.original)
        receipt = self.install()
        self.run_script("rollback.py", receipt["journal"])
        self.assert_original_owned()

    def test_rollback_never_deletes_entity_replacing_owned_link(self):
        receipt = self.install()
        path = self.home / ".codex/skills/paseo-orchestrate"
        path.unlink()
        path.mkdir()
        (path / "important").write_text("operator data")
        result = self.run_script("rollback.py", receipt["journal"], expected=1)
        self.assertEqual(result["error"], "ROLLBACK_LINK_CONFLICT")
        self.assertEqual((path / "important").read_text(), "operator data")

    def test_real_schema_valid_and_invalid_and_sensitive_error_redaction(self):
        for data, expected in ((self.original, True), ({"daemon": {"autoArchiveAfterMerge": "wrong"}}, False),
                               ({"daemon": {"auth": {"password": SECRET}}}, False),
                               ({"agents": {"providers": {"bad-worker": {"extends": SECRET}}}}, False)):
            with self.subTest(valid=expected):
                candidate = self.root / "schema-candidate.json"
                write_json(candidate, data)
                result = subprocess.run([NODE, str(SCRIPTS / "probe_capabilities.mjs"),
                                         "--validate-config", str(candidate)], env=self.env,
                                        capture_output=True, text=True, timeout=30)
                receipt = json.loads(result.stdout)
                self.assertEqual(receipt["ok"], expected)
                self.assertEqual(result.returncode, 0 if expected else 1)
                self.assertEqual(receipt["paseoVersion"], json.loads((REAL_CLI / "package.json").read_text())["version"])
                self.assertNotIn(SECRET, result.stdout + result.stderr)
                self.assertNotIn(PASSWORD, result.stdout + result.stderr)
                self.assertEqual(bool(receipt["errors"]), not expected)

    def test_real_probe_offline_readonly_creates_nothing(self):
        before = tree_snapshot(self.root)
        result = subprocess.run([NODE, str(SCRIPTS / "probe_capabilities.mjs"),
                                 "--home", str(self.paseo_home), "--cwd", str(self.root),
                                 "--timeout", "200", "--read-only"], env=self.env,
                                capture_output=True, text=True, timeout=30)
        receipt = json.loads(result.stdout)
        self.assertFalse(receipt["daemonReachable"])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(tree_snapshot(self.root), before)

    def test_real_probe_refreshes_cold_snapshot_and_closes_on_provider_error(self):
        self.check_probe_fixture()

    def test_modern_public_probe(self):
        for readonly, password in ((False, False), (True, False), (True, True)):
            with self.subTest(readonly=readonly, password=password):
                self.check_probe_fixture(modern=True, readonly=readonly, password=password)

    def test_local_credential_precedes_wrong_environment_password(self):
        for readonly in (False, True):
            with self.subTest(readonly=readonly):
                self.check_probe_fixture(modern=True, readonly=readonly, password=True)

    def test_environment_password_without_local_credential(self):
        self.check_probe_fixture(modern=True, password=True, no_token=True)

    def test_target_password_precedes_local_credential(self):
        self.check_probe_fixture(modern=True, password=True, target_password=True)

    def test_modern_probe_closes_after_connect_failure(self):
        self.check_probe_fixture(modern=True, connect_fail=True)

    def test_legacy_probe_readonly_refuses_writing_connector(self):
        self.check_probe_fixture(readonly=True)

    def check_probe_fixture(self, modern=False, readonly=False, password=False, connect_fail=False,
                            no_token=False, target_password=False):
        cli = self.root / "cli-fixture"
        (cli / "dist/utils").mkdir(parents=True, exist_ok=True)
        # Legacy fixture intentionally lacks the public server/client exports.
        write_json(cli / "package.json", {"name": "@getpaseo/cli", "version": "0.18.1", "type": "module"})
        (cli / "dist/utils/client.js").write_text("""
import {writeFileSync} from 'node:fs';
const check = options => {if(options.cwd !== process.env.KIT_EXPECT_CWD) throw Error('CWD_MISSING');};
export async function connectToDaemon(options) {
  if(options.target.home !== process.env.PASEO_HOME) throw Error('HOME_MISSING');
  let snapshotCalls = 0;
  let modesLoaded = false;
  const modelCalls = [];
  return {
    async getProvidersSnapshot(options) {
      check(options); snapshotCalls++;
      const ready = snapshotCalls > 1 && modesLoaded;
      return {entries:[{provider:'good',enabled:ready,status:ready?'ready':'loading'},
                       {provider:'bad',enabled:false,status:ready?'unavailable':'loading'}]};
    },
    async listProviderModels(provider, options) {
      if (options !== undefined) check(options);
      modelCalls.push([provider, options === undefined ? 'unscoped' : 'scoped']);
      if(provider==='bad') throw Error(process.env.KIT_CANARY);
      return {models:[{id:'model',label:'Model',thinkingOptions:[{id:'high'}]}, {id:'plain',label:'Plain'}]};
    },
    async listProviderModes(provider, options) {check(options); modesLoaded=true; return {modes:[{id:'default'}]};},
    getLastServerInfoMessage() {return {version:'0.18.1'};},
    async close() {writeFileSync(process.env.KIT_CLOSED, JSON.stringify({snapshotCalls,modesLoaded,modelCalls}));}
  };
}
""")
        if modern:
            source = cli / "dist/utils/client.js"
            mock = cli / "mock.js"
            mock.write_text(source.read_text())
            source.unlink()
            for package, export, body in (
                ("server", "daemon-control", """
export async function waitForDaemonReady(home) {
 if(home!==process.env.PASEO_HOME) throw Error('HOME_MISSING');
 return {listen:'localhost:1234'};
}
export function readLocalCredentialForTarget() {return process.env.KIT_NO_TOKEN ? null : 'fixture-token';}
"""),
                ("client", "node", """
import {connectToDaemon} from '../../../mock.js';
export function parseHostTarget() {return process.env.KIT_TARGET_PASSWORD ? {password:'target-password'} : {};}
export function createHostClient(listen, options) {
 if(!options.clientId.startsWith('kit_') || options.reconnect.enabled || options.clientType!=='cli') throw Error('OPTIONS');
 if(process.env.KIT_TARGET_PASSWORD) {
  if(options.password!=='target-password' || options.localCredential) throw Error('TARGET_AUTH');
 } else if(!process.env.KIT_NO_TOKEN) {
  if(options.password || options.localCredential?.()!=='fixture-token') throw Error('TOKEN_PRIORITY');
 } else if(options.password!==process.env.PASEO_PASSWORD || options.localCredential) throw Error('AUTH');
 let inner;
 return {async connect() {inner=await connectToDaemon({target:{home:process.env.PASEO_HOME}});if(process.env.KIT_CONNECT_FAIL) throw Error(process.env.KIT_CANARY);},
 getProvidersSnapshot: o=>inner.getProvidersSnapshot(o),
 listProviderModels: (p,o)=>inner.listProviderModels(p,o),
 listProviderModes: (p,o)=>inner.listProviderModes(p,o),
 getLastServerInfoMessage: ()=>({version:'0.19.1'}), close: ()=>inner.close()};
}
""")):
                directory = cli / "node_modules/@getpaseo" / package
                directory.mkdir(parents=True, exist_ok=True)
                write_json(directory / "package.json", {"type": "module", "exports": {"./"+export: "./index.js"}})
                (directory / "index.js").write_text(body)
            write_json(cli / "package.json", {"name": "@getpaseo/cli", "version": "0.19.1", "type": "module"})
        closed = self.root / "closed"
        env = dict(self.env, PASEO_CLI_DIR=str(cli), KIT_CLOSED=str(closed), KIT_CANARY=SECRET)
        if no_token:
            env["KIT_NO_TOKEN"] = "1"
        if target_password:
            env["KIT_TARGET_PASSWORD"] = "1"
        if connect_fail:
            env["KIT_CONNECT_FAIL"] = "1"
        if password:
            env["PASEO_PASSWORD"] = SECRET
        result = subprocess.run([NODE, str(SCRIPTS / "probe_capabilities.mjs"), "--home", str(self.paseo_home),
                                 "--cwd", str(self.root)] + (["--read-only"] if readonly else []), env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        if connect_fail or (readonly and not modern):
            self.assertFalse(receipt["daemonReachable"])
            self.assertEqual(closed.exists(), connect_fail)
            self.assertNotIn(SECRET, result.stdout + result.stderr)
            return
        self.assertTrue(receipt["daemonReachable"])
        self.assertEqual(receipt["providers"][0]["status"], "ready")
        self.assertTrue(receipt["providers"][0]["enabled"])
        self.assertEqual(receipt["providers"][0]["modes"], [{"id": "default"}])
        self.assertEqual(receipt["providers"][1]["error"], "PROVIDER_QUERY_FAILED")
        self.assertEqual(receipt["providers"][1]["status"], "unavailable")
        self.assertFalse(receipt["providers"][1]["enabled"])
        self.assertEqual(json.loads(closed.read_text()), {"snapshotCalls": 2, "modesLoaded": True,
                         "modelCalls": [["good", "scoped"], ["good", "unscoped"],
                                        ["bad", "scoped"], ["bad", "unscoped"]]})
        self.assertEqual(receipt["cliModels"]["good"], [
            {"id": "model", "model": "Model", "thinkingOptionIds": ["high"],
             "defaultThinkingOptionId": None, "thinkingOptions": "high"},
            {"id": "plain", "model": "Plain", "thinkingOptionIds": [],
             "defaultThinkingOptionId": None, "thinkingOptions": "none"}])
        self.assertEqual(receipt["cliModels"]["bad"], [])
        self.assertNotIn(SECRET, result.stdout + result.stderr)


    def test_v140_legacy_provider_upgrade_and_rollback(self):
        old_profiles = json.loads(subprocess.check_output(
            [shutil.which("git"), "show", "057efea0c6954796b4817c5dd286eafbbacedabb:config/agent-profiles.template.json"], cwd=ROOT))
        old_workers = json.loads(subprocess.check_output(
            [shutil.which("git"), "show", "057efea0c6954796b4817c5dd286eafbbacedabb:config/worker-providers.template.json"], cwd=ROOT))
        self.assertEqual(len(old_profiles), 9)
        self.install()
        state_path = self.paseo_home / "kit-state.json"
        state = json.loads(state_path.read_text())
        state["kitVersion"] = "1.3.0"
        state["managed"]["profileIds"] = [p["id"] for p in old_profiles]
        state["managed"]["providers"] = list(old_workers)
        write_json(state_path, state)
        self.original["daemon"]["agentProfiles"] = old_profiles
        self.original["agents"]["providers"].update(old_workers)
        write_json(self.config_path, self.original)
        plan = self.run_script("upgrade.py", "--plan")
        self.assertEqual(plan["fromVersion"], "1.3.0")
        self.assertEqual(set(plan["providers"]["remove"]), set(old_workers))
        self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch")
        clean = self.config()
        self.assertFalse(set(old_workers) & clean["agents"]["providers"].keys())
        verified = self.run_script("verify_setup.py")
        self.assertEqual(verified["workers"], [])
        self.assertEqual(len(verified["kitProfiles"]), 13)
        drift = copy.deepcopy(clean)
        drift["agents"]["providers"].update(old_workers)
        write_json(self.config_path, drift)
        errors = self.run_script("verify_setup.py", expected=1)["errors"]
        for provider in old_workers:
            self.assertIn("DEPRECATED_KIT_PROVIDER:" + provider, errors)
        write_json(self.config_path, clean)
        self.run_script("upgrade.py", "--rollback")
        self.assertEqual(self.config(), self.original)
        self.assertEqual(json.loads(state_path.read_text()), state)

    def test_v140_empty_thinking_and_cli_none(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        from install import profile_readiness, thinking_ids
        self.assertEqual(thinking_ids({"thinkingOptions": " ,none, NONE, "}), [])
        self.env["KIT_CLI_NONE"] = "1"
        receipt = self.install()
        self.assertTrue(all(p["status"] == "enabled" for p in receipt["profiles"]))
        agy = [p for p in self.templates if p["id"].startswith("kit_agy_")]
        self.assertEqual(len(agy), 3)
        for template in agy:
            self.assertNotIn("thinkingOptionId", template)
            cli = {"antigravity": [{"id": template["model"], "thinkingOptions": "none"}]}
            self.assertEqual(profile_readiness(template, self.capabilities, cli)["status"], "enabled")
            bad = dict(template, thinkingOptionId="high")
            reasons = profile_readiness(bad, self.capabilities, cli)["reasons"]
            self.assertIn("thinking_unverified", reasons)
            self.assertIn("cli_catalog_unverified", reasons)

    def test_previous_release_upgrade_and_rollback(self):
        # Install the genuine preceding release in an isolated HOME, including
        # its old scripts, prompts and state, then check candidate migration.
        repo = self.root / "previous-kit"
        shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        for relative in ("kit.lock.json", "config/agent-profiles.template.json", "scripts/install.py", "scripts/rollback.py"):
            old = subprocess.check_output(
                ["git", "-C", str(ROOT), "show",
                 "911ba3e2fa15ad12b0d93318dd32179f4b0000a4:" + relative])
            (repo / relative).write_bytes(old)
        result = subprocess.run(
            [sys.executable, "-B", str(repo / "scripts/install.py"), "--packs", "core",
             "--keep-existing-profiles", "--paseo-home", str(self.paseo_home),
             "--home-dir", str(self.home), "--cwd", str(self.root),
             "--paseo-bin", str(self.paseo_bin), "--probe-script", str(self.probe_path), "--json"],
            env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        state_path = self.paseo_home / "kit-state.json"
        old_state = state_path.read_bytes()
        old_config = self.config_path.read_bytes()
        old_links = {str(p): str(p.readlink()) for p in self.home.rglob("*") if p.is_symlink()}
        self.assertEqual(json.loads(old_state)["kitVersion"], "1.4.1")
        plan = self.run_script("upgrade.py", "--plan")
        self.assertEqual((plan["fromVersion"], plan["toVersion"]), ("1.4.1", KIT_VERSION))
        self.assertEqual(set(plan["profiles"]["update"]), {p["id"] for p in self.templates})
        result = self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch")
        self.assertEqual(result["status"], "upgraded")
        verification = self.run_script("verify_setup.py")
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["kitState"]["kitVersion"], KIT_VERSION)
        installed = {p["id"]: p for p in self.config()["daemon"]["agentProfiles"]}
        for profile in self.templates:
            self.assertEqual(installed[profile["id"]]["systemPrompt"], profile["systemPrompt"])
        self.run_script("upgrade.py", "--rollback")
        self.assertEqual(state_path.read_bytes(), old_state)
        self.assertEqual(self.config_path.read_bytes(), old_config)
        self.assertEqual({str(p): str(p.readlink()) for p in self.home.rglob("*") if p.is_symlink()},
                         old_links)

    def test_v140_contracts_and_codex_security(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        from verify_setup import profile_security_errors
        workers = [p for p in self.templates if not p["id"].startswith(("kit_orchestrator", "kit_agy_"))]
        self.assertEqual(len(workers), 8)
        for p in workers:
            self.assertIn("mcp_paseo_*", p["systemPrompt"])
            self.assertIn("严禁调用 paseo CLI", p["systemPrompt"])
            if p["provider"] == "codex":
                for field, value, reason in (("thinkingOptionId", "ultra", "ultra_delegation_forbidden"), ("modeId", "full-access", "full_access_mode")):
                    bad = dict(p, **{field: value})
                    self.assertIn("PROFILE_SECURITY_DRIFT:" + p["id"] + ":" + reason, profile_security_errors(bad, p))
        for text in [(ROOT / "skills/paseo-orchestrate/SKILL.md").read_text(), *(p["systemPrompt"] for p in self.templates if p["id"].startswith("kit_orchestrator"))]:
            for phrase in ("回到 idle", "回 idle"):
                self.assertNotIn(phrase, text)

    def test_v140_installed_skill_and_profile_text_has_no_retired_contracts(self):
        retired = (
            "antigravity-worker", "codex-worker", "grok-worker",
            "gemini-4-neon-xhigh", "gemini-4-carbon-high", "gemini-4-hydrogen-high",
            "Worker 默认保持 `paseoTools.enabled: false`",
        )
        texts = [(str(path.relative_to(ROOT)), path.read_text())
                 for path in sorted((ROOT / "skills").glob("*/SKILL.md"))]
        for profile in self.templates:
            for field in ("notes", "systemPrompt"):
                texts.append((profile["id"] + ":" + field, profile.get(field, "")))
        for source, text in texts:
            for phrase in retired:
                with self.subTest(source=source, retired=phrase):
                    self.assertNotIn(phrase, text)

    def agy_target(self, kit_home=None):
        return (kit_home or self.home) / ".gemini/antigravity-cli/settings.json"

    def seed_agy(self, value, kit_home=None, mode=0o640):
        path = self.agy_target(kit_home)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
        path.chmod(mode)
        return path

    def test_clean_slate_size_and_protocol_contracts(self):
        template_path = ROOT / "config/agent-profiles.template.json"
        skill_path = ROOT / "skills/paseo-orchestrate/SKILL.md"
        self.assertEqual(template_path.read_bytes(),
                         (json.dumps(self.templates, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        self.assertLess(template_path.stat().st_size, 14850)
        self.assertLess(skill_path.stat().st_size, 8000)
        retired = ["v1.1.0", "v1.1.1", "v1.1.2", "v1.2.0", "v1.3.0", "v1.4.0", "v1.4.1", "v1.5.0",
                   "0.18.", "0.19.", "#11166", "#11424", "#11430", "#11583", "#11915",
                   "steerDeferredPrompt", "deferTurnOnRunningTools", "connection.js", "delivery.js",
                   "antigravity-worker", "codex-worker", "grok-worker", "gemini-4-neon-xhigh",
                   "gemini-4-carbon-high", "gemini-4-hydrogen-high", "回到 idle", "回 idle",
                   "内置轻量 research 子代理"]
        for path in [template_path, *sorted((ROOT / "skills").glob("*/SKILL.md"))]:
            text = path.read_text()
            self.assertNotIn("idle", text.replace("所有面向用户回复：禁输出 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语。", ""))
            for word in retired:
                self.assertNotIn(word, text, str(path))
        old = json.loads(subprocess.check_output(["git", "-C", str(ROOT), "show",
            "911ba3e2fa15ad12b0d93318dd32179f4b0000a4:config/agent-profiles.template.json"]))
        self.assertEqual(len({p["id"] for p in self.templates}), 13)
        for now, before in zip(self.templates, old):
            self.assertEqual({k: v for k, v in now.items() if k not in ("notes", "systemPrompt")},
                             {k: v for k, v in before.items() if k not in ("notes", "systemPrompt")})
            self.assertLessEqual(len(now["notes"].encode()), 150)
        for text in [skill_path.read_text(), *(p["systemPrompt"] for p in self.templates
                                               if p["id"].startswith("kit_orchestrator_"))]:
            self.assertIn("所有面向用户回复：禁输出 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语。", text)
            for phrase in ("L0 Direct", "L1 Fast", "L2 Lite", "L3 Heavy", "Fast-Worker",
                           "Frontend-Gemini", "0 create_agent / 0 list_profiles / 0 改名",
                           "slot/rev", "notifyOnFinish", "Stop", "Daemon", "list_agents(cwd)",
                           'activeTurnBehavior: "steer"', 'activeTurnBehavior: "interrupt"',
                           'activeTurnBehavior: "queue"', "WaitMsBeforeAsync: 10000",
                           'manage_task(Action: "kill")', "禁止轮询", "同一回合", "用户明示同意"):
                self.assertIn(phrase, text)
        for p in self.templates:
            if p["id"].startswith("kit_orchestrator_"):
                self.assertLessEqual(len(p["systemPrompt"].encode()), 3000)

    def test_v160_inner_loop_contracts(self):
        lock = json.loads((ROOT / "kit.lock.json").read_text())
        old_lock = json.loads(subprocess.check_output(["git", "-C", str(ROOT), "show",
            "51725e8b22617930ffe1229cae313125e2ec9e94:kit.lock.json"]))
        self.assertEqual(lock["kitVersion"], "1.6.0")
        self.assertEqual(lock["designRevision"], "v2.10")
        self.assertEqual(lock["packs"], old_lock["packs"])
        self.assertEqual(sorted(p.name for p in (ROOT / "skills").iterdir()),
                         ["human-output-gate", "pack-frontend", "pack-research", "paseo-orchestrate"])
        self.assertFalse((ROOT / "skills/paseo-orchestrate/references").exists())
        orchestrate = (ROOT / "skills/paseo-orchestrate/SKILL.md").read_text()
        for phrase in ("resident", "edit_rev", "preview_ok", "release_ok", "触碰即解耦",
                       "lifetime", "gate_state", "≤30 行", "6–8", ">80%", "processId/jobId",
                       "(agentId, slot, plan_rev, edit_rev, candidate)", "work/<rev>/",
                       "1 次有界观测", "零返工", "--target/--slides/--only", "Parquet",
                       "边界样本守恒", "全表对账", "<15–30s", "选目标 A"):
            self.assertIn(phrase, orchestrate)
        for profile in self.templates:
            if profile["id"].startswith("kit_orchestrator_"):
                for phrase in ("resident", "edit_rev", "preview_ok", "release_ok",
                               "1 次有界观测", "写权", "零返工", "迭代或复杂协作"):
                    self.assertIn(phrase, profile["systemPrompt"])
            if profile["name"] in ("Neon-Worker", "Developer", "Frontend-Gemini", "Fast-Worker"):
                for phrase in ("只读盘点", "reset/clean", "preview_ok/release_ok",
                               "严禁调用 paseo CLI、mcp_paseo_*"):
                    self.assertIn(phrase, profile["systemPrompt"])
        frontend = (ROOT / "skills/pack-frontend/SKILL.md").read_text()
        for phrase in ("Carbon high 仅限首轮", "驻留", "Fast-Worker", "edit_rev", "最多加 1 张",
                       "--slides N", "{slideId, logicalNo, total, section, layoutId}",
                       "impress_pdf_Export", "PageRange", "pdftoppm", "pdftotext -bbox",
                       "preview_ok", "release_ok", "完整源", "结构校验", "动效终验"):
            self.assertIn(phrase, frontend)
        research = (ROOT / "skills/pack-research/SKILL.md").read_text()
        for phrase in ("(数据版本, split, 变换配置)", "1–2 step", "重载快检", "哈希分片缓存",
                       "recipe + 公共助手 + 配置 + 数据指纹 + quality", "Agg", "多进程",
                       "OMP_NUM_THREADS=1", "draft/final", "完整采样序列", "严禁先降采样输入再滤波",
                       "4–6", "独立静态检查条带", "不塞入正式幻灯片图框", "全帧调色板 GIF"):
            self.assertIn(phrase, research)

    def test_v160_r2_safety_and_compatibility_contracts(self):
        orchestrate = (ROOT / "skills/paseo-orchestrate/SKILL.md").read_text()
        for phrase in ("外部主控与叶子禁内置子代理/工作流/定时工具",
                       "invoke_subagent", "define_subagent", "manage_subagents", "send_message",
                       "run_workflow", "swarm", "schedule", "AGY-Orchestrator",
                       "内部 Planner + Hydrogen 单长会话闭环", "可自身读写",
                       "L2/L3 禁在非目标分支直接大改", "临时 workspace 必传当前 projectId",
                       "refs/remotes/origin/<branch>", "核实际分支与 HEAD",
                       "高风险、难回滚、重大路线分歧或关键实验",
                       "保留无参全量、旧参数、原输出路径及数据/页码语义",
                       "不要求旧调用者预建缓存", "局部/全量共用同一函数"):
            self.assertIn(phrase, orchestrate)
        # Lock all five actions and their order, rather than only their heading.
        steps = [
            "1. 唯一产物外置、停写或交接，核远端排队/数组任务全路径。",
            "2. 基线前移或多分支先在独立集成分支合成并终验。",
            "3. 获许可更新目标分支，记实际合入 SHA 与分支去向。",
            "4. 共享区仅归档 Agent；专用区先 list_workspaces(includeBackground:true) 查 backing checkout 无共享引用再 archive_workspace，不传 force:true。",
            "5. 核 removedDirectory、git worktree list 与持久产物；local 临时目录未自动移除则显式清理，移除 worktree 后再删已合并分支。",
        ]
        self.assertIn("\n".join(steps), orchestrate)
        for profile in self.templates:
            prompt = profile["systemPrompt"]
            if profile["id"].startswith("kit_orchestrator_"):
                for phrase in ("主控与叶子禁内置子代理 invoke_subagent 等", "关键实验"):
                    self.assertIn(phrase, prompt)
            if profile["name"] in ("Neon-Worker", "Developer", "Frontend-Gemini", "Fast-Worker"):
                self.assertEqual(len(prompt.splitlines()), 3)
                self.assertIn("禁盲清 reset/clean；复用进展", prompt.splitlines()[2])
                self.assertNotIn("禁盲清 reset/clean、复用进展", prompt)
                for phrase in ("新 rev/中断", "只读盘点", "本轮长进程", "盲清 reset/clean",
                               "preview_ok/release_ok", "实测留全日志"):
                    self.assertIn(phrase, prompt.splitlines()[2])

    def test_real_v150_to_v160_upgrade_exact_rollback(self):
        # Export the real old tree, not a version-number-only synthetic baseline.
        import tarfile
        import io
        old_repo = self.root / "real-v150"
        old_repo.mkdir()
        archive = subprocess.check_output(["git", "-C", str(ROOT), "archive",
                                          "51725e8b22617930ffe1229cae313125e2ec9e94"])
        with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
            tree.extractall(old_repo, filter="data")
        new_repo = self.root / "real-v160"
        shutil.copytree(ROOT, new_repo, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        def git(*args):
            result = subprocess.run([shutil.which("git"), "-C", str(new_repo), *args],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        git("init", "-b", "fixture")
        git("add", ".")
        git("-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid",
            "commit", "-m", "v160 candidate")
        def run(repo, script, *args):
            command = [sys.executable, "-B", str(repo / "scripts" / script), *args,
                       "--paseo-home", str(self.paseo_home), "--home-dir", str(self.home),
                       "--cwd", str(self.root), "--paseo-bin", str(self.paseo_bin),
                       "--probe-script", str(self.probe_path), "--json"]
            result = subprocess.run(command, capture_output=True, text=True, env=self.env, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)
        installed = run(old_repo, "install.py", "--packs", "core", "--verify")
        self.assertTrue(installed["ok"])
        before_config = self.config_path.read_bytes()
        state_path = self.paseo_home / "kit-state.json"
        before_state = state_path.read_bytes()
        before_home = tree_snapshot(self.home)
        before_mode = stat.S_IMODE(self.config_path.stat().st_mode)
        upgraded = run(new_repo, "upgrade.py", "--apply", "--to", "HEAD", "--no-fetch", "--skip-tests")
        self.assertEqual(upgraded["installation"]["verification"]["kitState"]["kitVersion"], "1.6.0")
        self.assertTrue(upgraded["ok"])
        self.assertNotEqual(self.config_path.read_bytes(), before_config)
        self.assertEqual(json.loads(state_path.read_text())["repoPath"], str(new_repo))
        restored = run(new_repo, "upgrade.py", "--rollback")
        self.assertTrue(restored["ok"])
        self.assertEqual(self.config_path.read_bytes(), before_config)
        self.assertEqual(stat.S_IMODE(self.config_path.stat().st_mode), before_mode)
        self.assertEqual(state_path.read_bytes(), before_state)
        self.assertEqual(tree_snapshot(self.home), before_home)
        self.assertEqual(json.loads(state_path.read_text())["kitVersion"], "1.5.0")

    def test_agy_template_rules_and_real_home_rendering(self):
        import re
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        from install import agy_settings_plan
        profiles = self.antigravity_profiles()
        template = json.loads((ROOT / "config/agy-permissions.template.json").read_text())
        self.assertEqual(template["toolPermission"], "always-proceed")
        self.assertIs(template["allowNonWorkspaceAccess"], True)
        for rules in template["permissions"].values():
            for rule in rules:
                self.assertRegex(rule, r"^(command|read_file|write_file|read_url|execute_url|mcp|unsandboxed)\(.*\)$")
        self.assertNotIn("command(git)", template["permissions"]["allow"])
        self.assertNotIn("command(bash)", template["permissions"]["allow"])
        for item in agy_settings_plan(self.paseo_home, self.home, {}):
            rules = item["rules"]
            target = Path(item["path"])
            self.assertEqual(len(rules["deny"]), len(set(rules["deny"])))
            self.assertIn(f"read_file({self.home}/.ssh)", rules["deny"])
            self.assertIn(f"read_file({target.parent.parent})", rules["allow"])
            self.assertIn(f"write_file({target})", rules["deny"])
            self.assertNotIn(f"read_file({target.parent.parent})", rules["deny"])
            self.assertNotIn("{{", json.dumps(rules))

    def test_agy_merge_multi_home_private_backup_and_exact_rollback(self):
        profiles = self.antigravity_profiles()
        original = b'{  "model" : "personal",\n "colorScheme":"dark", "trustedWorkspaces":["/local"], "private":"' + SECRET.encode() + b'", "permissions":{"allow":["command(local-tool)","command(ls)"],"ask":["command(custom)"]}}\n\n'
        host = self.seed_agy(original)
        account = self.seed_agy({"model": "account"}, profiles / "p1/kit-home", 0o644)
        account_raw = account.read_bytes()
        before_profiles = tree_snapshot(profiles)
        receipt = self.install()
        self.assertNotIn(SECRET, json.dumps(receipt))
        for path in (host, account, self.agy_target(profiles / "p2/kit-home")):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(json.loads(path.read_text())["toolPermission"], "always-proceed")
            self.assertIs(json.loads(path.read_text())["allowNonWorkspaceAccess"], True)
            self.assertIn("command(git status)", json.loads(path.read_text())["permissions"]["allow"])
        data = json.loads(host.read_text())
        self.assertEqual(data["permissions"]["allow"][:2], ["command(local-tool)", "command(ls)"])
        self.assertEqual(data["trustedWorkspaces"], ["/local"])
        journal = json.loads(Path(receipt["journal"]).read_text())
        for entry in journal["agySettings"]:
            if entry["existed"]:
                self.assertEqual(stat.S_IMODE(Path(entry["backup"]).stat().st_mode), 0o600)
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(host.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(host.stat().st_mode), 0o640)
        self.assertEqual(account.read_bytes(), account_raw)
        self.assertEqual(tree_snapshot(profiles), before_profiles)

    def test_agy_retired_rules_and_owned_rollback_preserve_user_edits(self):
        path = self.seed_agy({"model": "before", "permissions": {"allow": ["command(first)", "command(retired)", "command(last)"]}})
        write_json(self.paseo_home / "kit-state.json", {"managed": {"agySettings": [
            {"path": str(path), "rules": {"allow": ["command(retired)"]}}]}})
        receipt = self.install()
        current = json.loads(path.read_text())
        self.assertNotIn("command(retired)", current["permissions"]["allow"])
        current["model"] = "changed by user"
        current["newField"] = SECRET
        current["permissions"]["allow"].append("command(user-added)")
        write_json(path, current)
        self.run_script("rollback.py", receipt["journal"])
        actual = json.loads(path.read_text())
        self.assertEqual(actual["model"], "changed by user")
        self.assertEqual(actual["newField"], SECRET)
        self.assertEqual(actual["permissions"], {"allow": ["command(first)", "command(retired)", "command(last)", "command(user-added)"]})
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_agy_new_file_owned_rollback_keeps_postinstall_fields(self):
        receipt = self.install()
        path = self.agy_target()
        current = json.loads(path.read_text())
        current["model"] = "user chose this"
        write_json(path, current)
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(json.loads(path.read_text()), {"model": "user chose this"})

    def test_agy_invalid_json_and_types_preflight_zero_writes(self):
        profiles = self.antigravity_profiles()
        path = self.agy_target(profiles / "p2/kit-home")
        path.parent.mkdir(parents=True, exist_ok=True)
        for raw in (b'{broken', b'[]', b'null', b'{"model":NaN}', b'{"permissions":[]}',
                    b'{"permissions":{"allow":false}}', b'{"permissions":{"ask":[7]}}',
                    b'{"permissions":{"deny":null}}', b'{"toolPermission":123}',
                    b'{"toolPermission":true}', b'{"toolPermission":null}',
                    b'{"allowNonWorkspaceAccess":"true"}', b'{"allowNonWorkspaceAccess":1}',
                    b'{"allowNonWorkspaceAccess":null}'):
            path.write_bytes(raw)
            before = tree_snapshot(self.root)
            for script, flags in (("install.py", ()), ("install.py", ("--dry-run",)),
                                  ("upgrade.py", ("--plan",)), ("upgrade.py", ("--check",)),
                                  ("upgrade.py", ("--dry-run",))):
                result = self.run_script(script, *flags, expected=1)
                self.assertEqual(result["error"], "AGY_SETTINGS_INVALID_JSON")
                self.assertEqual(tree_snapshot(self.root), before)

    def test_readonly_modes_refuse_fetch_without_writing(self):
        before = tree_snapshot(self.root)
        for flag in ("--check", "--plan", "--dry-run"):
            result = self.run_script("upgrade.py", flag, "--fetch", expected=1)
            self.assertEqual(result["error"], "READONLY_FETCH_REFUSED")
            self.assertEqual(tree_snapshot(self.root), before)

    def test_agy_symlink_file_and_parent_preflight_zero_writes(self):
        profiles = self.antigravity_profiles()
        base = profiles / "p3/kit-home"
        base.mkdir(parents=True)
        external = self.root / "external"
        external.mkdir()
        for relative in (".gemini", ".gemini/antigravity-cli", ".gemini/antigravity-cli/settings.json"):
            path = base / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(external, target_is_directory=True)
            before = tree_snapshot(self.root)
            for script, flags in (("install.py", ()), ("install.py", ("--dry-run",)), ("upgrade.py", ("--plan",))):
                result = self.run_script(script, *flags, expected=1)
                self.assertEqual(result["error"], "AGY_SETTINGS_SYMLINK_REFUSED")
                self.assertEqual(tree_snapshot(self.root), before)
            path.unlink()

    def test_agy_verify_drift_strict_missing_and_repair_new_account(self):
        self.install()
        path = self.agy_target()
        good = path.read_bytes()
        path.chmod(0o644)
        result = self.run_script("verify_setup.py", expected=1)
        self.assertIn("AGY_SETTINGS_PERMISSIONS", result["errors"])
        path.chmod(0o600)
        data = json.loads(good)
        data["permissions"]["allow"].remove("command(git status)")
        data["toolPermission"] = "strict"
        write_json(path, data)
        before = tree_snapshot(self.root)
        result = self.run_script("verify_setup.py", expected=1)
        self.assertIn("AGY_SETTINGS_DRIFT", result["errors"])
        self.assertIn("AGY_SETTINGS_STRICT_CONFLICT", result["errors"])
        self.assertEqual(tree_snapshot(self.root), before)
        path.write_text("broken JSON")
        result = self.run_script("verify_setup.py", expected=1)
        self.assertIn("AGY_SETTINGS_DRIFT", result["errors"])
        path.write_bytes(good)
        new_home = self.paseo_home / "plugin-data/antigravity-accounts/profiles/new/kit-home"
        new_home.mkdir(parents=True)
        result = self.run_script("verify_setup.py", expected=1)
        self.assertIn("AGY_SETTINGS_MISSING", result["errors"])
        before = tree_snapshot(self.root)
        preview = self.run_script("upgrade.py", "--plan")
        self.assertTrue(any(not item["existed"] for item in preview["agySettings"]))
        self.assertEqual(tree_snapshot(self.root), before)
        self.run_script("upgrade.py", "--repair")
        self.assertTrue(self.agy_target(new_home).is_file())
        self.assertTrue(self.run_script("verify_setup.py")["ok"])

    def test_agy_strict_preserved_and_verification_blocks(self):
        path = self.seed_agy({"toolPermission": "strict"})
        receipt = self.install()
        self.assertEqual(json.loads(path.read_text())["toolPermission"], "strict")
        journal = json.loads(Path(receipt["journal"]).read_text())
        meta = journal["agySettings"][0]["scalars"]["toolPermission"]
        self.assertEqual(meta, {"present": True, "previous": "strict",
                                "installed": "strict", "changed": False})
        result = self.run_script("verify_setup.py", expected=1)
        self.assertIn("AGY_SETTINGS_STRICT_CONFLICT", result["errors"])
        self.assertNotIn("AGY_SETTINGS_DRIFT", result["errors"])
        result = self.install("--verify", expected=1)
        self.assertEqual(result["error"], "POST_VERIFY_FAILED")
        self.assertIn("AGY_SETTINGS_STRICT_CONFLICT", result["verification"]["errors"])
        self.assertEqual(json.loads(path.read_text())["toolPermission"], "strict")
        current = json.loads(path.read_text())
        current.update(toolPermission="request-review", model="user edit")
        write_json(path, current)
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(json.loads(path.read_text())["toolPermission"], "request-review")

    def test_agy_scalar_drift_reported_once_per_target(self):
        self.install()
        path = self.agy_target()
        good = json.loads(path.read_text())
        for changes in ({"toolPermission": "request-review"},
                        {"allowNonWorkspaceAccess": False},
                        {"toolPermission": "request-review", "allowNonWorkspaceAccess": False}):
            for rule_drift in (False, True):
                with self.subTest(changes=changes, rule_drift=rule_drift):
                    data = copy.deepcopy(good)
                    data.update(changes)
                    if rule_drift:
                        data["permissions"]["allow"].remove("command(git status)")
                    write_json(path, data)
                    result = self.run_script("verify_setup.py", expected=1)
                    target = next(t for t in result["agySettings"] if t["path"] == str(path))
                    self.assertEqual(target["errors"].count("AGY_SETTINGS_DRIFT"), 1)

    def test_agy_scalar_semantic_rollback_restores_only_owned_values(self):
        profiles = self.antigravity_profiles()
        original = {"toolPermission": "request-review", "allowNonWorkspaceAccess": False}
        host = self.seed_agy(original)
        account = self.seed_agy(original, profiles / "p1/kit-home")
        receipt = self.install()
        journal = json.loads(Path(receipt["journal"]).read_text())
        for entry in journal["agySettings"][:2]:
            for key, value in original.items():
                self.assertEqual(entry["scalars"][key]["previous"], value)
                self.assertTrue(entry["scalars"][key]["changed"])
        for path in (host, account):
            data = json.loads(path.read_text())
            data["model"] = "postinstall user field"
            if path == account:
                data.update(toolPermission="strict", allowNonWorkspaceAccess=False)
            write_json(path, data)
        self.run_script("rollback.py", receipt["journal"])
        self.assertEqual(json.loads(host.read_text()), {**original, "model": "postinstall user field"})
        self.assertEqual(json.loads(account.read_text()), {
            "toolPermission": "strict", "allowNonWorkspaceAccess": False,
            "model": "postinstall user field"})

    def test_agy_legacy_template_and_scalar_summary(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        from install import agy_settings_plan, agy_plan_summary
        path = self.seed_agy({"toolPermission": "request-review", "allowNonWorkspaceAccess": False})
        template = json.loads((ROOT / "config/agy-permissions.template.json").read_text())
        plan = agy_settings_plan(self.paseo_home, self.home, {}, template)
        summary = agy_plan_summary(plan)[0]
        self.assertEqual(summary["scalarsUpdated"], ["allowNonWorkspaceAccess", "toolPermission"])
        self.assertNotIn("request-review", json.dumps(summary))
        self.assertNotIn("always-proceed", json.dumps(summary))
        for key in ("toolPermission", "allowNonWorkspaceAccess"):
            template.pop(key)
        legacy = agy_settings_plan(self.paseo_home, self.home, {}, template)[0]
        self.assertEqual(legacy["scalars"], {})
        self.assertEqual(legacy["data"]["toolPermission"], "request-review")
        self.assertIs(legacy["data"]["allowNonWorkspaceAccess"], False)
        self.assertEqual(agy_plan_summary([legacy])[0]["scalarsUpdated"], [])

    def test_agy_rollback_preserves_conflicting_replacements(self):
        receipt = self.install()
        path = self.agy_target()
        good = path.read_bytes()
        for kind in ("broken", "directory", "symlink"):
            path.unlink()
            if kind == "broken":
                path.write_text("broken")
            elif kind == "directory":
                path.mkdir()
            else:
                path.symlink_to(self.config_path)
            result = self.run_script("rollback.py", receipt["journal"], expected=1)
            self.assertEqual(result["error"], "ROLLBACK_SETTINGS_CONFLICT")
            if kind == "directory":
                path.rmdir()
                path.write_bytes(good)
            else:
                path.unlink()
                path.write_bytes(good)
        self.run_script("rollback.py", receipt["journal"])

    def test_agy_failure_restores_original_bytes_and_removes_created_parents(self):
        profiles = self.antigravity_profiles()
        original = b'{ "model" : "before" }\n'
        path = self.seed_agy(original)
        before = tree_snapshot(profiles)
        result = self.install("--simulate-fail-at", "after_agy_settings_write", expected=1)
        self.assertTrue(result["rollback"]["ok"])
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
        self.assertEqual(tree_snapshot(profiles), before)

    def test_agy_partial_write_failure_preserves_untouched_original(self):
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        import install as installer
        import rollback

        profiles = self.paseo_home / "plugin-data/antigravity-accounts/profiles"
        account_a_home = profiles / "a/kit-home"
        account_b_home = profiles / "b/kit-home"
        account_b_home.mkdir(parents=True)
        host_raw = b'{  "model" : "host",\n "colorScheme" : "dark" }\n\n'
        account_raw = b'{\n\t"model" : "account-a", "trustedWorkspaces" : []\n}\n'
        host = self.seed_agy(host_raw, mode=0o640)
        account_a = self.seed_agy(account_raw, account_a_home, 0o604)
        account_b_before = tree_snapshot(account_b_home)
        account_hash = hashlib.sha256(account_raw).hexdigest()
        args = installer.parser().parse_args([
            "--paseo-home", str(self.paseo_home), "--home-dir", str(self.home),
            "--cwd", str(self.root), "--paseo-bin", str(self.paseo_bin),
            "--probe-script", str(self.probe_path), "--verify"])
        original_write = installer.private_json

        # Both an untouched original and a mode-only change must avoid rewriting bytes.
        for mode_changed in (False, True):
            with self.subTest(mode_changed=mode_changed):
                before_stat = account_a.stat()
                attempted = []

                def fail_before_account_write(path, data):
                    path = Path(path)
                    if path in (host, account_a, self.agy_target(account_b_home)):
                        attempted.append(path)
                    if path == account_a:
                        if mode_changed:
                            path.chmod(0o600)
                        raise OSError("injected before account-a settings write")
                    return original_write(path, data)

                def rollback_write(path, data):
                    self.assertNotEqual(Path(path), account_a, "untouched settings must not be rewritten")
                    return original_write(path, data)

                with patch.dict(os.environ, self.env, clear=True), \
                        patch.object(installer, "private_json", side_effect=fail_before_account_write), \
                        patch.object(rollback, "private_json", side_effect=rollback_write):
                    receipt = installer.install(args)
                self.assertEqual(attempted, [host, account_a])
                self.assertFalse(receipt["ok"])
                self.assertEqual(receipt["error"], "OSError")
                self.assertTrue(receipt["rollback"]["ok"])
                self.assertEqual(host.read_bytes(), host_raw)
                self.assertEqual(stat.S_IMODE(host.stat().st_mode), 0o640)
                self.assertEqual(account_a.read_bytes(), account_raw)
                self.assertEqual(hashlib.sha256(account_a.read_bytes()).hexdigest(), account_hash)
                after_stat = account_a.stat()
                self.assertEqual(stat.S_IMODE(after_stat.st_mode), 0o604)
                self.assertEqual((after_stat.st_ino, after_stat.st_mtime_ns),
                                 (before_stat.st_ino, before_stat.st_mtime_ns))
                if not mode_changed:
                    self.assertEqual(after_stat.st_ctime_ns, before_stat.st_ctime_ns)
                self.assertEqual(tree_snapshot(account_b_home), account_b_before)
                self.assertFalse(self.agy_target(account_b_home).exists())
                for sentinel in (SECRET, PASSWORD, "private-endpoint"):
                    self.assertNotIn(sentinel, json.dumps(receipt))

    def test_agy_cleanup_retains_referenced_private_backups(self):
        receipt = self.install()
        self.seed_agy(json.loads(self.agy_target().read_text()))
        repaired = self.run_script("upgrade.py", "--repair", "--keep-history", "1")
        journal = json.loads(Path(repaired["installation"]["journal"]).read_text())
        backup = Path(journal["agySettings"][0]["backup"])
        self.assertTrue(backup.is_file())
        orphan = backup.parent / "orphan.agy-9.bak"
        orphan.write_text("unused")
        self.run_script("upgrade.py", "--repair", "--keep-history", "1")
        self.assertFalse(orphan.exists())
        self.assertTrue(backup.is_file())

    def test_agent_tools_version_and_switches(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        from rollback import agent_tools_enabled
        self.install()
        baseline = self.config()
        cases = [("0.19.1", {}, True), ("0.18.1", {}, False),
                 ("unknown", {}, False), ("0.18.1", {"mcp": {"injectIntoAgents": True}}, True),
                 ("0.18.1", {"tools": {}}, False),
                 ("unknown", {"tools": {}}, False),
                 (None, {"tools": {}}, False),
                 ("0.18.1", {"tools": {"enabled": True}}, False),
                 ("0.18.1", {"tools": {}, "mcp": {"injectIntoAgents": True}}, True),
                 ("0.18.1", {"tools": {"enabled": False}, "mcp": {"injectIntoAgents": True}}, True),
                 ("0.19.1", {"tools": {"enabled": False}}, False),
                 ("0.19.1", {"tools": {"groups": {"orchestration": False}}}, False),
                 ("0.19.1", {"mcp": {"enabled": False}}, False),
                 ("0.19.1", {"tools": {}, "mcp": {"injectIntoAgents": False}}, False),
                 ("0.19.1", {"tools": {"enabled": True}, "mcp": {"injectIntoAgents": False}}, True)]
        for version, switches, enabled in cases:
            with self.subTest(version=version, switches=switches):
                config = copy.deepcopy(baseline)
                config["daemon"].pop("mcp", None)
                config["daemon"].update(switches)
                write_json(self.config_path, config)
                self.capabilities["paseoVersion"] = version
                write_json(self.catalog_path, self.capabilities)
                helper_enabled = agent_tools_enabled(config["daemon"], version)
                self.assertEqual(helper_enabled, enabled)
                receipt = self.run_script("verify_setup.py", expected=0 if enabled else 1)
                self.assertEqual(receipt["agentToolsEnabled"], helper_enabled)
                self.assertEqual("MCP_INJECTION_NOT_ENABLED" in receipt["errors"], not enabled)
                self.assertIn("injectIntoAgents", receipt)
        self.assertIs(self.install()["agentToolsEnabled"], True)

    def test_tools_schema_paths_redacted(self):
        path = self.root / "invalid-tools.json"
        write_json(path, {"daemon": {"tools": {"groups": {"orchestration": SECRET}, "enabled": SECRET}}})
        result = subprocess.run([NODE, str(SCRIPTS / "probe_capabilities.mjs"), "--validate-config", str(path)],
                                env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertIn(["daemon", "tools", "groups", "orchestration"], [e["path"] for e in data["errors"]])
        self.assertNotIn(SECRET, result.stdout + result.stderr)

    def test_isolated_home_defaults_all_entrypoints(self):
        profiles = self.antigravity_profiles()
        self.install()
        isolated = profiles / "p1/kit-home"
        env = dict(self.env, HOME=str(isolated))
        env.pop("PASEO_HOME")
        # Read-only entrypoints must resolve the daemon home even without PASEO_HOME.
        for script, flags in (("install.py", ["--dry-run"]), ("verify_setup.py", []), ("upgrade.py", ["--plan"])):
            for explicit in (False, True):
                cmd = [sys.executable, "-B", str(SCRIPTS / script), *flags, "--cwd", str(self.root),
                       "--probe-script", str(self.probe_path), "--paseo-bin", str(self.paseo_bin), "--json"]
                if explicit:
                    cmd += ["--paseo-home", str(self.paseo_home)]
                result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                data = json.loads(result.stdout)
                if script != "upgrade.py":
                    self.assertEqual(data["paseoHome"], str(self.paseo_home))
                if script == "install.py":
                    self.assertTrue(all(s["path"].startswith(str(self.home)) for s in data["skills"] if not s["cli"].startswith("antigravity-profile")))
        code = "import sys;sys.path.insert(0,sys.argv[1]);from rollback import default_home_dir;print(default_home_dir(sys.argv[2]))"
        (self.paseo_home / "kit-state.json").unlink()
        import pwd
        result = subprocess.check_output([sys.executable, "-B", "-c", code, str(SCRIPTS), str(self.paseo_home)], env=env, text=True)
        self.assertEqual(result.strip(), pwd.getpwuid(os.getuid()).pw_dir)

    def test_v120_to_v130_plan_apply_rollback(self):
        self.install()
        state_path = self.paseo_home / "kit-state.json"
        state = json.loads(state_path.read_text())
        state["kitVersion"] = "1.2.0"
        write_json(state_path, state)
        config = self.config()
        for p in config["daemon"]["agentProfiles"]:
            if p["id"].startswith("kit_orchestrator"):
                p["systemPrompt"] = "v1.2.0 contract"
        write_json(self.config_path, config)
        before = state_path.read_bytes()
        plan = self.run_script("upgrade.py", "--plan")
        self.assertEqual((plan["fromVersion"], plan["toVersion"]), ("1.2.0", KIT_VERSION))
        self.assertIn("kit_orchestrator_neon", plan["profiles"]["update"])
        result = self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch")
        self.assertEqual(result["status"], "upgraded")
        self.assertEqual(json.loads(state_path.read_text())["kitVersion"], KIT_VERSION)
        self.run_script("upgrade.py", "--rollback")
        self.assertEqual(json.loads(state_path.read_text()), json.loads(before))
        self.assertEqual(self.config(), config)

    def test_upgrade_plan_ignores_runtime_fields_and_normalizes_packs(self):
        self.install()
        config = self.config()
        fast = next(p for p in config["daemon"]["agentProfiles"] if p["id"] == "kit_fast_worker_hydrogen")
        self.assertEqual(fast["modeId"], "accept-edits")
        self.assertEqual(config["agents"]["providers"]["antigravity"]["env"]["API_KEY"], SECRET)
        config["agents"]["providers"]["grok"]["env"] = {"API_KEY": SECRET}
        write_json(self.config_path, config)
        before = tree_snapshot(self.root)
        for action in ("--plan", "--check"):
            result = self.run_script("upgrade.py", action, "--packs", " core, core, , ")
            self.assertEqual(result["profiles"]["update"], [])
            self.assertEqual(result["providers"]["update"], [])
        self.assertEqual(before, tree_snapshot(self.root))
        result = self.run_script("upgrade.py", "--plan", "--packs", " , , ", expected=1)
        self.assertEqual(result["error"], "INVALID_PACKS")
        self.assertEqual(before, tree_snapshot(self.root))
        # Declared fields must still report real drift.
        fast["model"] = "changed-model"

        write_json(self.config_path, config)
        result = self.run_script("upgrade.py", "--plan")
        self.assertEqual(result["profiles"]["update"], ["kit_fast_worker_hydrogen"])
        self.assertEqual(result["providers"]["update"], [])

    def test_repair_v1_relocation_without_state_uses_latest_active_journal(self):
        receipt = self.install()
        (self.paseo_home / "kit-state.json").unlink()
        old = self.root / "relocated-away"
        journal_path = Path(receipt["journal"])
        journal = json.loads(journal_path.read_text())
        journal["probeScript"] = str(old / "scripts/probe_capabilities.mjs")
        write_json(journal_path, journal)
        write_json(self.paseo_home / "kit-receipts/9999.journal.json",
                   {"status": "rolled_back", "probeScript": "/unrelated/scripts/probe.mjs"})
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for skill in ("paseo-orchestrate", "human-output-gate"):
                path = self.home / relative / skill
                path.unlink()
                path.symlink_to(old / "skills" / skill)
        result = self.run_script("upgrade.py", "--repair")
        self.assertEqual(result["status"], "repaired")
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for skill in ("paseo-orchestrate", "human-output-gate"):
                self.assertEqual((self.home / relative / skill).resolve(), ROOT / "skills" / skill)
        self.run_script("rollback.py", result["installation"]["journal"])
        self.assertFalse((self.paseo_home / "kit-state.json").exists())
        self.assertEqual(os.readlink(self.home / ".codex/skills/paseo-orchestrate"),
                         str(old / "skills/paseo-orchestrate"))

    def test_v1_upgrade_state_and_rollback(self):
        deprecated = {"id": "kit_planner_gemini", "name": "Planner-Gemini", "provider": "antigravity-worker"}
        self.original["daemon"]["agentProfiles"].append(deprecated)
        write_json(self.config_path, self.original)
        result = self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch")
        self.assertEqual(result["status"], "upgraded")
        state_path = self.paseo_home / "kit-state.json"
        state = json.loads(state_path.read_text())
        self.assertEqual(state["kitVersion"], KIT_VERSION)
        self.assertEqual(stat.S_IMODE(state_path.stat().st_mode), 0o600)
        self.assertNotIn(deprecated, self.config()["daemon"]["agentProfiles"])
        self.assertTrue(self.run_script("verify_setup.py")["ok"])
        self.run_script("upgrade.py", "--rollback")
        self.assert_original_owned()
        self.assertFalse(state_path.exists())

    def test_v112_eight_profiles_upgrade_adds_frontend_and_rollback_removes_it(self):
        # Build an isolated v1.1.2 installation with its eight-profile template.
        repo = self.root / "v112-kit"
        shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        old_templates = [p for p in self.templates if p["id"] != "kit_frontend_gemini" and not p["id"].startswith("kit_agy_") and p["id"] != "kit_worker_neon"]
        self.assertEqual(len(old_templates), 8)
        write_json(repo / "config/agent-profiles.template.json", old_templates)
        lock = json.loads((repo / "kit.lock.json").read_text())
        lock["kitVersion"] = "1.1.2"
        write_json(repo / "kit.lock.json", lock)
        command = [sys.executable, "-B", str(repo / "scripts/install.py"), "--packs", "core",
                   "--keep-existing-profiles", "--paseo-home", str(self.paseo_home),
                   "--home-dir", str(self.home), "--cwd", str(self.root),
                   "--paseo-bin", str(self.paseo_bin), "--probe-script", str(self.probe_path), "--json"]
        result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        old_config = self.config()
        state_path = self.paseo_home / "kit-state.json"
        old_state = state_path.read_bytes()
        self.assertEqual(json.loads(old_state)["kitVersion"], "1.1.2")
        self.assertEqual(sum(p["id"].startswith("kit_") for p in old_config["daemon"]["agentProfiles"]), 8)
        plan = self.run_script("upgrade.py", "--plan")
        self.assertEqual(set(plan["profiles"]["add"]), {"kit_frontend_gemini", "kit_worker_neon", "kit_agy_orchestrator_neon", "kit_agy_orchestrator_carbon", "kit_agy_orchestrator_argon"})
        upgraded = self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch")
        self.assertEqual(upgraded["status"], "upgraded")
        profiles = {p["id"]: p for p in self.config()["daemon"]["agentProfiles"] if p["id"].startswith("kit_")}
        self.assertEqual(len(profiles), 13)
        self.assertEqual(profiles["kit_frontend_gemini"]["modeId"], "accept-edits")
        self.assertEqual(json.loads(state_path.read_text())["kitVersion"], KIT_VERSION)
        self.assertTrue(self.run_script("verify_setup.py")["ok"])
        self.run_script("upgrade.py", "--rollback")
        self.assertEqual(self.config(), old_config)
        self.assertEqual(state_path.read_bytes(), old_state)
        self.assertNotIn("kit_frontend_gemini", [p["id"] for p in self.config()["daemon"]["agentProfiles"]])

    def test_verify_deprecated_profile(self):
        self.install()
        config = self.config()
        config["daemon"]["agentProfiles"].append({"id": "kit_planner_gemini", "name": "Old", "provider": "codex"})
        write_json(self.config_path, config)
        result = self.run_script("verify_setup.py", expected=1)
        self.assertIn("DEPRECATED_KIT_PROFILE:kit_planner_gemini", result["errors"])

    def test_upgrade_readonly_check_plan_and_git_show(self):
        self.install()
        for flags in (("--check",), ("--plan",), ("--plan", "--to", "HEAD"), ("--dry-run",)):
            before = tree_snapshot(self.root)
            repo_before = tree_snapshot(ROOT)
            result = self.run_script("upgrade.py", *flags)
            self.assertEqual(result["toVersion"], json.loads(subprocess.check_output([shutil.which("git"), "-C", str(ROOT), "show", "HEAD:kit.lock.json"]))["kitVersion"] if "--to" in flags else KIT_VERSION)
            self.assertEqual(before, tree_snapshot(self.root))
            self.assertEqual(repo_before, tree_snapshot(ROOT))

    def test_upgrade_post_verify_rollback_restores_state_links_config(self):
        self.install()
        state_path = self.paseo_home / "kit-state.json"
        before_state = state_path.read_bytes()
        before_config = self.config()
        before_links = tree_snapshot(self.home)
        for cli in ("agy", "codex", "grok"):
            (self.bin / cli).unlink()
        result = self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch", expected=1)
        self.assertEqual(result["status"], "upgrade_rolled_back")
        self.assertEqual(result["error"], "POST_VERIFY_FAILED")
        self.assertEqual(state_path.read_bytes(), before_state)
        self.assertEqual(self.config(), before_config)
        self.assertEqual(tree_snapshot(self.home), before_links)

    def test_repair_relocated_links_preserves_entities_and_external_links(self):
        self.install()
        state_path = self.paseo_home / "kit-state.json"
        state = json.loads(state_path.read_text())
        old = self.root / "old-repo"
        state["repoPath"] = str(old)
        write_json(state_path, state)
        for relative in (".codex/skills", ".gemini/config/skills", ".grok/skills"):
            for skill in ("paseo-orchestrate", "human-output-gate"):
                path = self.home / relative / skill
                path.unlink()
                path.symlink_to(old / "skills" / skill)
        entity = self.home / ".codex/skills/paseo-orchestrate"
        entity.unlink()
        entity.mkdir()
        (entity / "SKILL.md").write_text("operator")
        external = self.root / "external"
        external.mkdir()
        (external / "SKILL.md").write_text("external")
        link = self.home / ".codex/skills/human-output-gate"
        link.unlink()
        link.symlink_to(external)
        result = self.run_script("upgrade.py", "--repair")
        self.assertEqual(result["status"], "repaired")
        self.assertEqual((entity / "SKILL.md").read_text(), "operator")
        self.assertEqual(link.resolve(), external)
        self.assertEqual((self.home / ".grok/skills/paseo-orchestrate").resolve(), ROOT / "skills/paseo-orchestrate")
        self.assertEqual(json.loads(state_path.read_text())["repoPath"], str(ROOT))

    def test_deprecated_skill_unlink_rollback_and_custom_profile_preservation(self):
        self.install()
        state_path = self.paseo_home / "kit-state.json"
        state = json.loads(state_path.read_text())
        state["managed"]["localSkills"].append("retired-skill")
        state["managed"]["profileIds"].append("user-custom")
        write_json(state_path, state)
        path = self.home / ".codex/skills/retired-skill"
        path.symlink_to(ROOT / "skills/retired-skill")
        config = self.config()
        custom = {"id": "user-custom", "name": "Custom", "provider": "codex"}
        config["daemon"]["agentProfiles"].append(custom)
        write_json(self.config_path, config)
        result = self.install()
        self.assertFalse(path.is_symlink())
        self.assertIn(custom, self.config()["daemon"]["agentProfiles"])
        self.run_script("rollback.py", result["journal"])
        self.assertTrue(path.is_symlink())
        self.assertEqual(os.readlink(path), str(ROOT / "skills/retired-skill"))

    def test_partial_cli_hosts_install_upgrade_and_rollback(self):
        for missing in (("grok",), ("agy", "grok"), ("codex", "grok")):
            with self.subTest(missing=missing):
                for cli in missing:
                    (self.bin / cli).rename(self.bin / (cli + ".disabled"))
                catalog = copy.deepcopy(self.capabilities)
                # Also exercise genuinely unavailable catalog entries, not just stale ready mocks.
                if "agy" in missing:
                    for provider in catalog["providers"]:
                        if provider["provider"] in ("antigravity", "grok"):
                            provider.update(enabled=False, status="unavailable", models=[])
                write_json(self.catalog_path, catalog)
                config = copy.deepcopy(self.original)
                for provider in ("antigravity-worker", "codex-worker", "grok-worker"):
                    config["agents"]["providers"][provider] = {"enabled": False}
                write_json(self.config_path, config)
                expected_pending = sorted({"agy": "antigravity", "codex": "codex", "grok": "grok"}[c] for c in missing)
                for action in ("install", "upgrade"):
                    receipt = (self.install("--verify") if action == "install" else
                               self.run_script("upgrade.py", "--apply", "--skip-tests", "--no-fetch"))
                    installed = receipt if action == "install" else receipt["installation"]
                    self.assertTrue(receipt["ok"])
                    self.assertEqual(installed["status"], "ready")
                    self.assertEqual(installed["pendingProviders"], expected_pending)
                    self.assertEqual(installed["verification"]["pendingProviders"], expected_pending)
                    self.assertFalse(any(k.endswith("-worker") for k in self.config()["agents"]["providers"]))
                    self.run_script("upgrade.py", "--rollback")
                    self.assertEqual(self.config(), config)
                    self.assertFalse((self.paseo_home / "kit-state.json").exists())
                for cli in missing:
                    (self.bin / (cli + ".disabled")).rename(self.bin / cli)
                write_json(self.catalog_path, self.capabilities)

    def test_verify_runtime_and_core_requirements(self):
        self.install()
        for cli, error in (("paseo", "CLI_MISSING"), ("node", "CLI_MISSING")):
            (self.bin / cli).rename(self.bin / (cli + ".disabled"))
            result = self.run_script("verify_setup.py", expected=1)
            self.assertIn(error, result["errors"])
            (self.bin / (cli + ".disabled")).rename(self.bin / cli)
        for cli in ("agy", "codex", "grok"):
            (self.bin / cli).unlink()
        result = self.run_script("verify_setup.py", expected=1)
        self.assertEqual(result["status"], "CORE_NOT_READY")
        self.assertNotIn("CLI_MISSING", result["errors"])
        result = self.install("--verify", expected=1)
        self.assertEqual(result["error"], "POST_VERIFY_FAILED")
        self.assertEqual(result["verification"]["status"], "CORE_NOT_READY")

    def test_ready_provider_model_and_mode_drift_still_fails(self):
        for field in ("models", "modes"):
            catalog = copy.deepcopy(self.capabilities)
            catalog["providers"][0][field] = []
            write_json(self.catalog_path, catalog)
            result = self.install("--verify", expected=1)
            self.assertEqual(result["error"], "POST_VERIFY_FAILED")
            self.assertIn("PROFILES_PENDING_ENABLE", result["verification"]["errors"])

    def test_unconfigured_optional_provider_and_zero_enabled_profiles(self):
        catalog = copy.deepcopy(self.capabilities)
        catalog["providers"][2].update(enabled=False, status="unavailable")
        write_json(self.catalog_path, catalog)
        receipt = self.install("--verify")
        self.assertEqual(receipt["status"], "ready")
        self.assertEqual(receipt["pendingProviders"], ["grok"])
        self.run_script("upgrade.py", "--rollback")
        for provider in catalog["providers"]:
            provider.update(enabled=False, status="unavailable")
        write_json(self.catalog_path, catalog)
        receipt = self.install("--verify", expected=1)
        self.assertIn("PROFILES_PENDING_ENABLE", receipt["verification"]["errors"])
        self.assert_original_owned()

    def test_cli_catalog_failure_is_rejected_by_install_verification(self):
        self.env["KIT_CLI_MODEL_MISMATCH"] = "1"
        result = self.install("--verify", expected=1)
        self.assertIn("PROFILES_PENDING_ENABLE", result["verification"]["errors"])
        self.assertTrue(all("cli_catalog_unverified" in p["reasons"] for p in result["verification"]["kitProfiles"]))
        self.assert_original_owned()

    def test_standalone_verify_cli_catalog_and_offline_checks_are_readonly(self):
        self.install()
        (self.paseo_home / "cli-client-id").unlink()
        for action in ("verify", "--check", "--plan", "--dry-run"):
            before = tree_snapshot(self.root)
            receipt = (self.run_script("verify_setup.py") if action == "verify" else
                       self.run_script("upgrade.py", action)["verification"])
            self.assertTrue(receipt["ok"])
            self.assertEqual(tree_snapshot(self.root), before)
            self.assertFalse((self.paseo_home / "cli-client-id").exists())
        self.env["KIT_CLI_MODEL_MISMATCH"] = "1"
        for action in ("verify", "--check", "--plan", "--dry-run"):
            before = tree_snapshot(self.root)
            receipt = (self.run_script("verify_setup.py", expected=1) if action == "verify" else
                       self.run_script("upgrade.py", action)["verification"])
            self.assertFalse(receipt["ok"])
            self.assertIn("PROFILES_PENDING_ENABLE", receipt["errors"])
            self.assertTrue(all("cli_catalog_unverified" in p["reasons"] for p in receipt["kitProfiles"]))
            self.assertEqual(tree_snapshot(self.root), before)
        catalog = copy.deepcopy(self.capabilities)
        catalog["daemonReachable"] = False
        write_json(self.catalog_path, catalog)
        for action in ("verify", "--check", "--plan", "--dry-run"):
            before = tree_snapshot(self.root)
            receipt = (self.run_script("verify_setup.py", expected=1) if action == "verify" else
                       self.run_script("upgrade.py", action)["verification"])
            self.assertIn("DAEMON_UNREACHABLE", receipt["errors"])
            self.assertTrue(all("cli_catalog_unverified" not in p["reasons"] for p in receipt["kitProfiles"]))
            self.assertEqual(tree_snapshot(self.root), before)

    def test_missing_client_id_corrupt_unscoped_catalog_is_rejected_without_writes(self):
        self.install()
        client_id = self.paseo_home / "cli-client-id"
        self.assertEqual(stat.S_IMODE(client_id.stat().st_mode), 0o600)
        client_id.unlink()
        catalog = copy.deepcopy(self.capabilities)
        catalog["cliModels"] = {p["provider"]: [
            {"id": m["id"], "thinkingOptionIds": [t["id"] for t in m["thinkingOptions"]]}
            for m in p["models"]] for p in catalog["providers"]}
        catalog["cliModels"]["codex"] = []
        write_json(self.catalog_path, catalog)
        before = tree_snapshot(self.root)
        for action in ("verify", "--check", "--plan", "--dry-run"):
            with self.subTest(action=action):
                receipt = (self.run_script("verify_setup.py", expected=1) if action == "verify" else
                           self.run_script("upgrade.py", action)["verification"])
                self.assertFalse(receipt["ok"])
                self.assertIn("PROFILES_PENDING_ENABLE", receipt["errors"])
                for profile in receipt["kitProfiles"]:
                    self.assertEqual("cli_catalog_unverified" in profile["reasons"],
                                     profile["provider"] == "codex")
                self.assertEqual(tree_snapshot(self.root), before)
                self.assertFalse(client_id.exists())

    def test_missing_runtime_rejected_before_any_install_or_upgrade_writes(self):
        for cli in ("paseo", "node"):
            with self.subTest(cli=cli):
                (self.bin / cli).rename(self.bin / (cli + ".disabled"))
                for script, flags in (("install.py", []), ("upgrade.py", ["--apply", "--to", "HEAD", "--skip-tests"]),
                                      ("upgrade.py", ["--repair"])):
                    before = tree_snapshot(self.root)
                    repo_before = tree_snapshot(ROOT)
                    receipt = self.run_script(script, *flags, expected=1)
                    self.assertEqual(receipt["error"], "CLI_MISSING")
                    self.assertEqual(tree_snapshot(self.root), before)
                    self.assertEqual(tree_snapshot(ROOT), repo_before)
                    self.assertFalse((self.paseo_home / "kit-receipts").exists())
                self.install("--dry-run")
                (self.bin / (cli + ".disabled")).rename(self.bin / cli)

    def test_remote_divergence_new_branch_and_local_ahead(self):
        remote = self.root / "remote-boundaries"
        shutil.copytree(ROOT, remote, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        def git(repo, *args):
            result = subprocess.run([shutil.which("git"), "-C", str(repo), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip()
        def commit(repo, name):
            (repo / (name + ".txt")).write_text(name)
            git(repo, "add", ".")
            git(repo, "-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid", "commit", "-m", name)
        git(remote, "init", "-b", "main")
        commit(remote, "base")
        clones = []
        cases = (("diverged", []), ("diverged", ["--to", "main"]),
                 ("release", ["--to", "release"]), ("release-fail", ["--to", "release"]),
                 ("release-detached-fail", ["--to", "release"]),
                 ("ahead", []), ("ahead", ["--to", "main"]))
        for i in range(len(cases)):
            clone = self.root / ("boundary-clone" + str(i))
            git(self.root, "clone", str(remote), str(clone))
            clones.append(clone)
        commit(remote, "remote-change")
        git(remote, "branch", "release")
        self.config_path.write_text(json.dumps(self.original, ensure_ascii=False, indent=2) + "\n")
        for clone, (scenario, flags) in zip(clones, cases):
            with self.subTest(scenario=scenario, flags=flags):
                if scenario == "diverged":
                    commit(clone, "local-change")
                if scenario == "ahead":
                    git(clone, "fetch", "origin")
                    git(clone, "merge", "--ff-only", "origin/main")
                    commit(clone, "local-ahead")
                if "detached" in scenario:
                    git(clone, "checkout", "--detach")
                previous = git(clone, "rev-parse", "HEAD")
                original_branch = git(clone, "branch", "--show-current")
                before = self.config_path.read_bytes()
                before_home = tree_snapshot(self.home)
                before_daemon = tree_snapshot(self.paseo_home)
                if "fail" in scenario:
                    self.env["KIT_CLI_MODEL_MISMATCH"] = "1"
                command = [sys.executable, "-B", str(clone / "scripts/upgrade.py"), "--apply", "--skip-tests", *flags,
                           "--paseo-home", str(self.paseo_home), "--home-dir", str(self.home),
                           "--cwd", str(self.root), "--paseo-bin", str(self.paseo_bin),
                           "--probe-script", str(self.probe_path), "--json"]
                result = subprocess.run(command, capture_output=True, text=True, env=self.env, timeout=60)
                self.env.pop("KIT_CLI_MODEL_MISMATCH", None)
                failure = scenario == "diverged" or "fail" in scenario
                self.assertEqual(result.returncode, 1 if failure else 0, result.stdout + result.stderr)
                receipt = json.loads(result.stdout)
                if scenario == "diverged":
                    self.assertEqual(receipt["error"], "NON_FAST_FORWARD")
                    self.assertEqual(tree_snapshot(self.paseo_home), before_daemon)
                if failure:
                    if "fail" in scenario:
                        self.assertEqual(receipt["error"], "POST_VERIFY_FAILED")
                    self.assertEqual(git(clone, "branch", "--show-current"), original_branch)
                    self.assertEqual(git(clone, "rev-parse", "HEAD"), previous)
                    self.assertNotIn("release", git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines())
                    self.assertEqual(self.config_path.read_bytes(), before)
                    self.assertEqual(tree_snapshot(self.home), before_home)
                else:
                    if scenario == "release":
                        self.assertEqual(git(clone, "branch", "--show-current"), "release")
                        self.assertEqual(git(clone, "rev-parse", "--abbrev-ref", "@{upstream}"), "origin/release")
                        self.assertEqual(git(clone, "rev-parse", "HEAD"), git(remote, "rev-parse", "release"))
                    else:
                        self.assertEqual(git(clone, "rev-parse", "HEAD"), previous)
                    self.run_script("upgrade.py", "--rollback")
                    self.assertEqual(self.config_path.read_bytes(), before)
                self.assertEqual(git(clone, "status", "--porcelain"), "")

    def test_remote_fast_forward_and_exact_failure_restore(self):
        remote = self.root / "remote"
        shutil.copytree(ROOT, remote, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        git_bin = shutil.which("git")
        def git(repo, *args):
            result = subprocess.run([git_bin, "-C", str(repo), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip()
        def commit(message):
            git(remote, "add", ".")
            git(remote, "-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid", "commit", "-m", message)
        git(remote, "init", "-b", "main")
        lock = json.loads((remote / "kit.lock.json").read_text())
        lock["kitVersion"] = "1.3.0"
        write_json(remote / "kit.lock.json", lock)
        commit("v1.3.0")
        old = git(remote, "rev-parse", "HEAD")
        clones = []
        for i in range(8):
            clone = self.root / ("clone" + str(i))
            git(self.root, "clone", str(remote), str(clone))
            clones.append(clone)
        lock["kitVersion"] = "1.4.0"
        write_json(remote / "kit.lock.json", lock)
        (remote / "tests/test_kit_scripts.py").write_text("import unittest\nclass Fail(unittest.TestCase):\n def test_fail(self): self.fail('fixture')\n")
        commit("v1.4.0")
        git(remote, "tag", "v1.4.0")
        latest = git(remote, "rev-parse", "HEAD")
        cases = ((["--skip-tests"], None), (["--fetch", "--skip-tests"], None),
                 (["--to", "main", "--skip-tests"], None), ([], "PREFLIGHT_TESTS_FAILED"),
                 (["--skip-tests"], "POST_VERIFY_FAILED"), (["--to", "main"], "PREFLIGHT_TESTS_FAILED"),
                 (["--to", "main", "--skip-tests"], "POST_VERIFY_FAILED"),
                 (["--to", "v1.4.0", "--skip-tests"], None))
        # Use the installer's canonical JSON format so byte-level rollback checks are meaningful.
        self.config_path.write_text(json.dumps(self.original, ensure_ascii=False, indent=2) + "\n")
        for clone, (flags, failure) in zip(clones, cases):
            with self.subTest(flags=flags, failure=failure):
                before = self.config_path.read_bytes()
                if failure == "POST_VERIFY_FAILED":
                    self.env["KIT_CLI_MODEL_MISMATCH"] = "1"
                command = [sys.executable, "-B", str(clone / "scripts/upgrade.py"), "--apply", *flags,
                           "--paseo-home", str(self.paseo_home), "--home-dir", str(self.home),
                           "--cwd", str(self.root), "--paseo-bin", str(self.paseo_bin),
                           "--probe-script", str(self.probe_path), "--json"]
                result = subprocess.run(command, capture_output=True, text=True, env=self.env, timeout=60)
                self.env.pop("KIT_CLI_MODEL_MISMATCH", None)
                self.assertEqual(result.returncode, 1 if failure else 0, result.stdout + result.stderr)
                receipt = json.loads(result.stdout)
                self.assertEqual(git(clone, "branch", "--show-current"), "" if "v1.4.0" in flags else "main")
                self.assertEqual(git(clone, "rev-parse", "HEAD"), old if failure else latest)
                self.assertEqual(git(clone, "rev-parse", "refs/heads/main"), old if failure or "v1.4.0" in flags else latest)
                if failure:
                    self.assertEqual(receipt["error"], failure)
                    self.assertEqual(self.config_path.read_bytes(), before)
                else:
                    self.assertEqual(receipt["installation"]["verification"]["kitState"]["kitVersion"], "1.4.0")
                    self.run_script("upgrade.py", "--rollback")
                    self.assertEqual(self.config_path.read_bytes(), before)

    def test_upgrade_to_ref_dirty_clean_and_preflight_restore(self):
        repo = self.root / "kit-repo"
        shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        git_bin = shutil.which("git")
        def git(*args):
            result = subprocess.run([git_bin, "-C", str(repo), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip()
        git("init", "-b", "fixture")
        git("add", ".")
        git("-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid", "commit", "-m", "base")
        # A deliberately failing target test proves preflight restores the branch.
        (repo / "tests/test_kit_scripts.py").write_text("import unittest\nclass Fail(unittest.TestCase):\n def test_fail(self): self.fail('fixture')\n")
        git("add", ".")
        git("-c", "user.name=Kit Test", "-c", "user.email=kit@example.invalid", "commit", "-m", "target")
        git("tag", "test-target")
        git("checkout", "fixture~1", "-b", "original")
        command = [sys.executable, "-B", str(repo / "scripts/upgrade.py"), "--apply", "--to", "test-target", "--no-fetch",
                   "--paseo-home", str(self.paseo_home), "--home-dir", str(self.home), "--cwd", str(self.root),
                   "--paseo-bin", str(self.paseo_bin), "--probe-script", str(self.probe_path), "--json"]
        def run(extra, expected):
            result = subprocess.run(command + extra, capture_output=True, text=True, env=self.env, timeout=60)
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            for secret in (SECRET, PASSWORD):
                self.assertNotIn(secret, result.stdout + result.stderr)
            return json.loads(result.stdout)
        (repo / "dirty").write_text("dirty")
        self.assertEqual(run(["--skip-tests"], 1)["error"], "DIRTY_REPO")
        (repo / "dirty").unlink()
        original = self.config_path.read_bytes()
        self.assertEqual(run([], 1)["error"], "PREFLIGHT_TESTS_FAILED")
        self.assertEqual(git("branch", "--show-current"), "original")
        self.assertEqual(self.config_path.read_bytes(), original)
        self.assertFalse((self.paseo_home / "kit-state.json").exists())
        self.assertEqual(run(["--skip-tests"], 0)["status"], "upgraded")
        self.assertEqual(git("rev-parse", "HEAD"), git("rev-parse", "test-target"))
        self.assertEqual(json.loads((self.paseo_home / "kit-state.json").read_text())["repoPath"], str(repo))


if __name__ == "__main__":
    unittest.main()
