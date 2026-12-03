"""Offline integration qualification. No model, inventory, optional SDK or network."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from aobench import agentic_beam as beam
from aobench.agentic_memory import History
from aobench.artifacts import encoded


def fixture(dimension=2):
    return {'id': 'h', 'passages': [
        {'id': f'p{i}', 'history': 'h', 'text': f'fictional evidence {i}',
         'role': 'user', 'timestamp': 'fictional', 'vector': [1] + [0] * (dimension - 1)}
        for i in range(6)],
        'nodes': [{'id': f'n{i}', 'history': 'h', 'label': f'node {i}',
                   'type': 'fact', 'text': f'fictional node {i}', 'citations': [f'p{i}'],
                   'vector': [1] + [0] * (dimension - 1)} for i in range(3)],
        'links': [{'id': f'l{i}', 'history': 'h', 'from': f'n{i}', 'to': f'n{i+1}',
                   'relation': 'supports', 'citations': [f'p{i+1}']} for i in range(2)]}


def action(op, **fields):
    return {'history': 'h', 'op': op, **fields}


def envelope(value, finish='stop'):
    return {'text': json.dumps(value), 'finish_reason': finish,
            'usage': {'input_tokens': 100, 'output_tokens': 10}}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # macOS /var and /tmp may themselves be symlinks; input paths are canonical.
        self.root = Path(self.temp.name).resolve()
        self.output = self.root / 'private'
        self.questions = [{'id': 'q', 'history': 'h', 'question': 'fictional question'}]
        self.binding = {'mode': 'test-only', 'schedule': ['q:vector', 'q:graph']}
        self.histories = {'h': History(fixture(), dimension=2)}

    def events(self, output=None):
        with sqlite3.connect((output or self.output) / 'audit.sqlite3') as db:
            return [beam.strict_json(row[0]) for row in db.execute('SELECT raw FROM events ORDER BY rowid')]

    def run_script(self, script, embed=None, writer=None):
        seen = []
        def factory(audit):
            if writer:
                original = audit.write
                audit.write = lambda event: writer(audit, original, event)
            def invoke(messages):
                self.assertEqual(messages[0], ('system', beam.PROMPT))
                request = beam.strict_json(messages[1][1])
                seen.append(request)
                return script(request)
            return embed or (lambda text: [1, 0]), invoke, lambda: None
        result = beam.execute(self.binding, self.histories, self.questions, self.output, factory)
        return result, seen

    def test_parity_global_schedule_many_rounds_and_natural_stops(self):
        counts = {'vector': 0, 'graph': 0}
        def script(request):
            arm = request['arm']
            index = counts[arm]
            counts[arm] += 1
            if index < 64:
                return envelope(action('open', passage_id='p0', page=0))
            if arm == 'vector':
                return envelope(action('answer', text='actual verbatim answer', citations=['p0']))
            return envelope(action('insufficient', text='actual abstention'))
        with patch('socket.socket', side_effect=AssertionError('offline only')):
            result, seen = self.run_script(script)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual((result['answers'], result['insufficient']), (1, 1))
        self.assertEqual([r['arm'] for r in seen], ['vector', 'graph'] * 65)
        self.assertEqual(seen[0]['seed_candidates'], seen[1]['seed_candidates'])
        self.assertEqual(len(seen[0]['seed_candidates']), 4)
        self.assertEqual(seen[-1]['opened_passages'], ['p0'])
        events = self.events()
        inputs = [e for e in events if e['kind'] == 'model_input']
        outputs = [e for e in events if e['kind'] == 'model_output']
        self.assertEqual(len(inputs), 130)
        self.assertEqual(outputs[0]['result']['usage']['input_tokens'], 100)
        self.assertTrue(all(e['seconds'] >= 0 for e in outputs))
        self.assertEqual(beam.strict_json(inputs[0]['messages'][1][1]), seen[0])
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            binding = beam.strict_json(db.execute("SELECT value FROM meta WHERE key='binding'").fetchone()[0])
        self.assertEqual(binding['decision_prompt'], beam.PROMPT)
        self.assertEqual(binding['model_digest'], beam.MODEL_DIGEST)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        for child in self.output.iterdir():
            self.assertEqual(stat.S_IMODE(child.stat().st_mode) & 0o077, 0)
        report = json.dumps(result)
        self.assertNotIn('fictional question', report)
        self.assertNotIn('actual verbatim', report)

    def test_multiple_questions_share_one_global_rotation(self):
        self.questions.append({'id': 'q2', 'history': 'h', 'question': 'another fictional question'})
        self.binding['schedule'] += ['q2:vector', 'q2:graph']
        rounds = {}
        def script(request):
            key = request['episode']
            rounds[key] = rounds.get(key, 0) + 1
            return envelope(action('open', passage_id='p0', page=0) if rounds[key] == 1
                            else action('insufficient', text='unknown'))
        _, seen = self.run_script(script)
        self.assertEqual([r['episode'] for r in seen], self.binding['schedule'] * 2)

    def test_immediate_answer_and_insufficient(self):
        result, seen = self.run_script(lambda r: envelope(action(
            'answer', text='immediate', citations=[])))
        self.assertEqual(len(seen), 2)
        self.assertEqual(result['answers'], 2)
        seeds = [e for e in self.events() if e['kind'] == 'seed']
        self.assertEqual(len(seeds), 2)

    def test_graph_route_and_shared_source_open(self):
        def script(r):
            prior = [json.loads(line) for line in r['context'].splitlines()]
            n = sum(e['kind'] == 'action' for e in prior)
            ops = ([action('search', query='fictional', page=0),
                    action('expand', passage_id='p0', page=0)] if r['arm'] == 'vector' else
                   [action('nodes_for_passage', passage_id='p0', page=0),
                    action('links', node_id='n0', direction='out', relation=None, page=0)])
            ops += [action('open', passage_id='p1', page=0),
                    action('answer', text='fictional', citations=['p1'])]
            return envelope(ops[n])
        result, _ = self.run_script(script)
        self.assertEqual(result['answers'], 2)
        links = [e for e in self.events() if e['kind'] == 'action' and e['action']['op'] == 'links']
        self.assertEqual(links[0]['action']['relation'], None)
        self.assertIn('items', links[0]['response'])

    def test_duplicate_output_refused_before_adapter(self):
        beam.Audit(self.output, self.binding).close()
        with self.assertRaises(FileExistsError):
            beam.execute(self.binding, self.histories, self.questions, self.output,
                         lambda audit: self.fail('must not create adapter'))

    def test_transport_failure_is_not_abstention(self):
        def failed(request):
            raise ConnectionError('private failure')
        report, _ = self.run_script(failed)
        self.assertEqual(report['status'], 'complete_with_operational_failures')
        self.assertEqual(report['incomplete'], 0)
        self.assertEqual((report['answers'], report['insufficient']), (0, 0))
        self.assertEqual(report['operational_failures'], 2)
        self.assertEqual(report['event_kinds']['model_failure'], 2)

    def add_other_history(self):
        data = fixture()
        data['id'] = 'other'
        for kind in ('passages', 'nodes', 'links'):
            for row in data[kind]:
                row['history'] = 'other'
        self.histories['other'] = History(data, dimension=2)
        self.questions.append({'id': 'other-q', 'history': 'other', 'question': 'intact seed'})
        self.binding['schedule'] += ['other-q:vector', 'other-q:graph']

    def test_shared_seed_failure_is_terminal_for_exact_pair_and_other_history_continues(self):
        self.add_other_history()
        embedded = []
        def embed(text):
            embedded.append(text)
            if text == 'fictional question':
                raise ConnectionError('private transport body')
            return [1, 0]
        report, seen = self.run_script(lambda r: envelope(
            {'history': r['history'], 'op': 'insufficient', 'text': 'unknown'}), embed=embed)
        self.assertEqual(embedded, ['fictional question', 'intact seed'])
        self.assertEqual([r['episode'] for r in seen], ['other-q:vector', 'other-q:graph'])
        self.assertEqual(report['status'], 'complete_with_operational_failures')
        self.assertEqual((report['answers'], report['insufficient'], report['operational_only'],
                          report['incomplete'], report['unattempted']), (0, 2, 2, 0, 0))
        failed = [e for e in self.events() if e['kind'] == 'failure']
        self.assertEqual([e['episode'] for e in failed], ['q:vector', 'q:graph'])
        self.assertTrue(all(e['status'] == 'seed_error' and 'answer' not in e for e in failed))
        self.assertNotIn('private transport', json.dumps(report))
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            binding = beam.strict_json(db.execute("SELECT value FROM meta WHERE key='binding'").fetchone()[0])
        self.assertEqual(binding['schedule'], self.binding['schedule'])

    def test_one_decision_transport_error_does_not_block_other_assignments(self):
        self.add_other_history()
        def script(r):
            if r['episode'] == 'q:vector':
                raise ConnectionError('private transport')
            return envelope({'history': r['history'], 'op': 'answer',
                             'text': 'submitted', 'citations': []})
        report, seen = self.run_script(script)
        self.assertEqual([r['episode'] for r in seen], self.binding['schedule'])
        self.assertEqual((report['answers'], report['operational_only'], report['incomplete']), (3, 1, 0))
        self.assertEqual(report['status'], 'complete_with_operational_failures')
        self.assertNotIn('submitted', json.dumps(report))

    def test_seed_interrupt_is_global_without_an_accounted_failure(self):
        self.add_other_history()
        calls = []
        def embed(text):
            calls.append(text)
            raise KeyboardInterrupt('operator')
        with self.assertRaises(KeyboardInterrupt):
            self.run_script(lambda r: self.fail('no decisions'), embed=embed)
        self.assertEqual(calls, ['fictional question'])
        report = beam.inspect_output(self.output)
        self.assertEqual(report['status'], 'interrupted')
        self.assertEqual((report['operational_only'], report['incomplete'], report['unattempted']), (0, 4, 4))

    def test_rejected_completion_sealed_before_failure(self):
        samples = [({'text': '{"history":"h","op":"insufficient","text":"x"}',
                     'finish_reason': 'length'}, 'truncated'),
                   ({'text': '', 'finish_reason': 'stop'}, 'empty'),
                   ({'text': '{"history":"foreign","op":"insufficient","text":"x"}',
                     'finish_reason': 'stop'}, 'foreign')]
        for result, name in samples:
            with self.subTest(name=name):
                self.output = self.root / name
                report, _ = self.run_script(lambda r: result)
                self.assertEqual(report['status'], 'complete_with_operational_failures')
                outputs = [e for e in self.events() if e['kind'] == 'model_output']
                self.assertEqual(outputs[0]['result'], result)
                self.assertEqual(beam.inspect_output(self.output)['answers'], 0)

    def test_writer_failure_never_completes_and_no_more_inference(self):
        calls = []
        def writer(audit, original, event):
            if event['kind'] == 'action':
                audit.failed = True
                raise OSError('ordinary sink failure')
            return original(event)
        def script(r):
            calls.append(r['episode'])
            return envelope(action('answer', text='submitted', citations=[]))
        with self.assertRaises(beam.GlobalAuditFailure):
            self.run_script(script, writer=writer)
        self.assertEqual(calls, ['q:vector'])
        self.assertFalse(any(e['episode'] == 'q:graph' and e['kind'] == 'failure'
                             for e in self.events()))
        self.assertEqual(beam.inspect_output(self.output)['unattempted'], 1)
        self.assertNotEqual(beam.inspect_output(self.output)['status'], 'complete')
        raw_outputs = [e for e in self.events() if e['kind'] == 'model_output']
        self.assertIn('submitted', raw_outputs[0]['result']['text'])

    def test_output_commit_interrupt_preserves_original_for_model_and_embedding(self):
        for kind in ('model_output', 'embedding_output'):
            with self.subTest(kind=kind):
                self.output = self.root / kind
                interrupt = KeyboardInterrupt('after original output commit')
                calls, attempts, states = [], [], []
                sync = Mock()
                raw_embedding = encoded({'model': beam.EMBED_MODEL,
                                         'data': [{'index': 0, 'embedding': [1, 0]}]})
                def factory(audit):
                    original = audit.write
                    def write(event):
                        try:
                            original(event)
                            if event['kind'] == kind:
                                attempts.append(deepcopy(event))
                                raise interrupt
                        finally:
                            states.append(audit.failed)
                    audit.write = write
                    def invoke(messages):
                        calls.append('model')
                        return envelope(action('answer', text='private original', citations=[]))
                    if kind == 'model_output':
                        return lambda text: [1, 0], invoke, lambda: None
                    response = Mock(content=raw_embedding)
                    sync.post.return_value = response
                    with patch.object(beam.local, 'isolate_environment'), \
                         patch.object(beam.local, 'verify_profile', side_effect=lambda p: p), \
                         patch.object(beam.local, 'make_chat'), \
                         patch.object(beam.local, 'transport_clients', return_value=(sync, Mock())):
                        embed, _, _ = beam.guarded_adapters(
                            beam.local.LocalProfile(beam.MODEL, beam.MODEL_DIGEST, family='gpt-oss'), audit)
                    return embed, invoke, lambda: None
                with self.assertRaises(KeyboardInterrupt) as caught:
                    beam.execute(self.binding, self.histories, self.questions, self.output, factory)
                self.assertIs(caught.exception, interrupt)
                self.assertFalse(any(states))
                self.assertEqual(len(attempts), 1)
                events = self.events()
                outputs = [e for e in events if e['kind'] == kind]
                self.assertEqual(outputs, attempts)
                self.assertFalse(any(e['kind'] in ('model_failure', 'embedding_failure') for e in events))
                self.assertFalse(any(e.get('status') == 'decision_error' for e in events))
                if kind == 'model_output':
                    self.assertIn('private original', outputs[0]['result']['text'])
                    self.assertEqual(calls, ['model'])
                else:
                    self.assertEqual(outputs[0]['raw_hex'], raw_embedding.hex())
                    self.assertEqual(calls, [])
                    sync.post.assert_called_once()
                report = beam.inspect_output(self.output)
                self.assertEqual((report['status'], report['incomplete']), ('interrupted', 2))
                self.assertEqual(report['unattempted'], 1 if kind == 'model_output' else 2)
                self.assertNotIn('private original', json.dumps(report))

    def test_missing_receipt_sink_or_metadata_prevents_dispatch(self):
        for missing in ('file', 'metadata'):
            with self.subTest(missing=missing):
                self.output = self.root / missing
                calls = []
                def factory(audit):
                    if missing == 'file':
                        audit.receipts.path.unlink()
                    else:
                        del audit.receipts
                    return (lambda text: calls.append('embedding'),
                            lambda messages: calls.append('model'), lambda: None)
                with self.assertRaises(beam.GlobalAuditFailure):
                    beam.execute(self.binding, self.histories, self.questions, self.output, factory)
                self.assertEqual(calls, [])
                self.assertEqual(self.events(), [])
                report = beam.inspect_output(self.output)
                self.assertEqual((report['incomplete'], report['unattempted']), (2, 2))

    def test_unmarked_writer_fault_is_global_before_model_dispatch(self):
        calls = []
        def writer(audit, original, event):
            if event['kind'] == 'model_input':
                raise OSError('durable sink failed without setting a flag')
            original(event)
        with self.assertRaises(beam.GlobalAuditFailure):
            self.run_script(lambda r: calls.append(r), writer=writer)
        self.assertEqual(calls, [])
        self.assertFalse(any(e['kind'] == 'failure' for e in self.events()))
        report = beam.inspect_output(self.output)
        self.assertEqual((report['incomplete'], report['unattempted']), (2, 2))

    def test_receipt_loss_at_model_input_prevents_invocation(self):
        calls = []
        def writer(audit, original, event):
            original(event)
            if event['kind'] == 'model_input':
                audit.receipts.path.unlink()
        with self.assertRaises(beam.GlobalAuditFailure):
            self.run_script(lambda r: calls.append(r), writer=writer)
        self.assertEqual(calls, [])
        self.assertFalse(any(e['kind'] == 'failure' for e in self.events()))
        self.assertEqual(beam.inspect_output(self.output)['incomplete'], 2)

    def test_receipt_loss_after_first_output_stops_before_second_episode(self):
        calls = []
        def writer(audit, original, event):
            original(event)
            if event['kind'] == 'model_output':
                audit.receipts.path.unlink()
        def script(request):
            calls.append(request['episode'])
            return envelope(action('answer', text='persisted answer', citations=[]))
        with self.assertRaises(beam.GlobalAuditFailure):
            self.run_script(script, writer=writer)
        self.assertEqual(calls, ['q:vector'])
        self.assertFalse(any(e['kind'] == 'failure' for e in self.events()))
        report = beam.inspect_output(self.output)
        self.assertEqual((report['answers'], report['incomplete'], report['unattempted']), (1, 1, 1))

    def test_receipt_write_error_is_global_but_solver_errors_are_not(self):
        calls = []
        def factory(audit):
            def invoke(messages):
                calls.append('model')
                with patch.object(beam.Receipts, 'emit', side_effect=OSError('sink failed')):
                    audit.receipts.emit('decision', 0)
            return lambda text: [1, 0], invoke, lambda: None
        with self.assertRaises(beam.GlobalAuditFailure):
            beam.execute(self.binding, self.histories, self.questions, self.output, factory)
        self.assertEqual(calls, ['model'])
        self.assertFalse(any(e['kind'] == 'failure' for e in self.events()))
        self.assertEqual(beam.inspect_output(self.output)['incomplete'], 2)

    def test_malformed_outputs_have_distinct_diagnostics_and_no_actions(self):
        samples = ['{invalid JSON', json.dumps(action('node_search', query='filtered', page=0)),
                   json.dumps(action('answer', text='extra field', citations=[], extra=True))]
        for i, raw in enumerate(samples):
            with self.subTest(sample=i):
                self.output = self.root / f'malformed-{i}'
                def script(request):
                    if request['arm'] == 'vector':
                        return {'text': raw, 'finish_reason': 'stop'}
                    return envelope(action('insufficient', text='unknown'))
                report, seen = self.run_script(script)
                self.assertEqual(len(seen), 2)
                events = self.events()
                output = next(e for e in events if e['kind'] == 'model_output')
                self.assertEqual(output['result']['text'], raw)
                self.assertEqual(sum(e['kind'] == 'model_parse_failure' for e in events), 1)
                self.assertFalse(any(e['kind'] == 'model_failure' for e in events))
                failures = [e for e in events if e['kind'] == 'failure']
                self.assertEqual([e['status'] for e in failures], ['malformed_decision'])
                self.assertFalse(any(e['kind'] == 'action' and e['episode'] == 'q:vector'
                                     for e in events))
                self.assertEqual((report['insufficient'], report['operational_only']), (1, 1))
                self.assertNotIn(raw, json.dumps(report))

    def test_truncation_has_separate_diagnostic_and_cannot_answer(self):
        report, _ = self.run_script(lambda r: envelope(
            action('answer', text='truncated', citations=[]), finish='length'))
        events = self.events()
        self.assertEqual(sum(e['kind'] == 'completion_rejected' for e in events), 2)
        self.assertFalse(any(e['kind'] in ('action', 'model_parse_failure', 'model_failure')
                             for e in events))
        self.assertEqual((report['answers'], report['operational_only']), (0, 2))

    def test_interrupt_keeps_actual_records_and_never_reenters(self):
        def interrupt(r):
            raise KeyboardInterrupt('operator')
        with self.assertRaises(KeyboardInterrupt):
            self.run_script(interrupt)
        report = beam.inspect_output(self.output)
        self.assertEqual(report['status'], 'interrupted')
        self.assertEqual(report['incomplete'], 2)
        self.assertEqual(report['answers'], 0)
        self.assertEqual(report['operational_failures'], 0)
        with self.assertRaises(FileExistsError):
            beam.Audit(self.output, self.binding)

    def test_idempotent_replay_and_conflict(self):
        audit = beam.Audit(self.output, self.binding)
        event = {'episode': 'q:vector', 'index': 0, 'kind': 'seed', 'raw': 'private'}
        audit.write(event)
        audit.write(deepcopy(event))
        self.assertEqual(audit.db.execute('SELECT count(*) FROM events').fetchone()[0], 1)
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            audit.write({**event, 'raw': 'different'})
        self.assertTrue(audit.failed)
        audit.close()
        self.assertEqual(len(self.events()), 1)

    def test_uncertain_terminal_write_replays_identically_once(self):
        attempts = []
        def writer(audit, original, event):
            if event['kind'] == 'action' and event['episode'] == 'q:vector':
                attempts.append(encoded(event))
                original(event)
                if len(attempts) == 1:
                    raise KeyboardInterrupt('after durable acceptance')
                return
            original(event)
        with self.assertRaises(KeyboardInterrupt):
            self.run_script(lambda r: envelope(action('answer', text='submitted', citations=[])),
                            writer=writer)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], attempts[1])
        actions = [e for e in self.events() if e['kind'] == 'action']
        self.assertEqual(len(actions), 1)
        report = beam.inspect_output(self.output)
        self.assertEqual(report['status'], 'interrupted')
        self.assertEqual(report['answers'], 1)
        self.assertEqual(report['incomplete'], 1)

    def test_audit_commit_interrupt_reconciles_without_poisoning_sink(self):
        states = []
        def factory(audit):
            real = audit.db
            class InterruptAfterCommit:
                fired = False
                def __getattr__(self, name):
                    return getattr(real, name)
                def __enter__(self):
                    real.__enter__()
                    return self
                def __exit__(self, *args):
                    result = real.__exit__(*args)
                    events = [beam.strict_json(r[0]) for r in real.execute('SELECT raw FROM events')]
                    if not self.fired and any(e['kind'] == 'action' for e in events):
                        self.fired = True
                        raise KeyboardInterrupt('uncertain commit acknowledgement')
                    return result
            audit.db = InterruptAfterCommit()
            original = audit.write
            attempts = []
            def write(event):
                if event['kind'] == 'action':
                    attempts.append(encoded(event))
                try:
                    original(event)
                finally:
                    states.append(audit.failed)
            audit.write = write
            self.commit_attempts = attempts
            return lambda text: [1, 0], lambda messages: envelope(
                action('answer', text='private submitted', citations=[])), lambda: None
        with self.assertRaises(KeyboardInterrupt):
            beam.execute(self.binding, self.histories, self.questions, self.output, factory)
        self.assertFalse(any(states))
        self.assertEqual(len(self.commit_attempts), 2)
        self.assertEqual(self.commit_attempts[0], self.commit_attempts[1])
        report = beam.inspect_output(self.output)
        self.assertEqual((report['status'], report['answers'], report['incomplete']), ('interrupted', 1, 1))
        self.assertNotIn('private submitted', json.dumps(report))
        self.assertEqual(sum(e['kind'] == 'action' for e in self.events()), 1)

    def test_inspection_is_read_only_including_crash_and_partial_outputs(self):
        audit = beam.Audit(self.output, self.binding)
        audit.set_meta('status', 'running')
        during = beam.inspect_output(self.output)
        self.assertTrue(during['writer_active'])
        self.assertFalse(during['interrupted_output'])
        audit.close()  # Equivalent durable state to death between events.
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        after = beam.inspect_output(self.output)
        self.assertTrue(after['interrupted_output'])
        self.assertFalse(after['writer_active'])
        self.assertEqual(after['status'], 'incomplete')
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.iterdir()})
        partial = self.root / 'partial'
        partial.mkdir()
        self.assertEqual(beam.inspect_output(partial)['status'], 'incomplete_initialization')

    def test_crash_persistence_from_other_process(self):
        # Local standard-library child, not an agent, model or inference process.
        code = ('import os; from aobench.agentic_beam import Audit; '
                'a=Audit(os.environ["BEAM_TEST_OUTPUT"], {"schedule":["q:vector"]}); '
                'a.set_meta("status", "running"); '
                'a.write({"episode":"q:vector","index":0,"kind":"seed"}); os._exit(7)')
        result = subprocess.run([sys.executable, '-B', '-c', code],
                                env={**os.environ, 'BEAM_TEST_OUTPUT': str(self.output)},
                                capture_output=True)
        self.assertEqual(result.returncode, 7, result.stderr)
        report = beam.inspect_output(self.output)
        self.assertTrue(report['interrupted_output'])
        self.assertEqual(report['events'], 1)
        self.assertEqual(report['incomplete'], 1)

    def test_hot_journal_inspection_recovers_only_disposable_copy(self):
        code = '''
import os
from aobench.agentic_beam import Audit
a = Audit(os.environ['BEAM_TEST_OUTPUT'], {'schedule': ['q:vector']})
a.set_meta('status', 'running')
a.write({'episode': 'q:vector', 'index': 0, 'kind': 'seed'})
a.db.execute('PRAGMA cache_size=1')
a.db.execute('BEGIN IMMEDIATE')
for i in range(100):
    a.db.execute('INSERT INTO events VALUES (?,?,?)', ('uncommitted', i, b'x' * 32000))
os._exit(7)
'''
        result = subprocess.run([sys.executable, '-B', '-c', code],
                                env={**os.environ, 'BEAM_TEST_OUTPUT': str(self.output)},
                                capture_output=True)
        self.assertEqual(result.returncode, 7, result.stderr)
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        report = beam.inspect_output(self.output)
        self.assertEqual(report['events'], 1)
        self.assertTrue(report['interrupted_output'])
        self.assertTrue(report['inspection_recovered_copy'])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.iterdir()})

    def test_synthetic_qualification_is_separate_and_same_prompt(self):
        binding, histories, questions = beam.synthetic()
        self.assertEqual(binding['mode'], 'synthetic-qualification')
        seen = []
        def factory(audit):
            def invoke(messages):
                self.assertEqual(messages[0][1], beam.PROMPT)
                request = beam.strict_json(messages[1][1])
                seen.append(request)
                return envelope({'history': request['history'], 'op': 'insufficient', 'text': 'unknown'})
            return lambda text: [1] + [0] * 767, invoke, lambda: None
        report = beam.execute(binding, histories, questions, self.output, factory)
        self.assertEqual(report['insufficient'], 4)
        self.assertEqual(len(seen), 4)
        self.assertFalse(any('beam-' in r['episode'] for r in seen))

    def test_fictional_path_requires_retrieval_and_unsupported_question_abstains(self):
        binding, histories, questions = beam.synthetic()
        seen = []
        steps = {}
        def factory(audit):
            def invoke(messages):
                r = beam.strict_json(messages[1][1])
                self.assertEqual(messages[0][1], beam.PROMPT)
                seen.append(r)
                index = steps.get(r['episode'], 0)
                steps[r['episode']] = index + 1
                def op(name, **fields):
                    return {'history': r['history'], 'op': name, **fields}
                if r['episode'].startswith('synthetic-unsupported:'):
                    # Exhaust the small fictional source collection, including later pages.
                    route = ([op('search', query=r['question'], page=0),
                              op('search', query=r['question'], page=1)] if r['arm'] == 'vector' else
                             [op('node_search', query=r['question'], page=0),
                              op('node_search', query=r['question'], page=1)])
                    route += [op('open', passage_id=f'p{i}', page=0) for i in range(6)]
                    route += [op('insufficient', text='No birthday evidence in these sources.')]
                else:
                    route = ([op('search', query='copper key cedar room', page=0),
                              op('expand', passage_id='p0', page=1)] if r['arm'] == 'vector' else
                             [op('nodes_for_passage', passage_id='p0', page=0),
                              op('links', node_id='n0', direction='out', relation=None, page=0),
                              op('links', node_id='n4', direction='out', relation=None, page=0)])
                    route += [op('open', passage_id=f'p{i}', page=0) for i in (0, 4, 5)]
                    route += [op('answer', text='A violet box.', citations=['p0', 'p4', 'p5'])]
                chosen = route[index]
                if chosen['op'] == 'answer':
                    self.assertTrue({'p0', 'p4', 'p5'} <= set(r['opened_passages']))
                    self.assertIn('violet box', r['context'])
                elif chosen['op'] == 'insufficient':
                    self.assertEqual(set(r['opened_passages']), {f'p{i}' for i in range(6)})
                    self.assertNotIn('birthday', ''.join(
                        json.loads(line).get('response', {}).get('passage', {}).get('text', '')
                        for line in r['context'].splitlines()))
                return envelope(chosen)
            return lambda text: [1] + [0] * 767, invoke, lambda: None
        report = beam.execute(binding, histories, questions, self.output, factory)
        self.assertEqual((report['status'], report['answers'], report['insufficient']), ('complete', 2, 2))
        self.assertTrue(all([s['id'] for s in r['seed_candidates']] == ['p0', 'p1', 'p2', 'p3']
                            for r in seen))
        events = self.events()
        actions = [e for e in events if e['kind'] == 'action']
        vector_ops = {e['action']['op'] for e in actions if e['arm'] == 'vector'}
        graph_ops = {e['action']['op'] for e in actions if e['arm'] == 'graph'}
        self.assertTrue({'search', 'expand'} <= vector_ops)
        self.assertTrue({'node_search', 'nodes_for_passage', 'links'} <= graph_ops)
        self.assertTrue(any(e['action']['page'] == 1 for e in actions if 'page' in e['action']))


class ParseTests(unittest.TestCase):
    def request(self):
        return {'history': 'h', 'actions': {
            'open': ['history', 'op', 'passage_id', 'page'],
            'insufficient': ['history', 'op', 'text']}}

    def test_exact_object_refusals(self):
        samples = ['{} {}', '```json\n{}\n```', '[]', 'null', '', 'answer: text',
                   '{"op":"insufficient","history":"h","text":"x","text":"y"}',
                   '{"op":"open","history":"h","passage_id":"p0","page":NaN}',
                   '{"op":"open","history":"h","passage_id":"p0","page":1e999}',
                   '{"op":"open","history":"h","passage_id":"p0","page":true}',
                   '{"op":"open","history":"h","passage_id":"p0","page":-1}',
                   '{"op":"insufficient","history":"other","text":"x"}',
                   '{"op":"links","history":"h"}',
                   '{"op":"insufficient","history":"h","text":"x","extra":0}',
                   '{"op":"insufficient","history":"h","text":"x"']
        for text in samples:
            with self.subTest(text=text), self.assertRaises(ValueError):
                beam.parse_action(text, self.request())
        good = ' {"history":"h","op":"insufficient","text":"verbatim"} \n'
        self.assertEqual(beam.parse_action(good, self.request())['text'], 'verbatim')


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.snapshot = self.root / 'snapshot'
        self.snapshot.mkdir()
        self.selection_path = self.root / 'selection.json'
        self.selection = {'questions': [{'id': 'q', 'history': 'h', 'ability': 'test'}],
                          'source_cohort_sha256': '1' * 64,
                          'historical_manifest_sha256': {'build': '2' * 64},
                          'source_projection_sha256': {'transcripts': '3' * 64}}
        self.data = fixture()
        self.questions = [{'id': 'q', 'history': 'h', 'question': 'fictional question'}]
        self.manifest = {'version': 'agentic-beam-native-projection-v1',
                         'selection_sha256': '', 'historical_cohort_sha256': '1' * 64,
                         'historical_manifest_sha256': {'build': '2' * 64},
                         'embedding_digest': beam.EMBED_DIGEST, 'historical_edges': 'active',
                         'questions': {}, 'histories': [], 'totals': {},
                         'link_relation': 'native conversation_edge role in its stored direction',
                         'vector_encoding':
                             'exact binary16 values reconstructed from PostgreSQL halfvec text',
                         'source_projection_parent_sha256': {'transcripts': '3' * 64}}
        self.freeze()

    def write(self, path, value):
        raw = encoded(value)
        path.write_bytes(raw)
        return beam.sha(raw)

    def freeze(self):
        self.selection_sha = self.write(self.selection_path, self.selection)
        self.manifest['selection_sha256'] = self.selection_sha
        qsha = self.write(self.snapshot / 'questions.json', self.questions)
        hsha = self.write(self.snapshot / 'history.json', self.data)
        msha = self.write(self.snapshot / 'map.json', {'fictional': True})
        counts = {key: len(self.data[key]) for key in ('passages', 'nodes', 'links')}
        self.manifest['questions'] = {'file': 'questions.json', 'sha256': qsha, 'n': len(self.questions)}
        self.manifest['histories'] = [{'history': 'h', 'counts': counts,
                                      'snapshot': {'file': 'history.json', 'sha256': hsha},
                                      'source_map': {'file': 'map.json', 'sha256': msha},
                                      'historical_native_coverage_sha256': '4' * 64}]
        self.manifest['totals'] = counts.copy()
        self.seal()

    def seal(self):
        self.snapshot_sha = self.write(self.snapshot / 'manifest.json', self.manifest)

    def load(self):
        return beam.load_inputs(self.selection_path, self.selection_sha, self.snapshot, self.snapshot_sha,
                                expected_questions=1, expected_histories=1, abilities=1, dimension=2,
                                registered_sha=self.selection_sha,
                                registered_snapshot_sha=self.snapshot_sha)

    def test_small_injected_cohort_and_binding(self):
        binding, histories, questions = self.load()
        self.assertEqual(binding['schedule'], ['q:vector', 'q:graph'])
        self.assertEqual(histories['h'].id, 'h')
        self.assertEqual(questions, self.questions)
        self.assertEqual(binding['frozen_manifest'], self.manifest)
        with self.assertRaises(ValueError):
            beam.load_inputs(self.selection_path, self.selection_sha, self.snapshot, self.snapshot_sha)

    def test_each_hash_checked_before_inference(self):
        for path in (self.selection_path, self.snapshot / 'manifest.json', self.snapshot / 'history.json',
                     self.snapshot / 'questions.json', self.snapshot / 'map.json'):
            with self.subTest(path=path):
                raw = path.read_bytes()
                path.write_bytes(raw + b' ')
                with patch.object(beam.local, 'verify_profile', side_effect=AssertionError('no inventory')):
                    with self.assertRaises(ValueError):
                        self.load()
                path.write_bytes(raw)

    def test_registered_historical_bindings(self):
        for key, wrong in [('historical_cohort_sha256', '9' * 64),
                           ('historical_manifest_sha256', {'build': '9' * 64}),
                           ('source_projection_parent_sha256', {'transcripts': '9' * 64}),
                           ('embedding_digest', '9' * 64), ('selection_sha256', '9' * 64)]:
            with self.subTest(key=key):
                old = self.manifest[key]
                self.manifest[key] = wrong
                self.seal()
                with self.assertRaises(ValueError):
                    self.load()
                self.manifest[key] = old
                self.seal()

    def test_registered_snapshot_and_terminal_active_metadata(self):
        self.assertEqual(beam.SNAPSHOT_SHA,
                         '9577238a7b50ae86e83b6bf77066d103a9688f3717e83211e5586531f6c9a82c')
        with self.assertRaisesRegex(ValueError, 'snapshot manifest digest'):
            beam.load_inputs(self.selection_path, self.selection_sha, self.snapshot, self.snapshot_sha,
                             registered_sha=self.selection_sha)
        for wrong in (2, True, 'inactive', None):
            self.manifest['historical_edges'] = wrong
            self.seal()
            with self.assertRaisesRegex(ValueError, 'historical edge state'):
                self.load()
        self.manifest['historical_edges'] = 'active'
        self.seal()
        self.load()

    def test_exact_projection_semantics_are_required(self):
        expected = {'link_relation': 'native conversation_edge role in its stored direction',
                    'vector_encoding':
                        'exact binary16 values reconstructed from PostgreSQL halfvec text'}
        for key, literal in expected.items():
            for wrong in ('native', 'float-json-768', literal + ' ', '', None, True):
                with self.subTest(key=key, wrong=wrong):
                    self.manifest[key] = wrong
                    self.seal()
                    with self.assertRaisesRegex(ValueError, 'semantics'):
                        self.load()
            self.manifest[key] = literal
            self.seal()
        self.load()
        self.assertEqual(beam.SELECTION_SHA,
                         '335c7d401648c357c80e5aefd118c2e1ed19cbefa82ea88578fd8be9b2224600')

    def test_escape_symlink_and_directory_substitution(self):
        for name in ('../outside.json', str(self.root / 'outside.json')):
            self.manifest['histories'][0]['snapshot']['file'] = name
            self.seal()
            with self.assertRaises(ValueError):
                self.load()
        self.freeze()
        target = self.snapshot / 'history.json'
        saved = self.root / 'saved.json'
        target.rename(saved)
        target.symlink_to(saved)
        with self.assertRaises(OSError):
            self.load()
        target.unlink()
        saved.rename(target)
        folder = self.root / 'folder'
        folder.mkdir()
        (folder / 'history.json').write_bytes(target.read_bytes())
        (self.snapshot / 'alias').symlink_to(folder, target_is_directory=True)
        self.manifest['histories'][0]['snapshot']['file'] = 'alias/history.json'
        self.seal()
        with self.assertRaises(OSError):
            self.load()

    def test_duplicate_mismatched_questions_history_and_counts(self):
        for changes in ('question_history', 'question_id', 'duplicate_questions', 'foreign_history',
                        'duplicate_history', 'counts', 'totals', 'cross_history_row', 'extra_manifest'):
            with self.subTest(changes=changes):
                self.setUpVariant(changes)
                with self.assertRaises(ValueError):
                    self.load()

    def setUpVariant(self, change):
        self.data = fixture()
        self.questions = [{'id': 'q', 'history': 'h', 'question': 'fictional question'}]
        self.manifest.pop('extra', None)
        if change == 'question_history':
            self.questions[0]['history'] = 'other'
        elif change == 'question_id':
            self.questions[0]['id'] = 'other'
        elif change == 'duplicate_questions':
            self.questions *= 2
        elif change == 'cross_history_row':
            self.data['nodes'][0]['history'] = 'other'
        self.freeze()
        if change == 'foreign_history':
            self.manifest['histories'][0]['history'] = 'other'
        elif change == 'duplicate_history':
            self.manifest['histories'] *= 2
        elif change == 'counts':
            self.manifest['histories'][0]['counts']['nodes'] = 999
        elif change == 'totals':
            self.manifest['totals']['nodes'] = 999
        elif change == 'extra_manifest':
            self.manifest['extra'] = True
        self.seal()

    def test_profile_pin_grammar_no_inventory_or_inference(self):
        profile = self.root / 'profile.json'
        self.write(profile, {'model': beam.MODEL, 'digest': beam.MODEL_DIGEST})
        with patch.object(beam.local, 'verify_profile', side_effect=AssertionError('no inventory')):
            self.assertEqual(beam.pinned_profile(profile).family, 'gpt-oss')
            for wrong in ({'model': beam.MODEL, 'digest': '9' * 64},
                          {'model': 'different:latest', 'digest': beam.MODEL_DIGEST},
                          {'model': beam.MODEL, 'digest': beam.MODEL_DIGEST, 'reasoning_effort': 'none'}):
                self.write(profile, wrong)
                with self.assertRaises(ValueError):
                    beam.pinned_profile(profile)

    def test_cli_bad_preflight_never_enters_adapter(self):
        out = self.root / 'new-output'
        with patch.object(beam, 'guarded_adapters', side_effect=AssertionError('no adapter')):
            with redirect_stdout(io.StringIO()) as log:
                status = beam.main(['run', '--selection', str(self.selection_path),
                                    '--selection-sha', self.selection_sha,
                                    '--snapshot', str(self.snapshot), '--snapshot-sha', self.snapshot_sha,
                                    '--local-profile', str(self.root / 'missing'), '--output', str(out)])
        self.assertEqual(status, 1)
        self.assertFalse(out.exists())
        self.assertNotIn('fictional', log.getvalue())


if __name__ == '__main__':
    unittest.main()
