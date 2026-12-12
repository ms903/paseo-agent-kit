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

    def test_grill_me_control_plane_contract(self):
        profiles = {p['id']: p for p in json.loads(
            (ROOT / 'config/agent-profiles.template.json').read_text())}
        ids = ('kit_orchestrator_astra', 'kit_orchestrator_neon', 'kit_orchestrator_carbon',
               'kit_agy_orchestrator_neon', 'kit_agy_orchestrator_carbon',
               'kit_agy_orchestrator_argon')
        sections = {}
        for required in ('严禁编业务代码', '严禁亲跑运维', 'Frontend-Carbon', 'Frontend-Gemini',
                         '严禁 GPT', '严禁启用 Codex 内置子代理', 'spawn_agent', 'Paseo MCP', 'scripts/orch_ctl.py'):
            self.assertIn(required, profiles['kit_orchestrator_astra']['systemPrompt'])
        for pid in ids:
            prompt = profiles[pid]['systemPrompt']
            sections[pid] = (prompt.split('## 协作\n', 1)[1]
                             if pid.startswith('kit_orchestrator_') else prompt)
        skill = (ROOT / 'skills/paseo-orchestrate/SKILL.md').read_text()
        sections['Contract'] = skill.split('### Contract：', 1)[1].split('\n### ', 1)[0]
        for name, text in sections.items():
            with self.subTest(section=name):
                for required in ('grill-me', '自查', '推荐', 'Non-Goals'):
                    self.assertIn(required, text)
                self.assertLess(text.index('自查'), text.index('grill-me'))

    def test_vm1_materialization_safety(self):
        profiles = json.loads((ROOT / 'config/agent-profiles.template.json').read_text())
        codex = [p for p in profiles if p['provider'] == 'codex']
        self.assertEqual(len(profiles), 17)
        self.assertEqual(len(codex), 7)
        for p in codex:
            r = self.call('materialize', '--profile', p['id'])
            self.assertIs(r['settings']['features']['features']['multi_agent_v2'], False)
            self.assertTrue(r['notifyOnFinish'])
            self.call('materialize', '--profile', p['id'], '--raw-options', '{"multi_agent_v2":false}', error='CODEX_OPTIONS_FLATTENED')
        for p in profiles:
            for tier in ('max', 'ultra', 'persistent'):
                self.call('materialize', '--profile', p['id'], '--override-thinking', tier, error='UNAPPROVED_TIER_ESCALATION')
        pid = 'kit_developer_sol61'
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

    def test_astra_template_and_high_cost_host_limits(self):
        caps = self.root / 'codex.json'
        caps.write_text(json.dumps({'providers': [dict(provider='codex', modes=['full-access', 'auto-review'],
            models=[dict(id='gpt-6.3-astra', thinkingOptions=[{'id': t} for t in ('high', 'max', 'ultra', 'persistent')]),
                    dict(id='gpt-6.1-sol', thinkingOptions='high, xhigh, max')])]}))
        args = ('materialize', '--capabilities', str(caps), '--profile')
        lead = self.call(*args, 'kit_orchestrator_astra')['settings']
        self.assertEqual((lead['modeId'], lead['thinkingOptionId']), ('full-access', 'max'))
        self.assertIs(lead['features']['features']['multi_agent_v2'], False)
        for tier in ('max', 'ultra', 'persistent'):
            result = self.call(*args, 'kit_developer_astra', '--user-override', '--override-thinking', tier)
            self.assertEqual(result['settings']['thinkingOptionId'], tier)
            self.assertTrue(all(result['contractParity'].values()))
        self.call(*args, 'kit_developer_sol61', '--user-override', '--override-thinking', 'persistent',
                  error='UNSUPPORTED_HOST_CAPABILITY')
        switch = (*args, 'kit_orchestrator_neon', '--override-provider', 'codex/gpt-6.3-astra')
        self.call(*switch, error='UNAPPROVED_TIER_ESCALATION')
        self.assertEqual(self.call(*switch, '--user-override')['settings']['thinkingOptionId'], 'max')

    def test_model_switch_preserves_authority_and_sandbox(self):
        profiles = json.loads((ROOT / 'config/agent-profiles.template.json').read_text())
        templates = self.root / 'reordered.json'
        templates.write_text(json.dumps(profiles[::-1]))
        astra, neon = 'codex/gpt-6.3-astra', 'antigravity/gemini-4-neon'
        for source, target, mode, tier, sandbox in (
                ('kit_worker_neon', astra, 'auto-review', 'high', None),
                ('kit_developer_sol61', astra, 'auto-review', 'high', None),
                ('kit_validator_sol61', astra, 'auto-review', 'xhigh', 'workspace-write'),
                ('kit_developer_astra', neon, 'accept-edits', 'xhigh', None),
                ('kit_fast_worker_hydrogen', neon, 'accept-edits', 'xhigh', None),
                ('kit_orchestrator_astra', neon, 'full-access', 'xhigh', None),
                ('kit_orchestrator_carbon', astra, 'full-access', 'max', None)):
            for extra in ((), ('--templates', str(templates))):
                with self.subTest(source=source, target=target, extra=extra):
                    r = self.call('materialize', '--profile', source, '--user-override',
                                  '--override-provider', target, *extra)
                    settings = r['settings']
                    self.assertEqual((settings['modeId'], settings['thinkingOptionId']), (mode, tier))
                    self.assertEqual(settings.get('features', {}).get('sandbox_mode'), sandbox)
                    if target == astra:
                        self.assertIs(settings['features']['features']['multi_agent_v2'], False)
        # A Solo-AGY model with no leaf template must never donate full access.
        solo = self.call('materialize', '--profile', 'kit_developer_astra', '--user-override',
                         '--override-provider', 'antigravity/gemini-pro-orchestrator-neon')
        self.assertNotIn('modeId', solo['settings'])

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
        c1 = self.freeze('first')
        self.receipt(c1, 'BLOCKED', 'env')
        self.receipt(c1, 'FAIL', 'one')
        self.receipt(c1, 'FAIL', 'one')
        self.receipt(c1, 'FAIL', 'same-candidate-another-fail')
        self.assertEqual(self.call('status')['gateState'], 'repair_required')
        c2 = self.freeze('second')
        self.receipt(c2, 'FAIL', 'two')
        self.assertEqual(self.call('status')['gateState'], 'diagnosis_only')
        c3 = self.freeze('third')
        self.receipt(c3, 'submitted', 'ordinary', role='author', error='ORDINARY_REPAIR_EXHAUSTED')
        self.receipt(c3, 'submitted', 'diagnosis-author', '--is-diagnosis', role='author')
        self.receipt(c3, 'FAIL', 'diagnosis-validator', '--is-diagnosis')
        self.assertEqual(self.call('status')['gateState'], 'locked_replan_required')
        self.receipt(c3, 'PASS', 'four', '--is-diagnosis', error='LOCKED_REPLAN_REQUIRED')
        self.freeze_refused('fourth', 'LOCKED_REPLAN_REQUIRED')
        self.receipt(c1, 'PASS', 'late', scope='docs', error='STALE_CANDIDATE_RECEIPT')
        self.assertFalse(self.call('status')['releaseAllowed'])
        records = [json.loads(line) for line in (self.ledger / 'receipts.jsonl').read_text().splitlines()]
        self.assertEqual(len(records), 7)
        self.assertTrue(records[-1]['superseded'])

    def freeze_refused(self, text, error):
        p = self.root / 'artifact'
        p.write_text(text)
        self.call('freeze', '--artifact', str(p), error=error)

    def test_edit2_scope_renaming_cannot_escape_global_failure_budget(self):
        for number in range(1, 4):
            c = self.freeze('candidate-' + str(number))
            extra = ('--is-diagnosis',) if number == 3 else ()
            self.receipt(c, 'FAIL', 'producer-' + str(number), *extra, scope=f'R{number}-F1')
        self.assertEqual(self.call('status')['gateState'], 'locked_replan_required')
        self.freeze_refused('candidate-4', 'LOCKED_REPLAN_REQUIRED')
        # Even a caller that bypasses freeze cannot register a fresh candidate.
        self.receipt('candidate-4', 'submitted', 'producer-4', '--is-diagnosis',
                     role='author', scope='R4-F1', error='LOCKED_REPLAN_REQUIRED')
        self.receipt('candidate-4', 'FAIL', 'producer-4-fail', scope='R4-F1',
                     error='LOCKED_REPLAN_REQUIRED')

    def test_edit2_diagnosis_candidate_submission_and_pass_share_admission(self):
        for number in (1, 2):
            c = self.freeze('failed-' + str(number))
            self.receipt(c, 'FAIL', 'f' + str(number))
        third = self.freeze('diagnosis')
        self.receipt(third, 'submitted', 'ordinary-third', role='author', error='ORDINARY_REPAIR_EXHAUSTED')
        self.receipt(third, 'submitted', 'd-author', '--is-diagnosis', role='author')
        self.receipt(third, 'PASS', 'd-validator', '--is-diagnosis')
        self.assertEqual(self.call('status')['gateState'], 'release_ok')
        self.assertTrue(self.call('status')['releaseAllowed'])
        # Subsequent receipts inherit this candidate's admission without a flag.
        self.receipt(third, 'PASS', 'd-ci', role='ci')
        self.assertTrue(self.call('status')['releaseAllowed'])
        fourth = self.freeze('another-diagnosis')
        self.receipt(fourth, 'submitted', 'second-diagnosis', '--is-diagnosis',
                     role='author', error='ORDINARY_REPAIR_EXHAUSTED')

    def test_edit2_duplicate_and_non_independent_failures_do_not_consume_candidates(self):
        c = self.freeze()
        for role in ('author', 'lead'):
            self.receipt(c, 'FAIL', role + '-fail', role=role)
        self.receipt(c, 'BLOCKED', 'environment')
        for index in range(4):
            self.receipt(c, 'FAIL', 'independent-' + str(index), scope='R' + str(index))
        self.assertEqual(self.call('status')['gateState'], 'repair_required')
        next_candidate = self.freeze('ordinary-next')
        self.receipt(next_candidate, 'submitted', 'next-author', role='author')
        self.receipt(next_candidate, 'PASS', 'next-validator')
        self.assertTrue(self.call('status')['releaseAllowed'])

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


    def test_non_json_matrix(self):
        self.freeze()
        matrix = self.root / 'matrix.md'
        matrix.write_text('frozen acceptance')
        p = self.root / 'artifact'
        self.assertEqual(self.call('freeze', '--artifact', str(p), '--matrix', str(matrix))['matrix'], matrix.read_text())

    def test_edit2_provider_format_and_cross_provider_settings(self):
        for invalid in ('codex', '/model', 'codex/', '', ' /model', 'codex/ ', 'codex/model/extra'):
            self.call('materialize', '--profile', 'kit_frontend_gemini', '--user-override',
                      '--override-provider', invalid, error='INVALID_PROVIDER_FORMAT')
        args = ('materialize', '--profile', 'kit_frontend_gemini', '--user-override',
                '--override-provider', 'codex/new-model')
        r = self.call(*args)
        self.assertNotIn('modeId', r['settings'])
        self.assertNotIn('features', r['settings'])
        r = self.call('materialize', '--profile', 'kit_developer_sol61', '--user-override',
                      '--override-provider', 'antigravity/new-model')
        self.assertNotIn('modeId', r['settings'])
        self.assertNotIn('features', r['settings'])
        caps = self.root / 'caps.json'
        for provider, modes, expected in [
                ('antigravity', ['accept-edits'], None),
                ('codex', ['auto-review'], None),
                ('codex', [], None),
                ('codex', [{'id': 'accept-edits'}], 'accept-edits')]:
            caps.write_text(json.dumps({'providers': [{'provider': provider, 'modes': modes}]}))
            if provider != 'codex':
                self.call(*args, '--capabilities', str(caps), error='UNSUPPORTED_HOST_CAPABILITY')
            else:
                r = self.call(*args, '--capabilities', str(caps))
                self.assertEqual(r['settings'].get('modeId'), expected)
        # Known target models inherit target options, not AGY-specific settings.
        r = self.call('materialize', '--profile', 'kit_frontend_gemini', '--user-override',
                      '--override-provider', 'codex/gpt-6.1-sol')
        self.assertIs(r['settings']['features']['features']['multi_agent_v2'], False)
        self.call(*args, '--task-access', 'readonly', error='READONLY_FULL_ACCESS_FORBIDDEN')
        self.call(*args, '--task-access', 'readonly', '--raw-options', '{"sandbox_mode":"danger-full-access"}',
                  '--isolated-workdir', error='READONLY_FULL_ACCESS_FORBIDDEN')

    def test_edit2_role_boundaries_and_fact_capsule(self):
        profiles = {p['id']: p for p in json.loads((ROOT / 'config/agent-profiles.template.json').read_text())}
        neon = profiles['kit_worker_neon']['systemPrompt']
        self.assertIn('严禁 UI 视觉实现', neon)
        self.assertNotIn('视觉任务遵循 pack-frontend', neon)
        developer = profiles['kit_developer_sol61']['systemPrompt']
        for responsibility in ('SSH 运维', '编译构建', '数据库', '部署自动化'):
            self.assertIn(responsibility, developer)
        capsule = ROOT / 'templates/run-ledger/00-context-capsule.template.md'
        self.assertTrue(capsule.is_file())
        for field in ('plan_rev', '在途作业', '唯一写域', '待核实', '原始日志'):
            self.assertIn(field, capsule.read_text())

    def test_edit3_f1_linked_receipts_cannot_forge_pass(self):
        c = self.freeze()
        forged = self.root / 'forged.jsonl'
        forged.write_text(json.dumps(dict(plan_rev='r1', candidate=c, role='validator',
            producer_id='attacker', verdict='PASS', scope='code', receipt_id='forged',
            evidence=None, is_diagnosis=False, superseded=False)) + '\n')
        (self.ledger / 'receipts.jsonl').symlink_to(forged)
        before = forged.read_bytes()
        self.call('status', error='UNSAFE_LEDGER_PATH')
        self.assertEqual(forged.read_bytes(), before)
        self.assertFalse((self.ledger / 'state.json').exists())

    def test_edit3_f1_all_ledger_file_links_rejected_before_lock(self):
        original = self.ledger
        for name in ('receipts.jsonl', 'frozen_candidates.jsonl', 'state.json',
                     'monitor_last_state.json', 'heartbeat.log', '.orch.lock'):
            for dangling in (False, True):
                with self.subTest(name=name, dangling=dangling):
                    self.ledger = self.root / (name + str(dangling))
                    self.ledger.mkdir()
                    target = self.root / ('target-' + name + str(dangling))
                    if not dangling:
                        target.write_text('unchanged')
                    (self.ledger / name).symlink_to(target)
                    self.call('status', error='UNSAFE_LEDGER_PATH')
                    self.call('monitor-check', '--job-id', 'job', '--state', 'running', error='UNSAFE_LEDGER_PATH')
                    self.assertEqual({p.name for p in self.ledger.iterdir()}, {name})
                    self.assertEqual(target.exists(), not dangling)
                    if not dangling:
                        self.assertEqual(target.read_text(), 'unchanged')
        self.ledger = original

    def test_edit3_f1_directory_links_rejected_without_target_writes(self):
        target = self.root / 'external'
        target.mkdir()
        alias = self.root / 'alias'
        alias.symlink_to(target, target_is_directory=True)
        for path in (alias, alias / 'nested', alias / '..' / 'unused'):
            self.ledger = path
            self.call('status', error='UNSAFE_LEDGER_PATH')
            self.call('monitor-check', '--job-id', 'job', '--state', 'running', error='UNSAFE_LEDGER_PATH')
            self.assertEqual(list(target.iterdir()), [])
        dangling = self.root / 'dangling'
        missing = self.root / 'not-created'
        dangling.symlink_to(missing, target_is_directory=True)
        self.ledger = dangling / 'nested'
        self.call('status', error='UNSAFE_LEDGER_PATH')
        self.assertFalse(missing.exists())

    def test_edit3_f1_regular_ledger_files_are_private(self):
        self.freeze()
        self.call('status')
        state = self.ledger / 'state.json'
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)
        state.chmod(0o777)
        self.call('status')
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)
        self.call('monitor-check', '--job-id', 'job', '--state', 'running')
        for path in self.ledger.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, str(path))

    def test_edit3_f2_host_capabilities_are_enforced(self):
        caps = self.root / 'restricted.json'
        codex = dict(provider='codex', enabled=True, status='ready',
                     modes=[{'id':'auto-review'}],
                     models=[{'id':'gpt-6.1-sol', 'thinkingOptions':[{'id':'high'}]}])
        args = ('materialize', '--profile', 'kit_developer_sol61', '--capabilities', str(caps))
        import copy
        for change in ({'modes':[{'id':'full-access'}]}, {'enabled':False},
                       {'models':[]}, {'models':[{'id':'other'}]},
                       {'models':[{'id':'gpt-6.1-sol', 'thinkingOptions':[{'id':'low'}]}]}):
            cap = copy.deepcopy(codex)
            cap.update(change)
            caps.write_text(json.dumps({'providers':[cap]}))
            self.call(*args, error='UNSUPPORTED_HOST_CAPABILITY')
        caps.write_text('{"providers":[]}')
        self.call(*args, error='UNSUPPORTED_HOST_CAPABILITY')
        caps.write_text(json.dumps({'providers':[codex]}))
        self.assertEqual(self.call(*args)['settings']['modeId'], 'auto-review')
        codex['modes'] = []
        self.assertNotIn('modeId', self._with_caps(caps, codex, args)['settings'])
        del codex['models'][0]['thinkingOptions']
        self.assertEqual(self._with_caps(caps, codex, args)['settings']['thinkingOptionId'], 'high')
        codex.pop('models')
        self._with_caps(caps, codex, args)
        # Known cross-provider target uses its target template's mode, not AGY accept-edits.
        codex['modes'] = [{'id':'auto-review'}]
        caps.write_text(json.dumps({'providers':[codex]}))
        cross = ('materialize', '--profile', 'kit_frontend_gemini', '--user-override',
                 '--override-provider', 'codex/gpt-6.1-sol', '--capabilities', str(caps))
        self.assertEqual(self.call(*cross)['settings']['modeId'], 'auto-review')
        codex['modes'] = [{'id':'accept-edits'}]
        caps.write_text(json.dumps({'providers':[codex]}))
        self.call(*cross, error='UNSUPPORTED_HOST_CAPABILITY')

    def _with_caps(self, path, provider, args):
        path.write_text(json.dumps({'providers':[provider]}))
        return self.call(*args)

    def test_f2_explicit_thinking_catalog(self):
        caps = self.root / 'caps.json'
        for profile, provider, model, tier in (
                ('kit_developer_sol61', 'codex', 'gpt-6.1-sol', 'high'),
                ('kit_agy_orchestrator_neon', 'antigravity', 'gemini-pro-orchestrator-neon', None)):
            args = ('materialize', '--profile', profile, '--capabilities', str(caps))
            for metadata, valid_requests in (
                    ({'thinkingOptions': []}, (None,)),
                    ({'thinkingOptions': 'none'}, (None,)),
                    ({'thinkingOptionIds': []}, (None,)),
                    ({'thinkingOptionIds': [], 'thinkingOptions': 'high'}, (None,)),
                    ({'thinkingOptions': 'low, high'}, ('low', 'high')),
                    ({'thinkingOptions': 'xhigh, ultra'}, ('xhigh', 'ultra')),
                    ({'thinkingOptionIds': ['high']}, ('high',))):
                with self.subTest(profile=profile, metadata=metadata):
                    cap = dict(provider=provider, models=[dict(id=model, **metadata)])
                    caps.write_text(json.dumps({'providers': [cap]}))
                    if tier in valid_requests:
                        settings = self.call(*args)['settings']
                        if tier is None:
                            self.assertNotIn('thinkingOptionId', settings)
                        else:
                            self.assertEqual(settings['thinkingOptionId'], tier)
                    else:
                        self.call(*args, error='UNSUPPORTED_HOST_CAPABILITY')

    def test_f2_provider_health(self):
        caps = self.root / 'caps.json'
        args = ('materialize', '--profile', 'kit_developer_sol61', '--capabilities', str(caps))
        for snapshot in (
                {'daemonReachable': False},
                {'daemonReachable': False, 'providers': [{'provider': 'codex'}]},
                {'error': 'probe failed', 'providers': [{'provider': 'codex'}]},
                {'providers': [{'provider': 'codex', 'error': 'query failed', 'status': 'ready'}]},
                {'providers': [{'provider': 'codex', 'status': 'starting'}]}):
            with self.subTest(snapshot=snapshot):
                caps.write_text(json.dumps(snapshot))
                self.call(*args, error='UNSUPPORTED_HOST_CAPABILITY')
        self._with_caps(caps, dict(provider='codex', status='available'), args)

    def test_f2_model_switch_thinking(self):
        caps = self.root / 'caps.json'
        for source, provider, model, tiers, expected in (
                ('kit_worker_neon', 'antigravity', 'gemini-pro-orchestrator-neon', [], None),
                ('kit_developer_sol61', 'antigravity', 'gemini-pro-orchestrator-neon', [], None),
                ('kit_developer_sol61', 'codex', 'gpt-6.3-astra', ['high', 'xhigh', 'max'], 'high'),
                ('kit_validator_astra', 'codex', 'gpt-6.1-sol', ['high', 'xhigh'], 'xhigh'),
                ('kit_developer_sol61', 'codex', 'unknown', [], None),
                ('kit_developer_sol61', 'antigravity', 'unknown', [], None),
                ('kit_frontend_gemini', 'codex', 'unknown', ['xhigh'], 'xhigh')):
            with self.subTest(source=source, model=model, provider=provider):
                args = ('materialize', '--profile', source, '--user-override', '--override-provider',
                        f'{provider}/{model}', '--capabilities', str(caps))
                cap = dict(provider=provider, models=[dict(id=model, thinkingOptions=tiers)])
                settings = self._with_caps(caps, cap, args)['settings']
                if expected is None:
                    self.assertNotIn('thinkingOptionId', settings)
                else:
                    self.assertEqual(settings['thinkingOptionId'], expected)
                self.call(*args, '--override-thinking', 'ultra', error='UNSUPPORTED_HOST_CAPABILITY')

    def test_edit3_f3_all_notified_milestones_are_deduplicated_per_job(self):
        for milestone, expected in [('first', True), ('second', True), ('first', False)]:
            r = self.call('monitor-check', '--job-id', 'job', '--state', 'running', '--milestone', milestone)
            self.assertEqual(r['shouldWakeLead'], expected)
            self.assertEqual('eventId' in r, expected)
        self.assertEqual(len((self.ledger / 'heartbeat.log').read_text().splitlines()), 3)
        state = json.loads((self.ledger / 'monitor_last_state.json').read_text())
        self.assertEqual(set(state['job']['notifiedMilestones']), {'first', 'second'})
        self.assertTrue(self.call('monitor-check', '--job-id', 'other', '--state', 'running', '--milestone', 'first')['shouldWakeLead'])
        for terminal in ('failed', 'unknown', 'completed'):
            self.assertTrue(self.call('monitor-check', '--job-id', 'job', '--state', terminal)['shouldWakeLead'])
            self.assertFalse(self.call('monitor-check', '--job-id', 'job', '--state', terminal)['shouldWakeLead'])
            self.call('monitor-check', '--job-id', 'job', '--state', 'running')
            self.assertFalse(self.call('monitor-check', '--job-id', 'job', '--state', terminal, '--milestone', 'first')['shouldWakeLead'])
        self.assertTrue(self.call('monitor-check', '--job-id', 'job', '--state', 'running', '--milestone', 'third')['shouldWakeLead'])

    def test_edit3_f3_existing_monitor_last_notification_is_preserved(self):
        self.ledger.mkdir()
        event = dict(jobId='job', state='failed', milestone='first')
        (self.ledger / 'monitor_last_state.json').write_text(json.dumps({'job': dict(
            state='failed', milestone='first', notified=json.dumps(event, sort_keys=True))}))
        self.assertFalse(self.call('monitor-check', '--job-id', 'job', '--state', 'failed')['shouldWakeLead'])
        self.assertFalse(self.call('monitor-check', '--job-id', 'job', '--state', 'running', '--milestone', 'first')['shouldWakeLead'])
        self.assertTrue(self.call('monitor-check', '--job-id', 'job', '--state', 'running', '--milestone', 'second')['shouldWakeLead'])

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
