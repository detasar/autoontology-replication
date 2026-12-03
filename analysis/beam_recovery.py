"""Append-only BEAM judging recovery: offline plan/assemble; explicit live execution."""
import argparse
from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import time

from aobench.artifacts import Journal, digest, encoded, read_json, read_lines, unique, write_new
from aobench.memory_data import load_projection, ABILITIES
from aobench import memory_judge as judge
from aobench.memory import code_hash
from aobench.scoring import prediction_snapshot

ARMS = ('raw', 'ontology')
FAILURES = {'transport_error', 'parse_error', 'deadline', 'infrastructure_error'}
CODES = {'credit_balance_exhausted', 'insufficient_quota', 'rate_limit_exceeded',
         'billing_hard_limit_reached', 'account_deactivated'}


def require(condition):
    if not condition:
        raise ValueError('invalid recovery evidence')


def sha(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def credit(value):
    require(type(value) in (int, float) and math.isfinite(value) and value in (0, .5, 1))
    return value


def seconds(value):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0)
    return value


def optional_hash(path):
    return digest(path) if path.exists() else None


def disjoint(output, *inputs):
    target = Path(output).resolve()
    for source in inputs:
        source = Path(source).resolve()
        require(not target.is_relative_to(source) and not source.is_relative_to(target))


def frozen(cohort, phase):
    """Validate projections and all assigned original atoms without opening a writer."""
    cohort, phase = Path(cohort), Path(phase)
    cohort_hash = digest(cohort/'cohort.json')
    meta, queries = load_projection(cohort, 'queries')
    gold_meta, rows = load_projection(cohort, 'gold')
    require(meta == gold_meta and meta['dataset'] == 'beam')
    gold = unique(rows)
    jobs = {}
    for q in queries:
        g = gold[q['id']]
        require(g['scope'] == q['scope'] and g['category'] in ABILITIES)
        require(isinstance(g['rubric'], list) and g['rubric'])
        for i, nugget in enumerate(g['rubric']):
            jobs[f'{q["id"]}:n{i:03d}'] = (q, g, nugget)
    originals, sources, eligible, counts = {}, {}, {}, {}
    answer_identity = judge_identity = None
    instrument = code_hash()
    for arm in ARMS:
        am, answers, ah = prediction_snapshot(phase/('a-'+arm))
        jm, atoms, jh = prediction_snapshot(phase/('j-'+arm))
        require(am.get('operation') == 'answer' and am.get('arm') == arm)
        require(am.get('dataset') == jm.get('dataset') == 'beam')
        require(am.get('cohort_sha256') == jm.get('cohort_sha256') == cohort_hash)
        require(am.get('ids') == meta['ids'] and jm.get('ids') == list(jobs))
        require(jm.get('operation') == 'judge' and jm.get('answer_snapshot') == ah)
        require(jm.get('arm', arm) == arm)
        require(am.get('instrument_sha256') == jm.get('instrument_sha256') == instrument)
        ai = {k: v for k, v in am.items() if k != 'arm'}
        ji = {k: v for k, v in jm.items() if k not in {'arm', 'answer_snapshot'}}
        if answer_identity is not None:
            require(ai == answer_identity and ji == judge_identity)
        answer_identity, judge_identity = ai, ji
        require(jm.get('judge_model') == judge.BEAM_MODEL and
                jm.get('reference_revision') == judge.EVAL_REV and jm.get('reference_sha256') is None)
        require(set(atoms) == set(jobs))
        for answer in answers.values():
            require(answer['status'] in FAILURES | {'ok', 'started'})
            if answer['status'] == 'ok':
                require(isinstance(answer.get('answer'), str))
        eligible[arm] = []
        for key, (q, _, _) in jobs.items():
            row = atoms[key]
            require(row['status'] in FAILURES | {'ok'})
            seconds(row['seconds'])
            answer = answers.get(q['id'], {})
            generated = answer.get('status') == 'ok' and bool(answer['answer'].strip())
            if row['status'] == 'ok':
                if row.get('grade') is None:
                    require(not generated and row.get('generation_status') == answer.get('status', 'missing'))
                else:
                    require(generated)
                    credit(row['grade'])
            elif row['status'] == 'transport_error' and generated:
                eligible[arm].append({'arm': arm, 'atom': key, 'question': q['id']})
        receipts = phase/('j-'+arm)/'receipts.jsonl'
        receipt_rows = read_lines(receipts) if receipts.exists() else None
        sources[arm] = {'answer': ah, 'judge': jh, 'receipts_sha256': optional_hash(receipts)}
        counts[arm] = {'eligible': len(eligible[arm]),
                       'original_statuses': dict(sorted(Counter(r['status'] for r in atoms.values()).items())),
                       'historical_unknown_cost_receipts': None if receipt_rows is None else sum(
                           r.get('status') == 'unknown_cost' for r in receipt_rows),
                       'historical_started_receipts': None if receipt_rows is None else sum(
                           r.get('status') == 'started' for r in receipt_rows)}
        originals[arm] = (jm, atoms, answers)
    # Interleave the frozen manifest order, never sort by observed credit.
    queue = []
    for i in range(max(map(len, eligible.values()), default=0)):
        for arm in ARMS:
            if i < len(eligible[arm]):
                queue.append(eligible[arm][i])
    plan = {'version': 1, 'operation': 'beam_recovery', 'cohort_sha256': cohort_hash,
            'sources': sources, 'queue': queue, 'counts': counts,
            'historical_receipt_atom_linkage': 'unavailable',
            'judge_model': judge.BEAM_MODEL, 'reference_revision': judge.EVAL_REV}
    require(digest(cohort/'cohort.json') == cohort_hash)
    for arm in ARMS:
        require(prediction_snapshot(phase/('a-'+arm))[2] == sources[arm]['answer'])
        require(prediction_snapshot(phase/('j-'+arm))[2] == sources[arm]['judge'])
        require(optional_hash(phase/('j-'+arm)/'receipts.jsonl') == sources[arm]['receipts_sha256'])
    return plan, originals, jobs


