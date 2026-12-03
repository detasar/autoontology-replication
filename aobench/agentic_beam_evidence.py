"""Offline content-sealed evidence gate and optional private grading handoff.

Python 3.12 only. No inference, source recovery writes, or source text on stdout.
The seal identifies bytes, not historical filesystem identity. Embedding proof is
ordered-attempt granularity, not a nonexistent cross-record call-ID binding.
"""
import argparse
from collections import Counter, deque
from contextlib import closing, contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import tempfile

from . import agentic_beam as runner
from . import agentic_memory as memory
from . import agentic_beam_codex as codex
from .artifacts import encoded

require = runner.require


def profile(value, kind):
    require(isinstance(value, dict), 'missing profile')
    if kind == 'decision' and value.get('route') == codex.ROUTE:
        require(all(value.get(k) == v for k, v in codex.PROFILE.items()), 'Terra profile mismatch')
        codex.verify_attestation(value.get('attestation'))
        return
    require('route' not in value, 'unrecognized route')
    model, digest = ((runner.MODEL, runner.MODEL_DIGEST) if kind == 'decision'
                     else (runner.EMBED_MODEL, runner.EMBED_DIGEST))
    require(value.get('model') == model and
            value.get('digest') in (digest, 'sha256:' + digest) and
            value.get('endpoint') == runner.local.ENDPOINT, 'profile mismatch')
    if kind == 'decision':
        require(value.get('family') == 'gpt-oss' and value.get('reasoning_effort') == 'low',
                'decision settings mismatch')


@contextmanager
def sealed_source(output):
    """Retain shared lock through validation AND ledger creation; recover only a copy."""
    root = Path(output).absolute()
    # read_regular walks all parents with O_NOFOLLOW, including for this lock.
    runner.read_regular(root / '.writer.lock')
    fd = os.open(root / '.writer.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode), 'regular lock required')
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        lock_info = os.fstat(fd)
        require((root / '.writer.lock').stat().st_ino == lock_info.st_ino, 'lock replaced')
        names = ['audit.sqlite3', 'receipts.jsonl']
        for suffix in ('-wal', '-shm'):
            require(not os.path.lexists(root / ('audit.sqlite3' + suffix)),
                    'unsupported SQLite sidecar')
        if os.path.lexists(root / 'audit.sqlite3-journal'):
            names.append('audit.sqlite3-journal')
        raw = {name: runner.read_regular(root / name) for name in names}
        require(raw['audit.sqlite3'] and raw['receipts.jsonl'], 'empty evidence')
        seal = {name: runner.sha(value) for name, value in raw.items()}

        def unchanged():
            current_names = ['audit.sqlite3', 'receipts.jsonl']
            if os.path.lexists(root / 'audit.sqlite3-journal'):
                current_names.append('audit.sqlite3-journal')
            require(current_names == names, 'source changed')
            for suffix in ('-wal', '-shm'):
                require(not os.path.lexists(root / ('audit.sqlite3' + suffix)), 'source changed')
            require(all(runner.read_regular(root / name) == value for name, value in raw.items()),
                    'source changed')
            info = (root / '.writer.lock').lstat()
            require(stat.S_ISREG(info.st_mode) and
                    (info.st_dev, info.st_ino) == (lock_info.st_dev, lock_info.st_ino),
                    'lock changed')

        with tempfile.TemporaryDirectory(prefix='beam-evidence-') as temporary:
            copy = Path(temporary)
            for name, value in raw.items():
                if name == 'receipts.jsonl':
                    continue
                target = copy / name
                target.write_bytes(value)
                target.chmod(0o600)
            # SQLite may recover a hot rollback journal in this private copy.
            with closing(sqlite3.connect(copy / 'audit.sqlite3')) as db:
                require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)],
                        'invalid audit database')
                meta = {key: runner.strict_json(value) for key, value in
                        db.execute('SELECT key,value FROM meta')}
                events = []
                for episode, index, value in db.execute(
                        'SELECT episode,idx,raw FROM events ORDER BY rowid'):
                    event = runner.strict_json(value)
                    require(isinstance(event, dict) and event.get('episode') == episode and
                            type(index) is int and index >= 0 and
                            type(event.get('index')) is int and event['index'] == index,
                            'event key mismatch')
                    events.append(event)
            yield root, meta, events, raw['receipts.jsonl'], seal, unchanged
            unchanged()
    finally:
        os.close(fd)


def receipt_stream(raw):
    require(raw.endswith(b'\n'), 'truncated receipt record')
    pairs, active, seen, offset = [], None, set(), 0
    for line in raw.splitlines(keepends=True):
        record = runner.strict_json(line)
        require(isinstance(record, dict), 'invalid receipt')
        kind, status, cid = (record.get(k) for k in ('kind', 'status', 'call_id'))
        require(kind in ('decision', 'embedding') and status in ('started', 'ok', 'failed') and
                isinstance(cid, str) and bool(cid), 'invalid receipt state')
        profile(record, kind)
        if status == 'started':
            if active is not None:
                require(active['kind'] == 'embedding',
                        'overlapping call')
                active['end'] = offset
                pairs.append(active)
                active = None
            require(cid not in seen, 'duplicate call')
            seen.add(cid)
            active = {'kind': kind, 'call_id': cid, 'start': offset, 'status': 'unacknowledged',
                      'started_receipt': record}
        else:
            require(active is not None and active['call_id'] == cid and active['kind'] == kind,
                    'unpaired receipt')
            if status == 'ok':
                require(record.get('request_status') == 'succeeded', 'unattested success')
            active.update(status=status, end=offset + len(line), receipt=record)
            pairs.append(active)
            active = None
        offset += len(line)
    if active is not None:
        active['end'] = offset
        pairs.append(active)
    return pairs, {0, len(raw), *(p[k] for p in pairs for k in ('start', 'end'))}


