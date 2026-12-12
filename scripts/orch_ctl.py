#!/usr/bin/env python3
"""Deterministic local orchestration gates; CLI and importable execute(Namespace)."""
import argparse
import copy
import errno
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
HIGH_COST_TIERS = ('max', 'ultra', 'persistent')
CONTROL_PREFIXES = ('kit_orchestrator_', 'kit_agy_orchestrator_')


class GateError(Exception):
    def __init__(self, code, **details):
        self.result = dict(ok=False, error=code, **details)
        super().__init__(code)


def read_json(path):
    return json.loads(Path(path).read_text())


LEDGER_FILES = ('receipts.jsonl', 'frozen_candidates.jsonl', 'state.json',
                'monitor_last_state.json', 'heartbeat.log', '.orch.lock')


def safe_ledger_path(path):
    # Check lexical ancestors before any mkdir/open; resolving first would hide
    # a supplied directory link (including a link followed by "..").
    path = Path(path).absolute()
    for component in (*reversed(path.parents), path):
        if component.is_symlink():
            raise GateError('UNSAFE_LEDGER_PATH')
    return path


def ledger_fd(path, flags):
    path = safe_ledger_path(path)
    try:
        return os.open(path, flags | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise GateError('UNSAFE_LEDGER_PATH') from exc
        raise


def ledger_text(path):
    with os.fdopen(ledger_fd(path, os.O_RDONLY)) as stream:
        return stream.read()


def rows(path):
    safe_ledger_path(path)
    try:
        text = ledger_text(path)
    except FileNotFoundError:
        return []
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def secure_write(path, value):
    path = safe_ledger_path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as out:
            os.fchmod(out.fileno(), 0o600)
            json.dump(value, out, ensure_ascii=False)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
        safe_ledger_path(path)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def append(path, value):
    fd = ledger_fd(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    with os.fdopen(fd, 'a') as out:
        os.fchmod(out.fileno(), 0o600)
        out.write(json.dumps(value, ensure_ascii=False) + '\n')
        out.flush()
        os.fsync(out.fileno())


@contextmanager
def locked(directory):
    safe_ledger_path(directory)
    # Reject every known ledger link before even creating the lock. A command
    # must not silently ignore a poisoned file just because it won't read it.
    for name in LEDGER_FILES:
        safe_ledger_path(directory / name)
    directory.mkdir(parents=True, exist_ok=True)
    fd = ledger_fd(directory / '.orch.lock', os.O_CREAT | os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def git(directory, *args):
    return subprocess.check_output(['git', '-C', str(directory), *args], text=True).strip()


def declared_thinking_ids(model):
    """None means the snapshot omitted tier metadata; an empty set means no tiers."""
    if not isinstance(model, dict):
        return None
    for key in ('thinkingOptionIds', 'thinkingOptions'):
        if key in model:
            values = model[key]
            if isinstance(values, str):
                parts = (part.strip() for part in values.split(','))
                return {part for part in parts if part and part.lower() != 'none'}
            return {item['id'] if isinstance(item, dict) else item for item in values}
    return None


def target_template(templates, source, provider, model):
    """Match within the source authority level, independent of template order."""
    control = source['id'].startswith(CONTROL_PREFIXES)
    sandbox = source.get('options', {}).get('sandbox_mode')

    def preference(t):
        target_sandbox = t.get('options', {}).get('sandbox_mode')
        general = t['id'].startswith(('kit_developer_', 'kit_worker_'))
        return (target_sandbox != sandbox, target_sandbox is not None, not general, t['id'])

    matches = (t for t in templates if (t['provider'], t['model']) == (provider, model)
               and t['id'].startswith(CONTROL_PREFIXES) == control)
    return min(matches, key=preference, default={})


def materialize(a):
    templates = read_json(a.templates)
    p = copy.deepcopy(next((p for p in templates if p['id'] == a.profile), None))
    if p is None:
        raise GateError('PROFILE_NOT_FOUND')
    provider, model = p['provider'], p['model']
    if a.override_provider is not None:
        parts = a.override_provider.split('/')
        if len(parts) != 2 or not all(part.strip() for part in parts):
            raise GateError('INVALID_PROVIDER_FORMAT')
        provider, model = parts
    crossed_provider = provider != p['provider']
    changed_model = (provider, model) != (p['provider'], p['model'])
    # A template's own tier is approved only for that exact profile and model.
    if not a.user_override and (changed_model or a.override_thinking in HIGH_COST_TIERS):
        raise GateError('UNAPPROVED_TIER_ESCALATION')
    target = target_template(templates, p, provider, model) if changed_model else p
    thinking = a.override_thinking or (target or p).get('thinkingOptionId')
    # Within a provider retain the role's sandbox, including read-only planners.
    defaults = target if crossed_provider else p
    options = json.loads(a.raw_options) if a.raw_options is not None else defaults.get('options')
    if options is not None and not isinstance(options, dict):
        raise GateError('INVALID_OPTIONS')
    if provider == 'codex' and options is not None and 'multi_agent_v2' in options:
        raise GateError('CODEX_OPTIONS_FLATTENED')
    # A known target template owns its mode; an unknown cross-provider model
    # may only retain the source mode when the supplied host supports it.
    expected_mode = defaults.get('modeId')
    mode = expected_mode
    if a.capabilities:
        caps = read_json(a.capabilities)
        if caps.get('daemonReachable') is False or caps.get('error'):
            raise GateError('UNSUPPORTED_HOST_CAPABILITY')
        cap = next((c for c in caps['providers'] if c['provider'] == provider), None)
        if (cap is None or cap.get('enabled') is False or cap.get('error')
                or ('status' in cap and cap['status'] not in ('ready', 'available'))):
            raise GateError('UNSUPPORTED_HOST_CAPABILITY')
        if 'modes' in cap:
            modes = {m['id'] if isinstance(m, dict) else m for m in cap['modes']}
            if not modes:
                mode = None
            elif expected_mode and expected_mode not in modes:
                raise GateError('UNSUPPORTED_HOST_CAPABILITY')
            elif crossed_provider and not target:
                mode = p.get('modeId') if p.get('modeId') in modes else None
        if 'models' in cap:
            host_model = next((m for m in cap['models'] if
                               (m['id'] if isinstance(m, dict) else m) == model), None)
            if host_model is None:
                raise GateError('UNSUPPORTED_HOST_CAPABILITY')
            tiers = declared_thinking_ids(host_model)
            if tiers is not None:
                # An untemplated target with no tiers has no default to inherit.
                if not tiers and not target and a.override_thinking is None:
                    thinking = None
                if thinking not in (tiers or {None}):
                    raise GateError('UNSUPPORTED_HOST_CAPABILITY')
    sandbox = (options or {}).get('sandbox_mode')
    if a.task_access == 'readonly' and (mode == 'full-access' or sandbox == 'danger-full-access' or
                                          (sandbox != 'read-only' and not a.isolated_workdir)):
        raise GateError('READONLY_FULL_ACCESS_FORBIDDEN')
    settings = {k: v for k, v in [('modeId', mode), ('thinkingOptionId', thinking),
                                  ('systemPrompt', p.get('systemPrompt'))] if v}
    if options is not None:
        settings['features'] = copy.deepcopy(options)
    result = dict(provider=f'{provider}/{model}', notifyOnFinish=True, settings=settings)
    if a.user_override:
        result['contractParity'] = dict(inheritLanguage=True, inheritSafetySandbox=True, inheritVerificationGates=True)
    return result


def failure_budget(receipts):
    """Count independent failed candidates, not defect labels or receipt volume."""
    independent = [r for r in receipts if not r['superseded'] and
                   r['verdict'] == 'FAIL' and r['role'] in ('validator', 'ci')]
    by_scope = {}
    for r in independent:
        by_scope.setdefault(r['scope'], set()).add(r['candidate'])
    global_count = len({r['candidate'] for r in independent})
    return max([global_count, *(len(candidates) for candidates in by_scope.values())])


def execute(a):
    if a.command == 'materialize':
        return materialize(a)
    d = Path(a.ledger)
    with locked(d):
        if a.command == 'monitor-check':
            last_path = d / 'monitor_last_state.json'
            all_jobs = json.loads(ledger_text(last_path)) if last_path.exists() else {}
            last = all_jobs.get(a.job_id, {})
            event = dict(jobId=a.job_id, state=a.state, milestone=a.milestone)
            milestones = set(last.get('notifiedMilestones', []))
            # Retain the last milestone when opening an older-format ledger.
            if last.get('milestone') and last.get('notified'):
                milestones.add(last['milestone'])
            states = set(last.get('notifiedStates', []))
            if last.get('notified'):
                prior = json.loads(last['notified'])
                if prior.get('state') in ('failed', 'unknown', 'completed'):
                    states.add(prior['state'])
            new_milestone = bool(a.milestone and a.milestone not in milestones)
            new_state = a.state in ('failed', 'unknown', 'completed') and a.state not in states
            wake = new_milestone or new_state
            append(d / 'heartbeat.log', dict(timestamp=datetime.now(timezone.utc).isoformat(), **event, summary=a.summary))
            if new_milestone:
                milestones.add(a.milestone)
            if new_state:
                states.add(a.state)
            all_jobs[a.job_id] = dict(state=a.state, milestone=a.milestone or last.get('milestone'),
                                       notifiedMilestones=sorted(milestones), notifiedStates=sorted(states))
            secure_write(last_path, all_jobs)
            return dict(ok=True, shouldWakeLead=wake, event=event if wake else None,
                        **({'eventId': uuid.uuid4().hex} if wake else {}))
        frozen = [r for r in rows(d / 'frozen_candidates.jsonl') if r['plan_rev'] == a.plan_rev]
        latest = frozen[-1] if frozen else None
        receipts = [r for r in rows(d / 'receipts.jsonl') if r['plan_rev'] == a.plan_rev]
        if a.command == 'freeze':
            if a.checkout:
                if git(a.checkout, 'status', '--porcelain', '-uall'):
                    raise GateError('DIRTY_CHECKOUT_REFUSED')
                record = dict(candidate_sha=git(a.checkout, 'rev-parse', 'HEAD'), checkout=str(Path(a.checkout).resolve()))
                candidate = record['candidate_sha']
            else:
                artifacts = {str(Path(p).resolve()): hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in a.artifact}
                candidate = next(iter(artifacts.values())) if len(artifacts) == 1 else hashlib.sha256(json.dumps(artifacts, sort_keys=True).encode()).hexdigest()
                record = dict(artifacts=artifacts)
            record.update(plan_rev=a.plan_rev, candidate=candidate, matrix=read_json(a.matrix) if a.matrix and a.matrix.endswith('.json') else (Path(a.matrix).read_text() if a.matrix else None))
            if failure_budget(receipts) >= 3 and candidate not in {r['candidate'] for r in frozen}:
                raise GateError('LOCKED_REPLAN_REQUIRED')
            append(d / 'frozen_candidates.jsonl', record)
            return dict(ok=True, **record)
        if a.command == 'record-verdict':
            existing = next((r for r in rows(d / 'receipts.jsonl') if r['receipt_id'] == a.receipt_id), None)
            if existing:
                if existing['superseded']:
                    raise GateError('STALE_CANDIDATE_RECEIPT', receipt=existing)
                return dict(ok=True, receipt=existing)
            if a.verdict == 'PASS' and a.role not in ('validator', 'ci'):
                raise GateError('AUTHOR_CANNOT_SELF_CERTIFY')
            stale = latest is None or a.candidate != latest['candidate']
            r = dict(plan_rev=a.plan_rev, candidate=a.candidate, role=a.role, producer_id=a.producer_id,
                     verdict=a.verdict, scope=a.scope, receipt_id=a.receipt_id, evidence=a.evidence,
                     is_diagnosis=a.is_diagnosis, superseded=stale)
            if failure_budget(receipts) >= 3 and a.candidate not in {f['candidate'] for f in frozen[:-1]}:
                raise GateError('LOCKED_REPLAN_REQUIRED')
            if stale:
                append(d / 'receipts.jsonl', r)
                raise GateError('STALE_CANDIDATE_RECEIPT', receipt=r)
            failed_count = failure_budget(receipts)
            if failed_count >= 3:
                raise GateError('LOCKED_REPLAN_REQUIRED')
            diagnosis_candidates = {receipt['candidate'] for receipt in receipts
                                    if not receipt['superseded'] and receipt['is_diagnosis']}
            admitted_diagnosis = a.candidate in diagnosis_candidates
            if a.is_diagnosis and diagnosis_candidates and not admitted_diagnosis:
                raise GateError('ORDINARY_REPAIR_EXHAUSTED')
            if failed_count >= 2 and not (a.is_diagnosis or admitted_diagnosis):
                raise GateError('ORDINARY_REPAIR_EXHAUSTED')
            r['is_diagnosis'] = a.is_diagnosis or admitted_diagnosis
            append(d / 'receipts.jsonl', r)
            return dict(ok=True, receipt=r)
        candidate = a.candidate or (latest['candidate'] if latest else None)
        active = [r for r in receipts if r['candidate'] == candidate and not r['superseded']]
        gate = 'pending'
        maximum = failure_budget(receipts)
        if active:
            by_scope = {}
            for r in active:
                previous = by_scope.get(r['scope'])
                # Author progress cannot erase an independent failure or pass.
                if previous and previous['role'] in ('validator', 'ci') and r['role'] not in ('validator', 'ci'):
                    continue
                by_scope[r['scope']] = r
            current = list(by_scope.values())
            if any(r['verdict'] == 'FAIL' for r in current):
                gate = 'repair_required'
            elif any(r['verdict'] == 'BLOCKED' for r in current):
                gate = 'blocked'
            elif all(r['verdict'] == 'PASS' and r['role'] in ('validator', 'ci') for r in current):
                gate = 'release_ok'
            else:
                gate = next((v for v in ('provisional_metrics_ok', 'preview_ok', 'submitted') if any(r['verdict'] == v for r in current)), 'pending')
        if maximum >= 3:
            gate = 'locked_replan_required'
        elif maximum >= 2 and gate != 'release_ok':
            gate = 'diagnosis_only'
        if maximum < 3 and (not latest or candidate != latest['candidate']):
            gate = 'pending'
        if a.checkout and latest:
            if git(a.checkout, 'status', '--porcelain', '-uall') or git(a.checkout, 'rev-parse', 'HEAD') != latest.get('candidate_sha'):
                gate = 'blocked'
        result = dict(ok=True, plan_rev=a.plan_rev, candidate=candidate, gateState=gate, releaseAllowed=gate == 'release_ok')
        secure_write(d / 'state.json', result)
        return result


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise GateError('INVALID_ARGUMENTS', detail=message)


def parser():
    p = JsonParser(description=__doc__)
    p.add_argument('--json', action='store_true')
    subs = p.add_subparsers(dest='command', required=True)
    m = subs.add_parser('materialize')
    m.add_argument('--profile', required=True)
    m.add_argument('--templates', default=str(ROOT / 'config/agent-profiles.template.json'))
    m.add_argument('--task-access', choices=['readonly', 'write'], default='write')
    for name in ('capabilities', 'raw-options', 'override-provider', 'override-thinking'):
        m.add_argument('--' + name)
    m.add_argument('--user-override', action='store_true')
    m.add_argument('--isolated-workdir', action='store_true')
    f = subs.add_parser('freeze')
    choice = f.add_mutually_exclusive_group(required=True)
    choice.add_argument('--checkout')
    choice.add_argument('--artifact', action='append')
    f.add_argument('--matrix')
    r = subs.add_parser('record-verdict')
    for name in ('candidate', 'producer-id', 'scope', 'receipt-id'):
        r.add_argument('--' + name, required=True)
    r.add_argument('--role', required=True, choices=['author', 'lead', 'validator', 'ci'])
    r.add_argument('--verdict', required=True, choices=['preview_ok', 'provisional_metrics_ok', 'submitted', 'PASS', 'FAIL', 'BLOCKED'])
    r.add_argument('--evidence')
    r.add_argument('--is-diagnosis', action='store_true')
    s = subs.add_parser('status')
    s.add_argument('--candidate')
    s.add_argument('--checkout')
    n = subs.add_parser('monitor-check')
    n.add_argument('--job-id', required=True)
    n.add_argument('--state', required=True, choices=['queued', 'running', 'completed', 'failed', 'unknown'])
    n.add_argument('--milestone')
    n.add_argument('--summary')
    for sub in (m, f, r, s, n):
        sub.add_argument('--json', action='store_true')
        if sub != m:
            sub.add_argument('--ledger', required=True)
        if sub not in (m, n):
            sub.add_argument('--plan-rev', required=True)
    return p


def main(argv=None):
    try:
        result = execute(parser().parse_args(argv))
    except GateError as exc:
        print(json.dumps(exc.result, ensure_ascii=False))
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(json.dumps(dict(ok=False, error='INVALID_INPUT', detail=str(exc)), ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