def checked_plan(cohort, phase, plan_path, expected):
    plan, originals, jobs = frozen(cohort, phase)
    require(read_json(plan_path) == plan and sha(plan) == expected and digest(plan_path) == expected)
    return plan, originals, jobs


def child_manifest(plan):
    return {'version': 1, 'operation': 'beam_recovery', 'plan_sha256': sha(plan),
            'ids': [entry['arm']+'/'+entry['atom'] for entry in plan['queue']], 'workers': 1}


def child_snapshot(root, plan):
    manifest, latest, hashes = prediction_snapshot(root)
    require(manifest == child_manifest(plan))
    assignment = {e['arm']+'/'+e['atom']: e for e in plan['queue']}
    for key, row in latest.items():
        require(row['status'] in FAILURES | {'started', 'ok', 'stopped'})
        if row['status'] != 'started':
            require(row.get('arm') == assignment[key]['arm'] and row.get('atom') == assignment[key]['atom'])
            seconds(row['seconds'])
        if row['status'] == 'ok':
            credit(row.get('grade'))
    return latest, hashes


def provider_status(exc):
    """Inspect structured allowlisted metadata only; never stringify exceptions."""
    status, code = None, None
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        candidate = getattr(exc, 'status_code', None)
        if type(candidate) is int and candidate in {400, 401, 402, 403, 408, 409, 429, 500, 502, 503, 504}:
            status = candidate
        candidate = getattr(exc, 'code', None)
        if isinstance(candidate, str) and candidate in CODES:
            code = candidate
        exc = exc.__cause__ or exc.__context__
    return {'http_status': status, 'provider_code': code}


class Stopped(RuntimeError):
    pass


def refused(row):
    return (row.get('status') == 'transport_error' and type(row.get('call_count')) is int and row['call_count'] == 1
            and row.get('http_status') == 429 and row.get('provider_code') in CODES)


def unsent(row):
    return (row.get('status') == 'stopped' and type(row.get('call_count')) is int
            and row['call_count'] == 0)


def progress(latest, plan):
    successes = sum(r['status'] == 'ok' for r in latest.values())
    held = Counter(r['status'] for r in latest.values()
                   if r['status'] != 'ok' and not unsent(r))
    return {'planned': len(plan['queue']), 'accepted': successes,
            'untouched': len(plan['queue'])-len(latest),
            'known_unsent': sum(unsent(r) for r in latest.values()),
            'held': sum(held.values()), 'held_statuses': dict(sorted(held.items()))}