def sealed_reconnect_stream(raw, exit_code):
    """Recognize only complete, historically rejected reconnect envelopes.

    Remove the known diagnostics, then delegate the canonical ceremony to the
    frozen parser. Its recovered text is never an attributed decision.
    """
    require(exit_code in (0, 1) and raw.endswith(b'\n'), 'invalid reconnect terminal')
    rows = [runner.strict_json(line) for line in raw.splitlines(keepends=True)]
    require(all(isinstance(row, dict) for row in rows), 'invalid reconnect event')

    def notice(number, cause='failed'):
        return {'type': 'error', 'message':
                f'Reconnecting... {number}/5 (workspace routing discovery {cause})'}

    index = next((i for i, row in enumerate(rows)
                  if row == notice(2) or row == notice(2, 'timed out')), None)
    require(index is not None, 'missing reconnect notice')
    prefix = rows[:index]
    prior = codex.parse_stream(b''.join(encoded(row) for row in prefix), complete=False)
    require(len(prefix) == 3 and prior['thread'] is not None and
            prefix[0].get('type') == 'thread.started' and
            prefix[1].get('type') == 'item.completed' and
            prefix[1]['item'].get('type') == 'error' and
            prefix[1]['item'].get('message') == codex.STARTUP_NOTICE and
            prefix[2] == {'type': 'turn.started'},
            'reconnect outside active turn')
    fallback = None
    if exit_code == 1:
        require(rows[index:index + 4] == [notice(n) for n in range(2, 6)],
                'reconnect first retry block')
        end = index + 4
        require(end < len(rows) and set(rows[end]) == {'type', 'item'},
                'missing reconnect fallback')
        item = rows[end].get('item')
        require(rows[end]['type'] == 'item.completed' and isinstance(item, dict) and
                set(item) == {'id', 'type', 'message'} and item['type'] == 'error' and
                isinstance(item['id'], str) and re.fullmatch(r'item_\d+', item['id']) and
                item['message'] == 'Falling back from WebSockets to HTTPS transport. '
                                   'workspace routing discovery failed',
                'invalid reconnect fallback')
        fallback = item['id']
        end += 1
        require(rows[end:end + 5] == [notice(n) for n in range(1, 6)],
                'reconnect second retry block')
        end += 5
        suffix = rows[end:]
        require(len(suffix) == 2 and suffix[0] in (
                    {'type': 'error', 'message': 'workspace routing discovery failed'},
                    {'type': 'error', 'message': 'workspace routing discovery timed out'}) and
                suffix[1] == {'type': 'turn.failed',
                              'error': {'message': suffix[0]['message']}},
                'incomplete reconnect failure')
    else:
        require(rows[index] == notice(2, 'timed out'), 'invalid recovered reconnect notice')
        end = index + 1
        suffix = rows[end:]
        require(len(suffix) == 2 and suffix[0].get('type') == 'item.completed' and
                isinstance(suffix[0].get('item'), dict) and
                suffix[0]['item'].get('type') == 'agent_message' and
                suffix[1].get('type') == 'turn.completed',
                'invalid recovered reconnect suffix')
    remaining = prefix + rows[end:]
    parsed = codex.parse_stream(b''.join(encoded(row) for row in remaining),
                                complete=exit_code == 0)
    if fallback is not None:
        require(all(row.get('item', {}).get('id') != fallback for row in remaining),
                'duplicate reconnect item')
    require(parsed['failed'] if exit_code == 1 else parsed['completed'],
            'reconnect terminal mismatch')
    return dict(parsed, text=None, usage=None, completed=False)


