"""VM-1..VM-5: replay real protocol failures in temporary ledgers."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OrchGateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / 'ledger'

    def call(self, command, *args, error=None):
        cmd = [sys.executable, '-B', str(ROOT / 'scripts/orch_ctl.py'), command, '--json']
        if command != 'materialize':
            cmd += ['--ledger', str(self.ledger)]
        if command in ('freeze', 'record-verdict', 'status'):
            cmd += ['--plan-rev', 'r1']
        r = subprocess.run(cmd + list(args), text=True, capture_output=True)
        self.assertEqual(r.returncode, 1 if error else 0, r.stdout + r.stderr)
        result = json.loads(r.stdout)
        if error:
            self.assertEqual(result['error'], error)
        return result

    def freeze(self, text='a'):
        p = self.root / 'artifact'
        p.write_text(text)
        return self.call('freeze', '--artifact', str(p))['candidate']

    def receipt(self, candidate, verdict, rid, *extra, role='validator', scope='code', error=None):
        return self.call('record-verdict', '--candidate', candidate, '--role', role,
                         '--producer-id', rid, '--verdict', verdict, '--scope', scope,
                         '--receipt-id', rid, *extra, error=error)

    def test_vm1_materialization_safety(self):
        profiles = json.loads((ROOT / 'config/agent-profiles.template.json').read_text())
        codex = [p for p in profiles if p['provider'] == 'codex']
        self.assertEqual(len(codex), 4)
        for p in codex:
            r = self.call('materialize', '--profile', p['id'])
            self.assertIs(r['settings']['features']['features']['multi_agent_v2'], False)
            self.assertTrue(r['notifyOnFinish'])
            self.call('materialize', '--profile', p['id'], '--raw-options', '{"multi_agent_v2":false}', error='CODEX_OPTIONS_FLATTENED')
            for tier in ('max', 'ultra'):
                self.call('materialize', '--profile', p['id'], '--override-thinking', tier, error='UNAPPROVED_TIER_ESCALATION')
        pid = codex[0]['id']
        self.call('materialize', '--profile', pid, '--override-provider', 'codex/new', error='UNAPPROVED_TIER_ESCALATION')
        r = self.call('materialize', '--profile', pid, '--user-override', '--override-provider', 'codex/new', '--override-thinking', 'max')
        self.assertTrue(all(r['contractParity'].values()))
        for opts, extra in [('{"sandbox_mode":"danger-full-access"}', ['--isolated-workdir']), ('{}', [])]:
            self.call('materialize', '--profile', pid, '--task-access', 'readonly', '--raw-options', opts, *extra, error='READONLY_FULL_ACCESS_FORBIDDEN')
        self.call('materialize', '--profile', 'kit_orchestrator_neon', '--task-access', 'readonly', '--isolated-workdir', error='READONLY_FULL_ACCESS_FORBIDDEN')
        self.call('materialize', '--profile', 'kit_planner_gpt', '--task-access', 'readonly')
        self.call('materialize', '--profile', pid, '--task-access', 'readonly', '--isolated-workdir')
        caps = self.root / 'caps.json'
        caps.write_text(json.dumps({'providers':[{'provider':'grok','modes':[]}]}))
        self.assertNotIn('modeId', self.call('materialize', '--profile', 'kit_researcher_grok', '--capabilities', str(caps))['settings'])
        spec = importlib.util.spec_from_file_location('orch_ctl', ROOT / 'scripts/orch_ctl.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(callable(module.execute))

    def test_vm2_freeze_and_false_green(self):
        repo = self.root / 'repo'
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.DEVNULL)
        git('init'); git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '--allow-empty', '-m', 'base')
        (repo / 'dirty').write_text('x')
        self.call('freeze', '--checkout', str(repo), error='DIRTY_CHECKOUT_REFUSED')
        (repo / 'dirty').unlink()
        c = self.call('freeze', '--checkout', str(repo))['candidate_sha']
        self.assertEqual((self.ledger / 'frozen_candidates.jsonl').stat().st_mode & 0o777, 0o600)
        self.receipt(c, 'PASS', 'self', role='author', error='AUTHOR_CANNOT_SELF_CERTIFY')
        self.receipt(c, 'PASS', 'lead', role='lead', error='AUTHOR_CANNOT_SELF_CERTIFY')
        self.receipt(c, 'provisional_metrics_ok', 'metrics', role='author')
        (self.ledger / 'state.json').write_text('{"releaseAllowed":true,"gateState":"release_ok"}')
        self.assertFalse(self.call('status')['releaseAllowed'])
        self.receipt(c, 'FAIL', 'fail')
        self.assertFalse(self.call('status')['releaseAllowed'])
        self.receipt(c, 'preview_ok', 'author-preview', role='author')
        self.assertFalse(self.call('status')['releaseAllowed'])
        self.receipt(c, 'PASS', 'pass')
        self.assertTrue(self.call('status', '--checkout', str(repo))['releaseAllowed'])
        (repo / 'dirty').write_text('x')
        self.assertFalse(self.call('status', '--checkout', str(repo))['releaseAllowed'])
        (repo / 'dirty').unlink()
        git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '--allow-empty', '-m', 'changed')
        self.assertFalse(self.call('status', '--checkout', str(repo))['releaseAllowed'])

    def test_vm3_receipt_budget_stale_and_idempotence(self):
        c = self.freeze()
        self.receipt(c, 'BLOCKED', 'env')
        self.receipt(c, 'FAIL', 'one')
        self.receipt(c, 'FAIL', 'one')
        self.receipt(c, 'FAIL', 'two')
        self.assertEqual(self.call('status')['gateState'], 'diagnosis_only')
        self.receipt(c, 'FAIL', 'changed-producer', error='ORDINARY_REPAIR_EXHAUSTED')
        self.receipt(c, 'FAIL', 'diagnosis', '--is-diagnosis')
        self.assertEqual(self.call('status')['gateState'], 'locked_replan_required')
        self.receipt(c, 'PASS', 'four', '--is-diagnosis', error='LOCKED_REPLAN_REQUIRED')
        # Independent scope is not a rename of the failed scope; old receipts
        # cannot certify a newer frozen object even on that independent scope.
        newer = self.freeze('new')
        self.receipt(c, 'PASS', 'late', scope='docs', error='STALE_CANDIDATE_RECEIPT')
        self.assertFalse(self.call('status')['releaseAllowed'])
        self.assertEqual(len((self.ledger / 'receipts.jsonl').read_text().splitlines()), 5)
        self.assertTrue(json.loads((self.ledger / 'receipts.jsonl').read_text().splitlines()[-1])['superseded'])
        self.assertNotEqual(c, newer)

    def test_vm4_monitor_pre_wake_filter(self):
        for _ in range(48):
            r = self.call('monitor-check', '--job-id', 'job', '--state', 'running')
            self.assertFalse(r['shouldWakeLead'])
            self.assertIsNone(r['event'])
        self.assertEqual(len((self.ledger / 'heartbeat.log').read_text().splitlines()), 48)
        for state in ('failed', 'unknown', 'completed'):
            r = self.call('monitor-check', '--job-id', 'job', '--state', state)
            self.assertTrue(r['shouldWakeLead']); self.assertTrue(r['eventId'])
            self.assertFalse(self.call('monitor-check', '--job-id', 'job', '--state', state)['shouldWakeLead'])
        self.assertTrue(self.call('monitor-check', '--job-id', 'job', '--state', 'running', '--milestone', 'epoch1')['shouldWakeLead'])
        self.assertFalse(self.call('monitor-check', '--job-id', 'job', '--state', 'running', '--milestone', 'epoch1')['shouldWakeLead'])


    def test_diagnosis_pass_can_release_and_non_json_matrix(self):
        c = self.freeze()
        self.receipt(c, 'FAIL', 'f1')
        self.receipt(c, 'FAIL', 'f2')
        self.receipt(c, 'PASS', 'd1', '--is-diagnosis')
        self.assertTrue(self.call('status')['releaseAllowed'])
        self.receipt(c, 'PASS', 'd2', '--is-diagnosis', error='ORDINARY_REPAIR_EXHAUSTED')
        matrix = self.root / 'matrix.md'
        matrix.write_text('frozen acceptance')
        p = self.root / 'artifact'
        self.assertEqual(self.call('freeze', '--artifact', str(p), '--matrix', str(matrix))['matrix'], matrix.read_text())

    def test_vm5_skill_references_and_retired_providers(self):
        for p in (ROOT / 'skills').rglob('*.md'):
            text = p.read_text()
            for target in re.findall(r'\]\(([^)]+)\)', text):
                if '://' not in target and not target.startswith('#'):
                    path = p.parent / target.split('#')[0]
                    self.assertTrue(path.is_file(), str(path))
                    self.assertTrue(path.read_text())
            for retired in ('codex-worker', 'antigravity-worker', 'grok-worker', '回到 idle', '回 idle'):
                self.assertNotIn(retired, text)