def live(cohort, phase, plan_path, expected, output, *, max_calls, interval,
         stop_file, resume=False, retry_refused=False, eval_root=None,
         clock=time.monotonic, sleep=time.sleep):
    require(type(max_calls) is int and 1 <= max_calls <= 1000)
    require(type(interval) in (int, float) and math.isfinite(interval) and 1 <= interval <= 3600)
    require(not retry_refused or resume)
    disjoint(output, phase, cohort, plan_path)
    plan, originals, jobs = checked_plan(cohort, phase, plan_path, expected)
    output, stop_file = Path(output), Path(stop_file)
    if stop_file.exists():
        return {'status': 'STOPPED', 'calls': 0}
    if resume:
        child_snapshot(output, plan)
    else:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
    output.chmod(0o700)
    calls, last = 0, clock()
    with Journal(output, child_manifest(plan), resume=resume) as journal:
        # Reconcile the entire durable history under the writer lock, before a
        # factory or pending job can turn lost evidence into a repeated send.
        receipt_evidence(output, plan)
        pending = [e for e in plan['queue']
                   if (r := journal.latest.get(e['arm']+'/'+e['atom'])) is None
                   or unsent(r) or (retry_refused and refused(r))]
        def result(status):
            return {'status': status, 'calls': calls, **progress(journal.latest, plan)}
        if not pending:
            return result('RECOVERY_COMPLETE' if all(r['status'] == 'ok' for r in journal.latest.values())
                          and len(journal.latest) == len(plan['queue']) else 'PARTIAL')
        # No durable atom start exists if reference/client/key initialization fails.
        beam = judge.beam_reference(eval_root)
        from aobench.runtime import Receipts
        receipts = Receipts(output/'receipts.jsonl')
        active = {}
        class BoundReceipts:
            def emit(self, kind, started, **fields):
                require(kind == 'judge' and active)
                cid = fields.get('call_id')
                require(isinstance(cid, str) and bool(cid))
                if fields.get('status', 'ok') == 'started':
                    require(active.get('call_id') is None)
                    active['call_id'] = cid
                require(active.get('call_id') == cid)
                receipts.emit(kind, started, arm=active['arm'], atom=active['atom'], **fields)
        atom_ask = judge.make_ask('beam', BoundReceipts(), workers=1)
        for entry in pending:
            if calls >= max_calls or stop_file.exists():
                break
            delay = interval - (clock()-last)
            if delay > 0:
                sleep(delay)
            if stop_file.exists():
                break
            key = entry['arm']+'/'+entry['atom']
            active.clear()
            active.update(entry)
            # Only this preselected safe prior state may transition via explicit_retry.
            journal.retry_failed = key in journal.latest
            require(journal.claim(key))
            started, atom_calls = clock(), 0
            def guarded_ask(prompt, *, system=None):
                nonlocal calls, atom_calls, last
                if stop_file.exists() or atom_calls or calls >= max_calls:
                    raise Stopped()
                atom_calls += 1
                calls += 1
                last = clock()
                return atom_ask(prompt, system=system)
            q, g, nugget = jobs[entry['atom']]
            answer = originals[entry['arm']][2][q['id']]['answer']
            try:
                value = credit(judge.grade_atom('beam', q, g, answer, nugget, guarded_ask, beam))
                require(atom_calls == 1)
                row = {'status': 'ok', 'grade': value}
            except Exception as exc:
                status = ('stopped' if isinstance(exc, Stopped) and atom_calls == 0 else
                          'parse_error' if isinstance(exc, (judge.ParseError, ValueError)) else
                          'deadline' if isinstance(exc, (judge.DeadlineError, TimeoutError)) else
                          'transport_error' if isinstance(exc, judge.JudgeTransport) else 'infrastructure_error')
                row = {'status': status, **provider_status(exc)}
            journal.append({'id': key, 'arm': entry['arm'], 'atom': entry['atom'],
                            'call_count': atom_calls, 'receipt_call_id': active.get('call_id'),
                            'seconds': max(0, clock()-started), **row})
            receipt_evidence(output, plan)
            if row['status'] != 'ok':
                return {**result('STOPPED'), **{k: row[k] for k in ('http_status', 'provider_code')}}
        complete = len(journal.latest) == len(plan['queue']) and all(
            r['status'] == 'ok' for r in journal.latest.values())
        return result('RECOVERY_COMPLETE' if complete else 'PARTIAL')