def validate_codex_pair(pair, runtime_profile, preflight, threads, cwds):
    start = pair['started_receipt']
    require(all(encoded(start.get(k)) == encoded(runtime_profile.get(k))
                for k in (*codex.PROFILE, 'attestation')), 'Codex runtime mismatch')
    require(encoded(start.get('attestation')) == encoded(preflight['attestation']),
            'preflight identity mismatch')
    runner.digest_value(start.get('input_sha256'))
    launch = start.get('launch')
    require(isinstance(launch, dict) and set(launch) == {'argv', 'cwd_empty', 'cwd_owner'}
            and launch['cwd_empty'] is True and type(launch['cwd_owner']) is int,
            'missing launch receipt')
    argv = launch['argv']
    require(isinstance(argv, list) and len(argv) > 4 and
            all(isinstance(a, str) for a in argv) and argv[0] == preflight['path'] and
            Path(argv[3]).is_absolute() and argv == codex.arguments(argv[0], argv[3]),
            'Codex launch options mismatch')
    require(argv[3] not in cwds, 'reused controller cwd')
    cwds.add(argv[3])
    if pair['status'] == 'unacknowledged':
        return
    receipt = pair['receipt']
    require(all(encoded(receipt.get(k)) == encoded(start.get(k)) for k in
                (*codex.PROFILE, 'attestation', 'input_sha256')), 'Codex receipt identity mismatch')
    raw, stderr = (bytes.fromhex(receipt[k]) for k in ('raw_hex', 'stderr_hex'))
    require(runner.sha(raw) == receipt.get('raw_sha256') and
            runner.sha(stderr) == receipt.get('stderr_sha256'), 'Codex transcript digest mismatch')
    success = pair['status'] == 'ok'
    require(type(receipt.get('client_exit')) is int if success else
            receipt.get('client_exit') is None or type(receipt['client_exit']) is int,
            'invalid CLI exit')
    try:
        parsed = codex.parse_stream(raw, complete=success)
    except ValueError:
        if success or pair['status'] != 'failed' or receipt.get('exception_type') != 'ValueError':
            raise
        parsed = sealed_reconnect_stream(raw, receipt.get('client_exit'))
        pair['sealed_reconnect'] = True
    thread = parsed['thread']
    if thread is not None:
        require(thread not in threads, 'duplicate returned thread')
        threads.add(thread)
    if success:
        require(receipt['client_exit'] == 0 and receipt.get('finish_reason') == 'stop' and
                receipt.get('client_thread') == thread and receipt.get('usage') == parsed['usage'],
                'Codex success mismatch')
    else:
        require(not parsed['completed'], 'successful stream marked failed')
        require(isinstance(receipt.get('exception_type'), str), 'missing transport failure')
        require(not any(k in receipt for k in ('usage', 'client_thread', 'finish_reason',
                                              'request_status', 'text', 'result')),
                'attributed result on failed transport')


