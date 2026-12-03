"""Executable fictional evidence only; no inventory, model service or private data."""
from contextlib import redirect_stdout
from copy import deepcopy
import fcntl
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from aobench import agentic_beam as beam
from aobench import agentic_beam_evidence as evidence
from aobench.agentic_memory import History
from aobench.artifacts import encoded


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual(sys.version_info[:2], (3, 12), 'fixtures and parser must use Python 3.12')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.output = self.root / 'run'
        self.ledger = self.root / 'ledger.json'
        self.decision_profile = beam.local.LocalProfile(
            beam.MODEL, 'sha256:' + beam.MODEL_DIGEST, family='gpt-oss').metadata()
        self.embedding_profile = beam.local.LocalProfile(
            beam.EMBED_MODEL, 'sha256:' + beam.EMBED_DIGEST, family='gemma3').metadata()
        self.call_number = 0
        self.embedding_number = 0

    def fixture(self, mode='answer', embedding_modes=('ok',), search=False, timestamp='fictional'):
        data = {'id': 'h', 'passages': [dict(id='p' + str(i), history='h', text='fictional secret passage',
                 role='user', timestamp=timestamp, vector=[1, 0]) for i in range(4)], 'nodes': [], 'links': []}
        questions = [{'id': 'q' + str(i), 'history': 'h', 'question': 'fictional secret question'}
                     for i in range(len(embedding_modes))]
        binding = {'mode': 'synthetic-qualification', 'fixture_sha256': beam.sha(encoded(data)),
                   'questions': questions, 'schedule': [q['id'] + ':' + a for q in questions
                                                       for a in ('vector', 'graph')]}

        def factory(audit):
            audit.write({'episode': '@runtime', 'index': 0, 'kind': 'verified_profiles',
                         'decision': self.decision_profile, 'embedding': self.embedding_profile})

            def emit(kind, cid, status):
                fields = dict(self.decision_profile if kind == 'decision' else self.embedding_profile)
                if status == 'ok':
                    fields['request_status'] = 'succeeded'
                    if kind == 'decision':
                        fields['finish_reason'] = 'stop'
                audit.receipts.emit(kind, time.monotonic(), call_id=cid, status=status, **fields)

            def embed(text):
                index = self.embedding_number * 3
                behavior = embedding_modes[self.embedding_number] if self.embedding_number < len(embedding_modes) else 'ok'
                self.embedding_number += 1
                audit.write({'episode': '@embedding', 'index': index, 'kind': 'embedding_input',
                             'text': text, 'prefixed_text': beam.prefix(beam.EMBED_MODEL, 'query') + text})
                cid = 'embedding-' + str(index)
                if behavior != 'preflight_failure':
                    emit('embedding', cid, 'started')
                if behavior in ('failed', 'unacknowledged', 'preflight_failure'):
                    if behavior == 'failed':
                        emit('embedding', cid, 'failed')
                    audit.write({'episode': '@embedding', 'index': index + 1,
                                 'kind': 'embedding_failure', 'exception_type': 'ValueError'})
                    raise ValueError('fictional transport failure')
                emit('embedding', cid, 'ok')
                body = {'model': beam.EMBED_MODEL, 'data': [{'index': 0, 'embedding': [1, 0]}]}
                audit.write({'episode': '@embedding', 'index': index + 1,
                             'kind': 'embedding_output', 'raw_hex': encoded(body).hex()})
                return [1, 0]

            counts = {}
            def invoke(messages):
                request = beam.strict_json(messages[1][1])
                n = counts.get(request['episode'], 0)
                counts[request['episode']] = n + 1
                cid = 'decision-' + str(self.call_number)
                self.call_number += 1
                emit('decision', cid, 'started')
                if mode == 'interrupt':
                    emit('decision', cid, 'failed')
                    raise KeyboardInterrupt()
                if mode == 'invocation_recursion':
                    emit('decision', cid, 'failed')
                    raise RecursionError('fictional invocation recursion')
                emit('decision', cid, 'ok')
                if mode == 'parse_recursion':
                    text = '[' * 2500 + '0' + ']' * 2500
                else:
                    action = ({'history': 'h', 'op': 'search', 'query': 'fictional query', 'page': 0}
                              if search and request['arm'] == 'vector' and n == 0 else
                              {'history': 'h', 'op': 'answer', 'text': 'fictional submitted answer',
                               'citations': ['p0']} if request['arm'] == 'vector' else
                              {'history': 'h', 'op': 'insufficient', 'text': 'fictional abstention'})
                    text = json.dumps(action)
                return {'text': text, 'finish_reason': 'stop', 'usage': None}
            return embed, invoke, lambda: None
        with patch('socket.socket', side_effect=AssertionError('no network')):
            beam.execute(binding, {'h': History(data, dimension=2)}, questions, self.output, factory)

    def change_events(self, transform):
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            for episode, idx, raw in db.execute('SELECT episode,idx,raw FROM events').fetchall():
                event = beam.strict_json(raw)
                replacement = transform(event)
                if replacement is None:
                    db.execute('DELETE FROM events WHERE episode=? AND idx=?', (episode, idx))
                else:
                    db.execute('UPDATE events SET raw=? WHERE episode=? AND idx=?',
                               (encoded(replacement), episode, idx))

    def meta(self, key, value):
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            if value is None:
                db.execute('DELETE FROM meta WHERE key=?', (key,))
            else:
                db.execute('UPDATE meta SET value=? WHERE key=?', (encoded(value), key))

    def receipt_change(self, transform):
        path = self.output / 'receipts.jsonl'
        records = [beam.strict_json(line) for line in path.read_bytes().splitlines()]
        path.write_bytes(b''.join(encoded(r) for r in transform(records)))

    def reject(self):
        with redirect_stdout(io.StringIO()) as out:
            code = evidence.main(['verify', '--output', str(self.output)])
        self.assertEqual(code, 1)
        self.assertNotIn('fictional', out.getvalue())
        self.assertEqual(json.loads(out.getvalue())['status'], 'rejected')

    def test_valid_seal_private_handoff_and_content_copy(self):
        self.fixture(search=True)
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        with patch('socket.socket', side_effect=AssertionError('offline')):
            report = evidence.verify(self.output, self.ledger)
        self.assertEqual(report['status'], 'verified')
        self.assertEqual(report['embedding_attempts'], 2)
        self.assertEqual(report['statuses'], {'answered': 1, 'insufficient': 1})
        self.assertEqual(stat.S_IMODE(self.ledger.stat().st_mode), 0o600)
        handoff = beam.strict_json(self.ledger.read_bytes())
        self.assertEqual(handoff['evidence_sha256'], report['evidence_sha256'])
        self.assertEqual([r['reply']['text'] for r in handoff['rows']],
                         ['fictional submitted answer', 'fictional abstention'])
        self.assertTrue(all(r['raw_status'] == r['normalized_status'] for r in handoff['rows']))
        self.assertNotIn('fictional', json.dumps(report))
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.iterdir()})
        clone = self.root / 'copy'
        shutil.copytree(self.output, clone)
        self.assertEqual(evidence.verify(clone)['evidence_sha256'], report['evidence_sha256'])
        ledger_before = self.ledger.read_bytes()
        with self.assertRaises(FileExistsError):
            evidence.verify(self.output, self.ledger)
        self.assertEqual(self.ledger.read_bytes(), ledger_before)
        with self.assertRaises(ValueError):
            evidence.verify(self.output, self.output / 'forbidden-ledger')

    def test_missing_receipt_file_after_last_output(self):
        self.fixture()
        (self.output / 'receipts.jsonl').unlink()
        self.reject()

    def test_final_receipt_truncation_and_empty(self):
        self.fixture()
        path = self.output / 'receipts.jsonl'
        raw = path.read_bytes()
        for truncated in (raw[:-1], raw[:-15], b'', b'{}\n'):
            path.write_bytes(truncated)
            self.reject()

    def test_missing_last_success_record(self):
        self.fixture()
        self.receipt_change(lambda rows: rows[:-1])
        self.reject()

    def test_read_only_and_live_writer(self):
        self.fixture()
        lock = os.open(self.output / '.writer.lock', os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.reject()
        finally:
            os.close(lock)
        for path in self.output.iterdir():
            path.chmod(0o400)
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_mode)
                  for p in self.output.iterdir()}
        original = evidence.reconcile
        def held(*args):
            fd = os.open(self.output / '.writer.lock', os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            return original(*args)
        with patch.object(evidence, 'reconcile', side_effect=held):
            evidence.verify(self.output, self.ledger)
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_mode)
                                 for p in self.output.iterdir()})

    def test_nonregular_and_symlink_evidence(self):
        self.fixture()
        path = self.output / 'receipts.jsonl'
        saved = self.root / 'saved-receipts'
        path.rename(saved)
        path.symlink_to(saved)
        self.reject()
        path.unlink()
        os.mkfifo(path)
        self.reject()
        path.unlink()
        path.mkdir()
        self.reject()

    def test_mismatched_profiles_models_digests_statuses_and_calls(self):
        self.fixture()
        path = self.output / 'receipts.jsonl'
        raw = path.read_bytes()
        for key, value in [('model', 'wrong'), ('digest', '1' * 64), ('status', 'invented'),
                           ('call_id', 'unpaired'), ('endpoint', 'https://wrong')]:
            for position in (0, 1, 2, 3):
                with self.subTest(key=key, position=position):
                    path.write_bytes(raw)
                    def alter(rows):
                        rows[position][key] = value
                        return rows
                    self.receipt_change(alter)
                    self.reject()
        path.write_bytes(raw)
        self.change_events(lambda e: {**e, 'decision': {**e['decision'], 'digest': '2' * 64}}
                           if e['kind'] == 'verified_profiles' else e)
        self.reject()

    def test_ordered_embedding_proof_and_extra_missing_pairs(self):
        self.fixture(embedding_modes=('ok', 'failed', 'ok'))
        self.assertEqual(evidence.verify(self.output)['embedding_attempts'], 3)
        path = self.output / 'receipts.jsonl'
        raw = path.read_bytes()
        def reorder(rows):
            embedding = [r for r in rows if r['kind'] == 'embedding']
            other = [r for r in rows if r['kind'] != 'embedding']
            return embedding[2:4] + embedding[:2] + embedding[4:] + other
        self.receipt_change(reorder)
        self.reject()
        path.write_bytes(raw)
        self.receipt_change(lambda rows: [r for r in rows if r['call_id'] != 'embedding-6'])
        self.reject()
        path.write_bytes(raw)
        def extra(rows):
            pair = deepcopy(rows[:2])
            for record in pair:
                record['call_id'] = 'extra-embedding'
            return rows + pair
        self.receipt_change(extra)
        self.reject()

    def test_embedding_transport_or_preflight_failures_are_bounded(self):
        self.fixture(embedding_modes=('unacknowledged', 'preflight_failure', 'ok'))
        result = evidence.verify(self.output, self.ledger)
        self.assertEqual(result['statuses']['seed_error'], 4)
        self.assertEqual(result['embedding_receipt_pairs'], 1)
        self.assertEqual(result['embedding_unacknowledged_receipts'], 1)
        rows = beam.strict_json(self.ledger.read_bytes())['rows']
        self.assertTrue(all(r['assigned_score'] == 0 and r['reply'] is None for r in rows[:4]))

    def test_parse_recursion_is_malformed_and_zero(self):
        self.fixture(mode='parse_recursion')
        result = evidence.verify(self.output, self.ledger)
        self.assertEqual(result['statuses'], {'malformed_decision': 2})
        for row in beam.strict_json(self.ledger.read_bytes())['rows']:
            self.assertEqual((row['raw_status'], row['normalized_status'], row['assigned_score']),
                             ('decision_error', 'malformed_decision', 0))
            self.assertIsNone(row['reply'])

    def test_invocation_recursion_remains_transport_and_zero(self):
        self.fixture(mode='invocation_recursion')
        result = evidence.verify(self.output, self.ledger)
        self.assertEqual(result['statuses'], {'decision_error': 2})
        rows = beam.strict_json(self.ledger.read_bytes())['rows']
        self.assertTrue(all(r['raw_status'] == r['normalized_status'] == 'decision_error'
                            and r['assigned_score'] == 0 for r in rows))

    def test_valid_output_cannot_be_relabelled_recursion(self):
        self.fixture()
        self.meta('status', 'complete_with_operational_failures')
        def alter(e):
            if e['episode'] == 'q0:vector' and e['kind'] == 'action':
                return {k: v for k, v in {**e, 'kind': 'failure', 'status': 'decision_error',
                         'exception_type': 'RecursionError'}.items() if k not in ('action', 'response')}
            return e
        self.change_events(alter)
        self.reject()

    def test_submitted_answer_must_match_saved_output(self):
        self.fixture()
        def alter(e):
            if e['kind'] == 'action' and e['action']['op'] == 'answer':
                e['action']['text'] = 'forged answer'
            return e
        self.change_events(alter)
        self.reject()

    def test_contradictory_status_summary_and_schedule(self):
        self.fixture()
        self.meta('status', 'complete_with_operational_failures')
        self.reject()
        self.meta('status', 'complete')
        self.meta('episodes', [])
        self.reject()
        self.meta('episodes', None)
        self.meta('status', 'interrupted')
        self.change_events(lambda e: {**e, 'episode': 'foreign'} if e['kind'] == 'seed' else e)
        self.reject()

    def test_distinct_missing_output_and_never_attempted(self):
        self.fixture()
        # Keep a vector attempt with no durable output; graph was never dispatched.
        self.meta('status', 'interrupted')
        self.meta('episodes', None)
        def trim(e):
            if e['episode'] == '@decision:q0:graph' or e['kind'] == 'action':
                return None
            if e['episode'] == '@decision:q0:vector' and e['kind'] != 'model_input':
                return None
            return e
        self.change_events(trim)
        self.receipt_change(lambda rows: [r for r in rows if r['call_id'] != 'decision-1'])
        result = evidence.verify(self.output, self.ledger)
        self.assertEqual(result['statuses'], {'absent': 1, 'never_attempted': 1})
        self.assertTrue(all(r['assigned_score'] is None for r in
                            beam.strict_json(self.ledger.read_bytes())['rows']))
        self.meta('status', 'complete')
        self.reject()

    def test_offset_window_binding_and_duplicate_call(self):
        self.fixture()
        self.change_events(lambda e: {**e, 'receipt_start': 0} if e['kind'] == 'model_input' else e)
        self.reject()

    def test_duplicate_receipts_and_no_profile_attestation(self):
        self.fixture()
        path = self.output / 'receipts.jsonl'
        raw = path.read_bytes()
        self.receipt_change(lambda rows: rows + rows[-2:])
        self.reject()
        path.write_bytes(raw)
        self.change_events(lambda e: None if e['kind'] == 'verified_profiles' else e)
        self.reject()

    def test_recorded_interruption_remains_distinct(self):
        with self.assertRaises(KeyboardInterrupt):
            self.fixture(mode='interrupt')
        result = evidence.verify(self.output, self.ledger)
        self.assertEqual(result['statuses'], {'interrupted': 2})
        rows = beam.strict_json(self.ledger.read_bytes())['rows']
        self.assertTrue(all(r['raw_status'] == 'interrupted' and r['reply'] is None
                            and r['assigned_score'] is None for r in rows))

    def test_last_seed_unacknowledged_then_decisions(self):
        self.fixture(embedding_modes=('ok', 'unacknowledged'))
        result = evidence.verify(self.output)
        self.assertEqual(result['statuses'], {'answered': 1, 'insufficient': 1, 'seed_error': 2})

    def test_exchanged_arm_receipt_windows_rejected_in_global_order(self):
        self.fixture(search=True)
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            events = [beam.strict_json(raw) for (raw,) in
                      db.execute('SELECT raw FROM events ORDER BY rowid')]
        windows = {}
        for event in events:
            if event['episode'] in ('@decision:q0:vector', '@decision:q0:graph') and event['index'] < 2:
                if event['kind'] == 'model_input':
                    windows[event['episode']] = [event['receipt_start']]
                elif event['kind'] == 'model_output':
                    windows[event['episode']].append(event['receipt_end'])
        def exchange(event):
            if event['episode'] in windows and event['index'] < 2:
                other = ('@decision:q0:graph' if event['episode'].endswith('vector')
                         else '@decision:q0:vector')
                if event['kind'] == 'model_input':
                    event['receipt_start'] = windows[other][0]
                elif event['kind'] == 'model_output':
                    event['receipt_end'] = windows[other][1]
            return event
        self.change_events(exchange)
        self.reject()

    def test_complete_request_fields_types_and_core_seeds(self):
        self.fixture()
        database = self.output / 'audit.sqlite3'
        original = database.read_bytes()
        fields = ('question', 'context', 'seed_candidates', 'opened_pages', 'seen_passages',
                  'opened_passages', 'seen_nodes', 'seen_links', 'source_page_contract')
        for field in fields:
            for operation in ('remove', 'type'):
                with self.subTest(field=field, operation=operation):
                    database.write_bytes(original)
                    def alter(event):
                        if event['kind'] == 'model_input':
                            request = beam.strict_json(event['messages'][1][1])
                            if operation == 'remove':
                                request.pop(field)
                            else:
                                request[field] = None
                            event['messages'][1][1] = encoded(request).decode()
                        return event
                    self.change_events(alter)
                    self.reject()
        database.write_bytes(original)
        def seeds(event):
            if event['kind'] == 'model_input':
                request = beam.strict_json(event['messages'][1][1])
                request['seed_candidates'][0]['timestamp'] = 'changed'
                event['messages'][1][1] = encoded(request).decode()
            return event
        self.change_events(seeds)
        self.reject()

    def test_first_request_cannot_use_future_core_context(self):
        self.fixture(search=True)
        database = self.output / 'audit.sqlite3'
        original = database.read_bytes()
        with sqlite3.connect(database) as db:
            core = [beam.strict_json(raw) for (raw,) in db.execute(
                "SELECT raw FROM events WHERE episode='q0:vector' ORDER BY rowid")]
        seed, observation, answer = [json.dumps(event, sort_keys=True, ensure_ascii=False,
                                               allow_nan=False) + '\n' for event in core]
        changed_seed = deepcopy(core[0])
        changed_seed['passages'][0]['timestamp'] = 'changed'
        for context in (observation, answer, seed + observation, seed + answer,
                        json.dumps(changed_seed, sort_keys=True, ensure_ascii=False,
                                   allow_nan=False) + '\n',
                        json.dumps(core[0], separators=(',', ':')) + '\n'):
            with self.subTest(context=context):
                database.write_bytes(original)
                def alter(event):
                    if event['episode'] == '@decision:q0:vector' and event['index'] == 0:
                        request = beam.strict_json(event['messages'][1][1])
                        request['context'] = context
                        event['messages'][1][1] = encoded(request).decode()
                    return event
                self.change_events(alter)
                self.reject()

    def test_subsequent_request_cannot_drop_latest_search_result(self):
        self.fixture(search=True)
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            first = beam.strict_json(db.execute(
                "SELECT raw FROM events WHERE episode='@decision:q0:vector' AND idx=0"
            ).fetchone()[0])
        seed_context = beam.strict_json(first['messages'][1][1])['context']
        def omit_result(event):
            if event['episode'] == '@decision:q0:vector' and event['index'] == 3:
                request = beam.strict_json(event['messages'][1][1])
                self.assertIn('fictional query', request['context'])
                request['context'] = seed_context
                event['messages'][1][1] = encoded(request).decode()
            return event
        self.change_events(omit_result)
        self.reject()

    def test_native_unicode_metadata_survives_seed_and_tool_context(self):
        timestamp = 'fictional\u2028metadata'
        self.fixture(search=True, timestamp=timestamp)
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            inputs = [beam.strict_json(raw) for (raw,) in db.execute(
                "SELECT raw FROM events WHERE episode='@decision:q0:vector' ORDER BY rowid")]
        contexts = [beam.strict_json(event['messages'][1][1])['context']
                    for event in inputs if event['kind'] == 'model_input']
        self.assertEqual(len(contexts), 2)
        self.assertEqual(contexts[0].count(timestamp), 4)
        self.assertEqual(contexts[1].count(timestamp), 8)
        self.assertEqual(evidence.verify(self.output)['status'], 'verified')

    def test_genuine_context_retains_only_whole_event_suffix(self):
        self.fixture(search=True, timestamp='fictional' * 200)
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            second = beam.strict_json(db.execute(
                "SELECT raw FROM events WHERE episode='@decision:q0:vector' AND idx=3"
            ).fetchone()[0])
        context = beam.strict_json(second['messages'][1][1])['context']
        self.assertEqual(beam.strict_json(context)['kind'], 'action')
        self.assertEqual(evidence.verify(self.output)['status'], 'verified')

    def test_paired_question_and_seed_query_binding(self):
        self.fixture(embedding_modes=('ok', 'failed', 'ok'))
        database = self.output / 'audit.sqlite3'
        original = database.read_bytes()
        def mismatch(event):
            if event['kind'] == 'model_input' and event['episode'].endswith(':graph'):
                request = beam.strict_json(event['messages'][1][1])
                request['question'] = 'different question'
                event['messages'][1][1] = encoded(request).decode()
            return event
        self.change_events(mismatch)
        self.reject()
        database.write_bytes(original)
        def changed_query(event):
            if event['kind'] == 'embedding_input' and event['index'] == 0:
                event['text'] = 'different query'
                event['prefixed_text'] = beam.prefix(beam.EMBED_MODEL, 'query') + event['text']
            return event
        self.change_events(changed_query)
        self.reject()

    def test_tool_error_requires_exact_nonterminal_source_action(self):
        original_execute = evidence.memory.Episode._execute
        def execute(episode, action):
            if action['op'] == 'search':
                raise RuntimeError('fictional tool failure')
            return original_execute(episode, action)
        with patch.object(evidence.memory.Episode, '_execute', execute):
            self.fixture(search=True)
        report = evidence.verify(self.output, self.ledger)
        self.assertEqual(report['statuses'], {'tool_error': 1, 'insufficient': 1})
        rows = beam.strict_json(self.ledger.read_bytes())['rows']
        self.assertEqual(rows[0]['assigned_score'], 0)
        self.meta('episodes', None)
        self.meta('status', 'interrupted')
        self.change_events(lambda e: {**e, 'attempted_action': None}
                           if e.get('status') == 'tool_error' else e)
        self.reject()

    def test_invocation_failure_cannot_be_relabelled_tool_error(self):
        self.fixture(mode='invocation_recursion')
        self.meta('episodes', None)
        self.meta('status', 'interrupted')
        self.change_events(lambda e: {**e, 'status': 'tool_error'}
                           if e.get('status') == 'decision_error' else e)
        self.reject()

    def test_terminal_output_cannot_be_replaced_with_tool_error(self):
        self.fixture()
        self.meta('episodes', None)
        self.meta('status', 'interrupted')
        database = self.output / 'audit.sqlite3'
        original = database.read_bytes()
        for arm in ('vector', 'graph'):
            database.write_bytes(original)
            def replace(event):
                if event['episode'] == 'q0:' + arm and event['kind'] == 'action':
                    return {**event, 'kind': 'failure', 'status': 'tool_error',
                            'exception_type': 'ValueError', 'attempted_action': event['action']}
                return event
            self.change_events(replace)
            self.reject()

    def test_interrupt_after_durable_output_preserves_no_applied_stop(self):
        original_write = beam.Audit.write
        interrupted = False
        def write(audit, event):
            nonlocal interrupted
            original_write(audit, event)
            if event['kind'] == 'model_output' and not interrupted:
                interrupted = True
                raise KeyboardInterrupt()
        with patch.object(beam.Audit, 'write', write):
            with self.assertRaises(KeyboardInterrupt):
                self.fixture()
        report = evidence.verify(self.output, self.ledger)
        self.assertEqual(report['recorded_status'], 'interrupted')
        self.assertEqual(report['statuses'], {'interrupted': 2})
        rows = beam.strict_json(self.ledger.read_bytes())['rows']
        self.assertTrue(all(row['reply'] is None and row['assigned_score'] is None for row in rows))
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            events = [beam.strict_json(raw) for (raw,) in db.execute('SELECT raw FROM events')]
        self.assertEqual(sum(e['kind'] == 'model_output' for e in events), 1)
        self.assertFalse(any(e['kind'] == 'action' for e in events))
        self.meta('status', 'complete')
        self.reject()

    def test_fake_benchmark_partial_manifest_and_tiny_schedule(self):
        self.fixture()
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            binding = beam.strict_json(db.execute("SELECT value FROM meta WHERE key='binding'").fetchone()[0])
        binding.update(mode='benchmark', selection_sha256=beam.SELECTION_SHA,
                       snapshot_sha256=beam.SNAPSHOT_SHA,
                       frozen_manifest={'selection_sha256': beam.SELECTION_SHA,
                                        'embedding_digest': beam.EMBED_DIGEST})
        self.meta('binding', binding)
        with self.assertRaisesRegex(ValueError, 'manifest content mismatch'):
            evidence.verify(self.output)
        # Even with a separately attested manifest, the public schedule is mandatory.
        original_sha = beam.sha
        with patch.object(beam, 'sha', side_effect=lambda raw: beam.SNAPSHOT_SHA
                          if raw == encoded(binding['frozen_manifest']) else original_sha(raw)):
            with self.assertRaisesRegex(ValueError, 'question schedule mismatch'):
                evidence.verify(self.output)

    def test_source_change_is_rejected_before_ledger(self):
        self.fixture()
        original = evidence.reconcile
        def mutate(*args):
            result = original(*args)
            with (self.output / 'receipts.jsonl').open('ab') as stream:
                stream.write(b'\n')
            return result
        with patch.object(evidence, 'reconcile', side_effect=mutate):
            with self.assertRaises(ValueError):
                evidence.verify(self.output, self.ledger)
        self.assertFalse(self.ledger.exists())

    def test_cli_is_aggregate_only_and_python_is_pinned(self):
        self.fixture()
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(evidence.main(['verify', '--output', str(self.output)]), 0)
        self.assertEqual(json.loads(out.getvalue())['status'], 'verified')
        self.assertNotIn('fictional', out.getvalue())
        with patch.object(evidence.sys, 'version_info', (3, 13)):
            with self.assertRaises(ValueError):
                evidence.verify(self.output)


if __name__ == '__main__':
    unittest.main()