def receipt_evidence(root, plan):
    """Shared private reconciliation; caller freezes evidence or owns writer lock.

    A latest crash-held start may have no receipt, a lone start, or a complete
    pair. It is never replayable. Claimed native terminal requests require the
    complete pair in the pinned transport's outcome order.
    """
    import json
    root = Path(root)
    path = root/'receipts.jsonl'
    blob = path.read_bytes() if path.exists() else b''
    event_path = root/'events.jsonl'
    event_blob = event_path.read_bytes() if event_path.exists() else b''
    require(not blob or blob.endswith(b'\n'))
    require(not event_blob or event_blob.endswith(b'\n'))
    rows = [json.loads(line) for line in blob.splitlines()]
    events = [json.loads(line) for line in event_blob.splitlines()]
    assignment = set(child_manifest(plan)['ids'])
    pairs, provider_ids = {}, set()
    for row in rows:
        require(row.get('kind') == 'judge' and row.get('model') == judge.BEAM_MODEL)
        key = row.get('arm', '')+'/'+row.get('atom', '')
        require(key in assignment)
        cid = row.get('call_id')
        require(isinstance(cid, str) and bool(cid.strip()))
        group = pairs.setdefault(cid, [])
        # Native transport is serial: a pair is contiguous in the ledger.
        require(next(reversed(pairs)) == cid)
        require(len(group) < 2 and (not group or
                (group[0]['arm'], group[0]['atom']) == (row['arm'], row['atom'])))
        if not group:
            require(row.get('status') == 'started')
        else:
            require(row.get('status') in {'ok', 'unknown_cost'})
            if row['status'] == 'ok':
                pid, tokens = row.get('provider_id'), row.get('tokens')
                require(isinstance(pid, str) and bool(pid.strip()) and pid not in provider_ids)
                require(isinstance(tokens, dict))
                for field in ('input_tokens', 'output_tokens', 'total_tokens'):
                    require(field in tokens and (tokens[field] is None or
                            (type(tokens[field]) is int and tokens[field] >= 0)))
                provider_ids.add(pid)
        group.append(row)
    attempts, latest = [], {}
    for event in events:
        key = event['id']
        require(key in assignment)
        previous = latest.get(key)
        if event['status'] == 'started':
            require(previous is None or (event.get('explicit_retry') is True and
                    previous['terminal'] is not None and
                    (unsent(previous['terminal']) or refused(previous['terminal']))))
            attempt = {'key': key, 'terminal': None}
            attempts.append(attempt)
            latest[key] = attempt
        else:
            require(previous is not None and previous['terminal'] is None)
            require(event['status'] in FAILURES | {'ok', 'stopped'})
            require(event.get('arm', '')+'/'+event.get('atom', '') == key)
            seconds(event.get('seconds'))
            count = event.get('call_count')
            require(count is None or (type(count) is int and count in (0, 1)))
            if event['status'] == 'ok':
                credit(event.get('grade'))
            previous['terminal'] = event
    groups = list(pairs.items())
    index = 0
    reconciled = Counter()
    for attempt in attempts:
        event = attempt['terminal']
        if (event is not None and event['status'] in {'transport_error', 'deadline'}
                and (event.get('call_count') == 1 or event.get('receipt_call_id') is not None)):
            # Native make_ask writes unknown_cost before raising either error.
            # A terminal request cannot be treated like an open crash-held claim.
            require(type(event.get('call_count')) is int and event['call_count'] == 1)
            require(event.get('receipt_call_id') is not None)
        if event is not None and event.get('call_count') == 0:
            require(event['status'] != 'ok' and event.get('receipt_call_id') is None)
            continue
        if event is not None and event.get('receipt_call_id') is None:
            # A local pre-send failure may never reach the native receipt emitter.
            require(event['status'] in FAILURES and not refused(event))
            require(event.get('call_count') in (None, 1))
            continue
        if event is None:
            # A claim fsync can precede the transport receipt, including a crash
            # before send. Keep it held even when no receipt was emitted.
            if index == len(groups):
                continue
            cid, pair = groups[index]
            if pair[0]['arm']+'/'+pair[0]['atom'] != attempt['key']:
                continue
            reconciled['held_started'] += 1
        else:
            require(event.get('call_count') in (None, 1))
            require(index < len(groups))
            cid, pair = groups[index]
            require(cid == event['receipt_call_id'])
            require(pair[0]['arm']+'/'+pair[0]['atom'] == attempt['key'])
            if event['status'] == 'ok':
                require(type(event.get('call_count')) is int and event['call_count'] == 1)
                require(len(pair) == 2 and pair[1]['status'] == 'ok')
                reconciled['accepted'] += 1
            elif refused(event):
                require(len(pair) == 2 and pair[1]['status'] == 'unknown_cost')
                reconciled['definite_refusal_with_unknown_cost_receipt'] += 1
            else:
                if event['status'] in {'transport_error', 'deadline'}:
                    require(len(pair) == 2 and pair[1]['status'] == 'unknown_cost')
                elif event['status'] == 'parse_error':
                    # Native response receipt precedes parsing, including failure.
                    require(type(event.get('call_count')) is int and event['call_count'] == 1)
                    require(len(pair) == 2 and pair[1]['status'] == 'ok')
                reconciled['held_uncertain'] += 1
        index += 1
    require(index == len(groups))
    return (hashlib.sha256(blob).hexdigest() if path.exists() else None), dict(reconciled)