def validate_context_failure(event, group):
    """Prove publication overflow from the exact saved action, without an answer.

    Terminal responses are reconstructed from the received source state. Seen
    citations are known sources; for unseen citations, unknown membership cannot
    be recovered offline, so an empty unknown list remains a lower bound. For
    other operations the smallest response is a conservative witness.
    """
    action = group.get('action')
    require(group.get('transport_status') == 'ok' and
            group.get('outcome', {}).get('kind') == 'model_output' and
            action is not None and event.get('exception_type') == 'ContextError' and
            event.get('message') == 'event exceeds context capacity without a fitting page',
            'unproven context failure')
    response = {}
    if action['op'] == 'insufficient':
        response = {'status': 'insufficient'}
    elif action['op'] == 'answer':
        response = {'status': 'answered',
                    'unopened_citations': [key for key in action['citations']
                                           if key not in group['request']['opened_passages']],
                    'unknown_citations': []}
    rejected = {key: event[key] for key in ('episode', 'history', 'arm', 'index')}
    rejected.update(kind='action', action=action, response=response)
    line = json.dumps(rejected, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n'
    require(len(line) > memory.CONTEXT_CHARS, 'unsubstantiated context overflow')


def attempts(events, prefix, input_kind, output_kind, failure_kind, validation_kinds):
    groups, current = [], None
    for event in events:
        require(event['episode'] == prefix, 'mixed attempt stream')
        idx, kind = event['index'], event.get('kind')
        if kind == input_kind:
            require(idx == len(groups) * 3 and (current is None or 'outcome' in current),
                    'invalid attempt sequence')
            current = {'input': event}
            groups.append(current)
        elif kind in (output_kind, failure_kind):
            require(current is not None and idx == current['input']['index'] + 1 and
                    'outcome' not in current, 'orphan attempt outcome')
            current['outcome'] = event
        else:
            require(kind in validation_kinds and current is not None and
                    idx == current['input']['index'] + 2 and 'outcome' in current and
                    current['outcome']['kind'] == output_kind and 'validation' not in current,
                    'orphan validation event')
            current['validation'] = event
    return groups


def recursion_is_malformed(text, request):
    """Reproduce parsing recursion; nested containers cannot fit this flat schema.

    Depth is scanned without recursion, respecting JSON strings/escapes. Every
    valid action has depth <= 2 (the citations array contains only strings).
    This proof never interprets invocation failures as parsing failures.
    """
    try:
        runner.parse_action(text, request)
    except RecursionError:
        depth, quoted, escaped = 0, False, False
        for char in text:
            if quoted:
                if escaped:
                    escaped = False
                elif char == '\\':
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char in '[{':
                depth += 1
                if depth > 2:
                    return True
            elif char in ']}':
                depth -= 1
    except (ValueError, TypeError):
        pass
    return False


def validate_request(request, episode, core, expected_context):
    """Check the actual Episode.request contract without rebuilding private sources."""
    keys = {'episode', 'history', 'arm', 'question', 'context', 'actions',
            'seed_candidates', 'source_page_contract', 'opened_pages',
            'seen_passages', 'opened_passages', 'seen_nodes', 'seen_links'}
    require(isinstance(request, dict) and set(request) == keys, 'invalid request shape')
    arm = episode.rsplit(':', 1)[1]
    schema = {**memory._COMMON, **(memory._VECTOR if arm == 'vector' else memory._GRAPH)}
    require(request['episode'] == episode and request['arm'] == arm and
            isinstance(request['history'], str) and bool(request['history']) and
            isinstance(request['question'], str) and
            isinstance(request['context'], str) and bool(request['context']) and
            len(request['context']) <= memory.CONTEXT_CHARS and
            request['actions'] == {op: ['history', 'op', *fields]
                                   for op, fields in schema.items()}, 'invalid request')
    require(request['source_page_contract'] == {
        'chars': memory.TEXT_PAGE_CHARS, 'origin': 0,
        'coordinates': 'Python string indices [start, end)'}, 'invalid source contract')
    for key in ('seen_passages', 'opened_passages', 'seen_nodes', 'seen_links'):
        value = request[key]
        require(isinstance(value, list) and all(isinstance(x, str) and x for x in value)
                and value == sorted(set(value)), 'invalid request IDs')
    pages = request['opened_pages']
    require(isinstance(pages, dict) and all(
        isinstance(key, str) and key and isinstance(value, list) and
        all(type(x) is int and x >= 0 for x in value) and value == sorted(set(value))
        for key, value in pages.items()), 'invalid opened pages')
    require(set(request['opened_passages']) <= set(request['seen_passages']) and
            set(pages) <= set(request['seen_passages']), 'unseen opened source')
    seeds = request['seed_candidates']
    require(isinstance(seeds, list) and len(seeds) == memory.PAGE_SIZE and all(
        isinstance(row, dict) and set(row) == {'id', 'history', 'role', 'timestamp'} and
        all(isinstance(v, str) for v in row.values()) and bool(row['id']) and
        row['history'] == request['history'] for row in seeds) and
        len({row['id'] for row in seeds}) == memory.PAGE_SIZE, 'invalid request seeds')
    require(core and core[0].get('kind') == 'seed' and
            seeds == core[0].get('passages') and
            {row['id'] for row in seeds} <= set(request['seen_passages']),
            'request/core seed mismatch')
    require(request['context'] == expected_context, 'request/core context mismatch')


def reconcile(meta, events, receipts):
    binding = meta.get('binding')
    require(isinstance(binding, dict), 'missing binding')
    terra = binding.get('decision_route') == codex.ROUTE
    require((all(binding.get(k) == v for k, v in codex.BINDING.items()) if terra else
             binding.get('decision_route') is None and binding.get('model') == runner.MODEL
             and binding.get('model_digest') == runner.MODEL_DIGEST)
            and binding.get('embedding_digest') == runner.EMBED_DIGEST and
            binding.get('decision_prompt') == runner.PROMPT and
            'output_tokens' in binding and
            binding['output_tokens'] == (None if terra else runner.OUTPUT_TOKENS), 'runner binding mismatch')
    if binding.get('mode') == 'benchmark':
        require(binding.get('selection_sha256') == runner.SELECTION_SHA and
                binding.get('snapshot_sha256') == runner.SNAPSHOT_SHA, 'study binding mismatch')
        manifest = binding.get('frozen_manifest')
        require(isinstance(manifest, dict) and runner.sha(encoded(manifest)) == runner.SNAPSHOT_SHA,
                'manifest content mismatch')
        selection_raw = runner.read_regular(
            Path(__file__).resolve().parent.parent / 'research' / 'agentic-beam-cohort.json')
        require(runner.sha(selection_raw) == runner.SELECTION_SHA, 'public selection mismatch')
        question_bindings = runner.strict_json(selection_raw)['questions']
    else:
        require(binding.get('mode') == 'synthetic-qualification', 'unsupported evidence mode')
        runner.digest_value(binding.get('fixture_sha256'))
        question_bindings = binding.get('questions')
    schedule = binding.get('schedule')
    require(isinstance(schedule, list) and bool(schedule) and
            all(isinstance(x, str) and x.rsplit(':', 1)[-1] in ('vector', 'graph') for x in schedule)
            and len(set(schedule)) == len(schedule), 'invalid schedule')
    require(len(schedule) % 2 == 0 and all(schedule[i].endswith(':vector') and
            schedule[i + 1] == schedule[i].removesuffix(':vector') + ':graph'
            for i in range(0, len(schedule), 2)), 'unpaired schedule')
    require(isinstance(question_bindings, list) and
            len(question_bindings) == len(schedule) // 2 and all(
                isinstance(q, dict) and isinstance(q.get('id'), str) and
                isinstance(q.get('history'), str) and bool(q['history'])
                for q in question_bindings) and
            schedule == [q['id'] + ':' + arm for q in question_bindings
                         for arm in ('vector', 'graph')], 'question schedule mismatch')
    if binding['mode'] == 'benchmark':
        require(len(schedule) == 400, 'benchmark cohort size mismatch')
    else:
        require(all(isinstance(q.get('question'), str) for q in question_bindings),
                'invalid synthetic question binding')
    status = meta.get('status')
    require(status in ('initialized', 'running', 'complete', 'complete_with_operational_failures',
                       'interrupted', 'failed'), 'invalid run status')
    streams = {}
    contexts = {episode: deque() for episode in schedule}
    context_sizes = dict.fromkeys(schedule, 0)
    input_contexts = {}
    # events retains SQLite rowid order. Only already published core events can
    # enter a request, using Episode._record's JSON and whole-event suffix rule.
    for event in events:
        key = event['episode']
        require(key in contexts or key in ('@runtime', '@embedding') or
                (key.startswith('@decision:') and key.removeprefix('@decision:') in contexts),
                'unscheduled event')
        streams.setdefault(key, []).append(event)
        if key in contexts:
            line = json.dumps(event, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n'
            require(len(line) <= memory.CONTEXT_CHARS, 'core event exceeds context capacity')
            contexts[key].append(line)
            context_sizes[key] += len(line)
            while context_sizes[key] > memory.CONTEXT_CHARS:
                context_sizes[key] -= len(contexts[key].popleft())
        elif key.startswith('@decision:') and event.get('kind') == 'model_input':
            input_contexts[key, event['index']] = ''.join(contexts[key.removeprefix('@decision:')])
    runtime = streams.get('@runtime', [])
    require(len(runtime) == 1 and runtime[0]['index'] == 0 and
            runtime[0].get('kind') == 'verified_profiles', 'missing profile attestation')
    for kind in ('decision', 'embedding'):
        profile(runtime[0].get(kind), kind)
    require((runtime[0]['decision'].get('route') == codex.ROUTE) == terra, 'runtime route mismatch')
    preflight = meta.get('cli_preflight')
    if terra:
        codex.verify_preflight(preflight)
        require(encoded(meta.get('cli_preflight_attempt')) == encoded({
                    'command': 'login', 'path': preflight['path'],
                    'identity': preflight['attestation']['identity'], 'phase': 'started'}),
                'CLI preflight attempt mismatch')
        require(encoded(meta.get('cli_preflight_receipts')) == encoded({
                    name: preflight['attestation'][name] for name in ('version', 'login')}),
                'CLI preflight receipts mismatch')
        require('cli_preflight_status' not in meta, 'rejected CLI preflight')
        require(encoded(runtime[0]['decision']['attestation']) == encoded(preflight['attestation']),
                'runtime preflight mismatch')
    pairs, boundaries = receipt_stream(receipts)
    threads, cwds = set(), set()
    for pair in pairs:
        if pair['kind'] != 'decision':
            continue
        start_record = pair['started_receipt']
        require((start_record.get('route') == codex.ROUTE) == terra, 'receipt route mismatch')
        if terra:
            validate_codex_pair(pair, runtime[0]['decision'], preflight, threads, cwds)
    used = set()
    decisions = {}
    for episode in schedule:
        key = '@decision:' + episode
        groups = attempts(streams.get(key, []), key, 'model_input', 'model_output',
                          'model_failure', {'model_parse_failure', 'completion_rejected'})
        decisions[episode] = groups
        last_end = 0
        for group in groups:
            inp, out = group['input'], group.get('outcome')
            messages = inp.get('messages')
            require(isinstance(messages, list) and len(messages) == 2 and
                    messages[0] == ['system', runner.PROMPT] and
                    isinstance(messages[1], list) and len(messages[1]) == 2 and
                    messages[1][0] == 'human', 'invalid model input')
            request = runner.strict_json(messages[1][1])
            validate_request(request, episode, streams.get(episode, []),
                             input_contexts[key, inp['index']])
            group['request'] = request
            start = inp.get('receipt_start')
            end = out.get('receipt_end') if out else len(receipts)
            require(type(start) is int and type(end) is int and start in boundaries and
                    end in boundaries and last_end <= start <= end, 'invalid receipt window')
            last_end = end
            candidates = [(i, p) for i, p in enumerate(pairs)
                          if start <= p['start'] and p['end'] <= end]
            require(len(candidates) <= 1 and all(p['kind'] == 'decision' for _, p in candidates),
                    'ambiguous decision window')
            for i, pair in candidates:
                require(i not in used, 'reused receipt')
                used.add(i)
                if terra:
                    group['sealed_reconnect'] = pair.get('sealed_reconnect', False)
                    if group['sealed_reconnect']:
                        require(status == 'complete_with_operational_failures' and
                                out is not None and out.get('kind') == 'model_failure' and
                                out.get('exception_type') == 'ValueError' and
                                set(out) == {'episode', 'index', 'kind', 'exception_type',
                                             'seconds', 'receipt_end'},
                                'unbound sealed reconnect failure')
                    group['transport_status'] = pair['status']
                    group['transport_exception'] = pair.get('receipt', {}).get('exception_type')
                    if pair['status'] == 'ok' and (not out or out['kind'] != 'model_output'):
                        require(status == 'interrupted' and
                                meta.get('failure', {}).get('exception_type') == 'KeyboardInterrupt'
                                and (not out or (out['kind'] == 'model_failure' and
                                     out.get('exception_type') == 'KeyboardInterrupt')),
                                'successful receipt without model output')
                    if out and out['kind'] == 'model_failure' and pair['status'] != 'ok':
                        require(pair['status'] == 'failed', 'failure without failed receipt')
                    require(pair['started_receipt']['input_sha256'] ==
                            runner.sha(codex.payload(messages)), 'Codex input digest mismatch')
                    if out and out['kind'] == 'model_output':
                        receipt = pair.get('receipt', {})
                        parsed = codex.parse_stream(bytes.fromhex(receipt.get('raw_hex', '')))
                        require(out.get('result') == {'text': parsed['text'],
                                'finish_reason': 'stop', 'usage': parsed['usage']},
                                'Codex final message mismatch')
                    elif out and pair['status'] == 'failed':
                        require(out.get('exception_type') == pair['receipt'].get('exception_type'),
                                'Codex failure mismatch')
            if terra and out and out['kind'] == 'model_failure':
                require(len(candidates) == 1, 'missing failed decision receipt')
            if out and out['kind'] == 'model_output':
                require(len(candidates) == 1 and candidates[0][1]['status'] == 'ok',
                        'missing successful decision receipt')
                result = out.get('result')
                require(isinstance(result, dict), 'invalid saved output')
                require(result.get('finish_reason') == candidates[0][1]['receipt'].get('finish_reason'),
                        'completion receipt mismatch')
                if result.get('finish_reason') == 'stop':
                    try:
                        group['action'] = runner.parse_action(result.get('text'), request)
                    except (ValueError, RecursionError):
                        group['action'] = None
                else:
                    group['action'] = None
                validation = group.get('validation')
                if validation:
                    require(group['action'] is None, 'valid action marked invalid')
                    require((validation['kind'] == 'completion_rejected') ==
                            (result.get('finish_reason') != 'stop'), 'validation mismatch')
    # Inputs are kept in SQLite insertion order across all arms. An unfinished
    # suffix owns the remaining receipt bytes, so no later window may overlap it.
    by_input = {(g['input']['episode'], g['input']['index']): g
                for groups in decisions.values() for g in groups}
    previous_end = 0
    for event in events:
        if event.get('kind') != 'model_input':
            continue
        group = by_input[event['episode'], event['index']]
        start = event['receipt_start']
        require(previous_end <= start, 'decision windows out of global order')
        previous_end = group.get('outcome', {}).get('receipt_end', len(receipts))
    require(all(p['kind'] != 'decision' or i in used for i, p in enumerate(pairs)),
            'extra decision receipt')

    embeddings = attempts(streams.get('@embedding', []), '@embedding', 'embedding_input',
                          'embedding_output', 'embedding_failure', {'embedding_parse_failure'})
    epairs = [p for p in pairs if p['kind'] == 'embedding']
    position = 0
    for group in embeddings:
        if status.startswith('complete'):
            require('outcome' in group, 'unfinished embedding in final state')
        inp, out = group['input'], group.get('outcome')
        require(isinstance(inp.get('text'), str) and inp.get('prefixed_text') ==
                runner.prefix(runner.EMBED_MODEL, 'query') + inp['text'], 'embedding input mismatch')
        pair = epairs[position] if position < len(epairs) else None
        if out and out['kind'] == 'embedding_output':
            require(pair is not None and pair['status'] == 'ok', 'missing ordered embedding receipt')
            position += 1
            try:
                body = runner.strict_json(bytes.fromhex(out['raw_hex']))
                valid = (body.get('model') == runner.EMBED_MODEL and
                         isinstance(body.get('data'), list) and len(body['data']) == 1 and
                         body['data'][0].get('index') == 0 and 'embedding' in body['data'][0])
            except (ValueError, TypeError, KeyError):
                valid = False
            require(valid or 'validation' in group, 'invalid unmarked embedding output')
        elif pair is not None and (pair['status'] != 'ok' or out is None):
            position += 1
    require(position == len(epairs), 'extra embedding receipts')

    seeded_pairs = {e['episode'].rsplit(':', 1)[0] for e in events if e.get('kind') == 'seed'}
    successful_embeddings = sum(g.get('outcome', {}).get('kind') == 'embedding_output'
                                and 'validation' not in g for g in embeddings)
    require(successful_embeddings >= len(seeded_pairs), 'missing seed embedding evidence')
    if status.startswith('complete'):
        require(len(embeddings) >= len(schedule) // 2, 'missing seed attempts')

    # Runner seeds every pair before dispatching the first decision. Only this
    # actual prefix is seed evidence; later tool queries are never seed offsets.
    seed_inputs = []
    for event in events:
        if event.get('kind') == 'model_input':
            break
        if event.get('kind') == 'embedding_input':
            seed_inputs.append(event)
    require(len(seed_inputs) <= len(question_bindings), 'extra seed attempts')
    for index, question in enumerate(question_bindings):
        cores = [streams.get(question['id'] + ':' + arm, []) for arm in ('vector', 'graph')]
        requests = [g['request'] for arm in ('vector', 'graph')
                    for g in decisions[question['id'] + ':' + arm]]
        require(all(e.get('history') == question['history'] for core in cores for e in core),
                'question scope mismatch')
        texts = [r['question'] for r in requests]
        if 'question' in question:
            texts.append(question['question'])
        require(not texts or all(text == texts[0] for text in texts), 'paired question mismatch')
        if index < len(seed_inputs):
            require(not texts or seed_inputs[index]['text'] == texts[0], 'seed question mismatch')
        else:
            require(not any(cores) and not requests, 'missing pair seed attempt')
        if all(core and core[0].get('kind') == 'seed' for core in cores):
            require(cores[0][0]['passages'] == cores[1][0]['passages'], 'paired seed mismatch')
            require(index < len(embeddings) and
                    embeddings[index].get('outcome', {}).get('kind') == 'embedding_output' and
                    'validation' not in embeddings[index], 'unproven successful seed')

    rows = []
    for episode in schedule:
        core = streams.get(episode, [])
        groups = decisions[episode]
        require([e['index'] for e in core] == list(range(len(core))), 'core event gap')
        if core:
            require(core[0].get('kind') == 'seed' or
                    (core[0].get('kind') == 'failure' and
                     core[0].get('status') in ('seed_error', 'context_error')),
                    'missing episode initialization')
        terminal, reply, raw_status, action_index = None, None, None, 0
        history = None
        for event in core:
            require(event.get('arm') == episode.rsplit(':', 1)[1] and
                    isinstance(event.get('history'), str), 'core identity mismatch')
            history = history or event['history']
            require(history == event['history'], 'history changed')
            kind = event.get('kind')
            require(terminal is None, 'event after terminal')
            if kind == 'seed':
                require(event['index'] == 0, 'misplaced seed')
            elif kind == 'action':
                require(action_index < len(groups), 'action without decision')
                group = groups[action_index]
                action_index += 1
                require(group.get('action') is not None and group['action'] == event.get('action') and
                        group['request']['history'] == history, 'action/output mismatch')
                action = event['action']
                if action['op'] in ('answer', 'insufficient'):
                    raw_status = 'answered' if action['op'] == 'answer' else 'insufficient'
                    require(event.get('response', {}).get('status') == raw_status,
                            'terminal response mismatch')
                    terminal = raw_status
                    reply = {'text': action['text'], 'citations': action.get('citations', [])}
            elif kind == 'failure':
                raw_status = event.get('status')
                require(raw_status in runner.OPERATIONAL_STOPS | {'interrupted', 'writer_error'},
                        'invalid failure status')
                terminal = raw_status
                if raw_status in ('decision_error', 'malformed_decision', 'tool_error'):
                    require(action_index < len(groups), 'failure without decision attempt')
                    group = groups[action_index]
                    action_index += 1
                    out = group.get('outcome', {})
                    if terra and group.get('transport_status') == 'ok':
                        require(out.get('kind') == 'model_output',
                                'successful transport classified as failure')
                    if terra and raw_status == 'malformed_decision':
                        require(out.get('kind') == 'model_output' and
                                group.get('transport_status') == 'ok' and
                                out.get('result', {}).get('finish_reason') == 'stop' and
                                event.get('exception_type') == 'MalformedDecision',
                                'unproven malformed decision')
                    if terra and raw_status == 'tool_error':
                        require(out.get('kind') == 'model_output' and
                                group.get('transport_status') == 'ok' and
                                event.get('exception_type') not in
                                ('ContextError', 'MalformedDecision', 'KeyboardInterrupt'),
                                'unproven tool failure classification')
                    if raw_status == 'decision_error' and event.get('exception_type') == 'RecursionError':
                        result = out.get('result', {})
                        if (out.get('kind') == 'model_output' and result.get('finish_reason') == 'stop'
                                and recursion_is_malformed(result.get('text'), group['request'])):
                            terminal = 'malformed_decision'
                    if raw_status == 'tool_error':
                        action = group.get('action')
                        require(action is not None and action['op'] not in ('answer', 'insufficient')
                                and event.get('attempted_action') == action,
                                'unproven tool failure')
                    if raw_status == 'malformed_decision':
                        require('action' in group and group['action'] is None,
                                'malformed decision contradicts output')
                    if raw_status == 'decision_error':
                        if terra:
                            require(event.get('exception_type') != 'KeyboardInterrupt',
                                    'interrupt classified as decision failure')
                        if out.get('kind') == 'model_failure':
                            require(out.get('exception_type') == event.get('exception_type'),
                                    'invocation exception mismatch')
                        require(out.get('kind') == 'model_failure' or
                                (out.get('kind') == 'model_output' and
                                 (out.get('result', {}).get('finish_reason') != 'stop' or
                                  terminal == 'malformed_decision')), 'unproven decision failure')
                elif action_index < len(groups):
                    # Context construction or interruption can fail around a decision.
                    require(len(groups) == action_index + 1, 'ambiguous failed attempt')
                    group = groups[action_index]
                    action_index += 1
                    if terra:
                        if raw_status == 'context_error':
                            validate_context_failure(event, group)
                        else:
                            require(raw_status == 'interrupted' and status == 'interrupted'
                                    and event.get('exception_type') == 'KeyboardInterrupt',
                                    'unproven episode failure classification')
                            require(group.get('transport_status') != 'failed' or
                                    group.get('transport_exception') == 'KeyboardInterrupt',
                                    'interruption contradicts transport exception')
                    if raw_status == 'interrupted' and 'outcome' in group:
                        out = group['outcome']
                        require((out['kind'] == 'model_failure' and
                                 out.get('exception_type') == 'KeyboardInterrupt') or
                                out['kind'] == 'model_output',
                                'interruption contradicts saved output')
                elif terra and raw_status == 'context_error':
                    require(event['index'] == 0 and
                            event.get('exception_type') == 'ContextError',
                            'unproven context failure before decision')
            else:
                raise ValueError('unknown core event')
        require(all(g['request']['history'] == history for g in groups) if history else not groups,
                'unbound decision history')
        if terminal is not None:
            require(action_index == len(groups), 'decision after terminal')
        else:
            require(len(groups) - action_index in (0, 1), 'unpublished decision sequence')
            pending = groups[action_index:] if action_index < len(groups) else []
            terminal = ('absent' if pending and 'outcome' not in pending[0] else
                        'interrupted' if groups else 'never_attempted')
            raw_status = None
        reconnects = [g for g in groups if g.get('sealed_reconnect')]
        if reconnects:
            require(len(reconnects) == 1 and reconnects[0] is groups[-1] and
                    raw_status == terminal == 'decision_error' and reply is None and
                    core[-1].get('exception_type') == 'ValueError' and
                    core[-1].get('attempted_action') is None and
                    events.index(reconnects[0]['input']) <
                    events.index(reconnects[0]['outcome']) < events.index(core[-1]) and
                    'action' not in reconnects[0] and 'validation' not in reconnects[0],
                    'sealed reconnect without terminal no-submission')
        rows.append({'episode': episode, 'raw_status': raw_status, 'normalized_status': terminal,
                     'reply': reply,
                     'failure_stage': ('parsing' if terminal == 'malformed_decision' else
                                       'transport' if terminal == 'decision_error' else
                                       None), 'assigned_score': 0 if raw_status and reply is None and
                     terminal not in ('interrupted',) else None})
    summaries = meta.get('episodes')
    if summaries is not None:
        require(isinstance(summaries, list), 'invalid episode summary')
        expected = {r['episode']: r['raw_status'] for r in rows if r['raw_status'] != 'seed_error'}
        require(len(summaries) == len(expected) and len({r['episode'] for r in summaries}) == len(summaries),
                'summary coverage mismatch')
        for row in summaries:
            require(row['episode'] in expected and row.get('published') is True and
                    row.get('status') == (expected[row['episode']] or 'active') and
                    isinstance(row.get('operational_errors'), list), 'contradictory episode summary')
            diagnostics = row['operational_errors']
            failures_for_episode = [e for e in streams.get(row['episode'], [])
                                    if e.get('kind') == 'failure']
            require(len(diagnostics) == len(failures_for_episode) and all(
                d.get('status') == e.get('status') and
                d.get('exception_type') == e.get('exception_type')
                for d, e in zip(diagnostics, failures_for_episode)), 'failure summary mismatch')
    incomplete = any(r['raw_status'] is None or r['normalized_status'] == 'interrupted' for r in rows)
    failures = any(r['assigned_score'] == 0 for r in rows)
    if status.startswith('complete'):
        require(not incomplete and summaries is not None, 'incomplete final state')
        require(status == ('complete_with_operational_failures' if failures else 'complete'),
                'contradictory final state')
    return rows, {'recorded_status': status, 'scheduled': len(schedule),
                  'statuses': dict(Counter(r['normalized_status'] for r in rows)),
                  'embedding_attempts': len(embeddings), 'embedding_receipt_pairs': sum(p['status'] in ('ok', 'failed') for p in epairs),
                  'embedding_unacknowledged_receipts': sum(
                      p['status'] == 'unacknowledged' for p in epairs),
                  'embedding_binding': 'ordered attempts; no per-output call-ID or byte-offset binding'}


def verify(output, private_ledger=None):
    require(sys.version_info[:2] == (3, 12) and sys.getrecursionlimit() == 1000,
            'Python 3.12 with default recursion limit required')
    with sealed_source(output) as (root, meta, events, receipts, seal, unchanged):
        rows, report = reconcile(meta, events, receipts)
        content_sha = runner.sha(encoded(seal))
        report.update(status='verified', evidence_sha256=content_sha, files_sha256=seal,
                      python='3.12', recursion_limit=1000)
        unchanged()
        if private_ledger is not None:
            path = Path(private_ledger).absolute()
            require(not path.parent.resolve().is_relative_to(root.resolve()),
                    'ledger must be outside source directory')
            payload = encoded({'version': 'agentic-beam-grading-handoff-v1',
                               'evidence_sha256': content_sha, 'files_sha256': seal, 'rows': rows})
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    command = sub.add_parser('verify')
    command.add_argument('--output', required=True)
    command.add_argument('--private-ledger')
    args = parser.parse_args(argv)
    try:
        report = verify(args.output, args.private_ledger)
    except Exception as exc:
        # Exception messages can contain private JSON; expose only the class.
        print(json.dumps({'status': 'rejected', 'error': type(exc).__name__}))
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