def assemble(cohort, phase, plan_path, expected, recovery, output):
    disjoint(output, cohort, phase, plan_path, recovery)
    plan, originals, _ = checked_plan(cohort, phase, plan_path, expected)
    latest, recovery_hash = child_snapshot(recovery, plan)
    require(set(latest) == set(child_manifest(plan)['ids']))
    require(all(row['status'] == 'ok' for row in latest.values()))
    receipt_hash, receipt_counts = receipt_evidence(recovery, plan)
    # Collect exact original bytes, rechecking their hashes before publication.
    blobs = {}
    for arm in ARMS:
        root = Path(phase)/('j-'+arm)
        manifest = (root/'manifest.json').read_bytes()
        events = (root/'events.jsonl').read_bytes()
        require(hashlib.sha256(manifest).hexdigest() == plan['sources'][arm]['judge']['run_manifest_sha256'])
        require(hashlib.sha256(events).hexdigest() == plan['sources'][arm]['judge']['predictions_sha256'])
        for entry in plan['queue']:
            if entry['arm'] == arm:
                row = latest[arm+'/'+entry['atom']]
                events += encoded({'id': entry['atom'], 'status': 'started', 'explicit_retry': True,
                                   'recovery_plan_sha256': expected})
                events += encoded({'id': entry['atom'], 'status': 'ok', 'grade': row['grade'],
                                   'seconds': row['seconds'], 'recovery_plan_sha256': expected})
        blobs[arm] = manifest, events
    require(child_snapshot(recovery, plan)[1] == recovery_hash)
    require(optional_hash(Path(recovery)/'receipts.jsonl') == receipt_hash)
    checked_plan(cohort, phase, plan_path, expected)
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    effective = {}
    for arm in ARMS:
        root = output/('j-'+arm)
        root.mkdir(mode=0o700)
        for name, blob in zip(('manifest.json', 'events.jsonl'), blobs[arm]):
            with (root/name).open('xb') as stream:
                stream.write(blob)
                stream.flush()
                os.fsync(stream.fileno())
        jm, rows, hashes = prediction_snapshot(root)
        require(jm == originals[arm][0] and all(r['status'] != 'started' for r in rows.values()))
        effective[arm] = hashes
    write_new(output/'provenance.json', {'plan': plan, 'plan_sha256': expected,
              'recovery_snapshot': recovery_hash, 'recovery_receipts_sha256': receipt_hash,
              'recovery_receipt_counts': receipt_counts,
              'effective': effective, 'status': 'RECOVERY_ASSEMBLED',
              'fully_rated': all(r['status'] == 'ok' and r.get('grade') is not None
                                for arm in ARMS for r in prediction_snapshot(output/('j-'+arm))[1].values())})
    return {'status': 'RECOVERY_ASSEMBLED', 'recovered': len(latest), 'effective': effective}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('plan', 'live', 'assemble'):
        p = sub.add_parser(name)
        for arg in ('cohort', 'phase-run', 'output'):
            p.add_argument('--'+arg, type=Path, required=True)
        if name != 'plan':
            p.add_argument('--plan', type=Path, required=True)
            p.add_argument('--plan-sha256', required=True)
        if name == 'live':
            p.add_argument('--max-calls', type=int, required=True)
            p.add_argument('--interval', type=float, required=True)
            p.add_argument('--stop-file', type=Path, required=True)
            p.add_argument('--resume', action='store_true')
            p.add_argument('--retry-refused', action='store_true')
            p.add_argument('--eval-root', type=Path)
        if name == 'assemble':
            p.add_argument('--recovery', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'plan':
            disjoint(args.output, args.cohort, args.phase_run)
            plan, _, _ = frozen(args.cohort, args.phase_run)
            write_new(args.output, plan)
            result = {'status': 'PLANNED', 'plan_sha256': sha(plan), 'candidates': len(plan['queue']),
                      'counts': plan['counts']}
        elif args.command == 'live':
            result = live(args.cohort, args.phase_run, args.plan, args.plan_sha256, args.output,
                          max_calls=args.max_calls, interval=args.interval, stop_file=args.stop_file,
                          resume=args.resume, retry_refused=args.retry_refused, eval_root=args.eval_root)
        else:
            result = assemble(args.cohort, args.phase_run, args.plan, args.plan_sha256,
                              args.recovery, args.output)
        print(encoded(result).decode().strip())
        return 0 if result['status'] not in {'STOPPED', 'PARTIAL'} else 2
    except Exception:
        print('{"status":"error","reason":"invalid_or_unavailable_recovery_evidence"}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
