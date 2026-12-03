"""Fictional, offline source packet qualification; no benchmark text or inference."""
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from analysis import agentic_beam_stop_packets as packets
from aobench import agentic_beam as beam
from aobench import agentic_beam_evidence as evidence
from aobench.artifacts import encoded


def opened(source='native-secret', page=0, text='x' * 1000, total=2003, index=1):
    start = page * 1000
    return {'episode': 'q:vector', 'history': 'hidden-history', 'arm': 'vector',
            'index': index, 'kind': 'action',
            'action': {'op': 'open', 'history': 'hidden-history', 'passage_id': source, 'page': page},
            'response': {'passage': {'id': source, 'history': 'hidden-history', 'role': 'user',
                                     'timestamp': 'fictional\u2028time', 'text': text},
                         'page': page, 'start': start, 'end': start + len(text),
                         'total_chars': total, 'next_page': page + 1 if start + len(text) < total else None}}


def group(events, position=1, outcome='model_output', episode='q:vector'):
    context = ''.join(json.dumps({**e, 'episode': episode}, ensure_ascii=False) + '\n' for e in events)
    request = {'episode': episode, 'question': 'Fictional question?', 'context': context,
               'opened_pages': {'listed-but-not-visible': [0, 1]}}
    result = {'input': {'episode': '@decision:' + episode, 'index': (position - 1) * 3,
                        'kind': 'model_input', 'messages': [['system', 'inert'],
                                                          ['human', encoded(request).decode()]]}}
    if outcome is not None:
        result['outcome'] = {'episode': '@decision:' + episode, 'index': (position - 1) * 3 + 1,
                             'kind': outcome, 'result': {'text': 'malformed secret answer'}}
    return result


REQUIREMENTS = [{'rubric': 'Fictional exact criterion.', 'mode': 'retained',
                 'conditions': ['Fictional exact criterion.']}]


class PacketTests(unittest.TestCase):
    def build(self, groups, catalog=None):
        return packets.packet('q:vector', 'Fictional question?', REQUIREMENTS, groups,
                              {} if catalog is None else catalog)

    def test_reopen_first_joint_and_final_are_distinct(self):
        a, b, c = opened(), opened(page=1, text='é' * 1000), opened(page=2, text='A\u2028🙂')
        payload, private = self.build([group([a]), group([b], 2), group([a, b], 3),
                                       group([c], 4), group([b, c], 5), group([a, b], 6)])
        self.assertEqual(len(payload['first_exposure_groups']), 3)
        self.assertEqual(len(payload['visible_sets']), 5)
        first = payload['first_exposure_groups']
        self.assertEqual([p['pages'][0]['page'] for p in first], [0, 1, 2])
        self.assertEqual(first[2]['pages'][0]['text'], 'A\u2028🙂')
        self.assertEqual((first[2]['pages'][0]['start'], first[2]['pages'][0]['end']), (2000, 2003))
        self.assertEqual(private['decisions'][2]['visible_set'], private['last_input_set'])
        self.assertEqual(sorted(p['first_decision'] for p in private['pages'].values()), [1, 2, 4])
        sets = {row['id']: set(row['pages']) for row in payload['visible_sets']}
        self.assertEqual(len(sets[private['last_input_set']]), 2)
        self.assertEqual(len(private['last_input_pages']), 2)

    def test_no_metadata_catalog_graph_or_failed_open_exposure(self):
        graph = {'kind': 'action', 'action': {'op': 'node_search'},
                 'response': {'items': [{'text': 'graph-secret-label', 'citations': ['native-secret']}]}}
        seed = {'kind': 'seed', 'passages': [{'id': 'candidate-secret', 'text': 'candidate-label'}]}
        failed = opened()
        failed['response'] = {'status': 'invalid_operation', 'reason': 'out of range'}
        payload, _ = self.build([group([graph, seed, failed])])
        self.assertEqual(payload['first_exposure_groups'], [])
        self.assertEqual(len(payload['visible_sets']), 1)
        self.assertEqual(payload['visible_sets'][0]['pages'], [])
        for secret in ('graph-secret', 'candidate-secret', 'candidate-label', 'native-secret',
                       'listed-but-not-visible', 'malformed secret answer', 'vector', 'hidden-history'):
            self.assertNotIn(secret, encoded(payload).decode())

    def test_transport_failure_and_incomplete_input_do_not_count(self):
        for kind in ('model_failure', None):
            with self.subTest(kind=kind):
                payload, private = self.build([group([opened()], outcome=kind)])
                self.assertEqual(payload['first_exposure_groups'], [])
                self.assertEqual(payload['visible_sets'], [])
                self.assertIsNone(private['last_input_set'])
                self.assertEqual(private['last_input_pages'], [('hidden-history', 'native-secret', 0)])

    def test_confirmed_malformed_output_is_still_exposure(self):
        payload, private = self.build([group([opened()], position=4)])
        self.assertEqual(len(payload['first_exposure_groups']), 1)
        self.assertEqual(next(iter(private['pages'].values()))['first_decision'], 4)
        self.assertNotIn('malformed secret answer', encoded(payload).decode())

    def test_no_decision_and_empty_terminal_context(self):
        payload, private = self.build([])
        self.assertEqual(payload['visible_sets'], [])
        self.assertEqual(private['decisions'], [])
        self.assertIsNone(private['last_input_pages'])
        terminal = {'kind': 'action', 'action': {'op': 'answer', 'text': 'secret-final-answer'},
                    'response': {'status': 'answered'}}
        payload, _ = self.build([group([terminal])])
        self.assertNotIn('secret-final-answer', encoded(payload).decode())
        self.assertEqual(payload['visible_sets'][0]['pages'], [])

    def test_conflicting_bodies_metadata_and_boundaries_rejected(self):
        for mutate in (lambda e: e['response']['passage'].update(text='y' * 1000),
                       lambda e: e['response']['passage'].update(role='assistant'),
                       lambda e: e['response'].update(start=1),
                       lambda e: e['response'].update(end=999),
                       lambda e: e['response'].update(total_chars=999),
                       lambda e: e['response'].update(status='invalid_operation')):
            changed = opened()
            mutate(changed)
            with self.assertRaises(ValueError):
                self.build([group([opened()]), group([changed], 2)])
        catalog = {}
        self.build([group([opened()])], catalog)
        changed = opened()
        changed['response']['passage']['timestamp'] = 'changed'
        with self.assertRaises(ValueError):
            self.build([group([changed])], catalog)

    def test_question_and_context_episode_mismatch_rejected(self):
        item = group([opened()])
        request = beam.strict_json(item['input']['messages'][1][1])
        request['question'] = 'converted question'
        item['input']['messages'][1][1] = encoded(request).decode()
        with self.assertRaises(ValueError):
            self.build([item])


class PublicationTests(unittest.TestCase):
    """Mock only the expensive original-cohort gate; reconcile/lock get separate tests."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.run = self.root / 'run'
        self.run.mkdir()
        self.output = self.root / 'private'
        self.ledger = self.root / 'ledger.json'
        chosen = [{'id': f'fictional-{i}', 'history': 'hidden-history'} for i in range(41)]
        self.selection = {'questions': chosen, 'stop_audit_ids': [q['id'] for q in chosen[:40]]}
        self.questions = {q['id']: {'question': 'Fictional question?'} for q in chosen}
        self.requirements = {q['id']: deepcopy(REQUIREMENTS) for q in chosen}
        schedule = [q['id'] + ':' + arm for q in chosen for arm in ('vector', 'graph')]
        self.rows = [{'episode': ep, 'raw_status': None, 'normalized_status': 'never_attempted',
                      'reply': None, 'failure_stage': None, 'assigned_score': None} for ep in schedule]
        self.meta = {'binding': {'mode': 'benchmark', 'schedule': schedule}}
        self.events = []
        for ep in schedule:
            item = group([opened()], episode=ep)
            self.events.extend([item['input'], item['outcome']])
        self.seal = {'audit.sqlite3': 'a' * 64, 'receipts.jsonl': 'b' * 64}
        self.handoff = {'version': 'agentic-beam-grading-handoff-v1', 'files_sha256': self.seal,
                        'evidence_sha256': beam.sha(encoded(self.seal)), 'rows': self.rows}
        self.ledger.write_bytes(encoded(self.handoff))
        self.sha = beam.sha(self.ledger.read_bytes())
        self.calls = []

    def unchanged(self):
        self.calls.append('check')

    @contextmanager
    def sealed(self, run):
        self.calls.append('locked')
        yield self.run, self.meta, self.events, b'fictional', self.seal, self.unchanged
        self.calls.append('unlocked')

    def execute(self, unchanged=None):
        with patch.object(evidence, 'sealed_source', self.sealed), \
             patch.object(evidence, 'reconcile', return_value=(self.rows, {})), \
             patch.object(packets, 'original_inputs', return_value=(self.selection, self.questions,
                 self.requirements, {'fictional': 'c' * 64}, unchanged or self.unchanged)):
            return packets.prepare(self.run, self.root / 'cohort', self.root / 'source-map',
                                   self.ledger, self.sha, self.output)

    def test_registered_pairs_private_modes_exact_hashes_and_summary(self):
        with patch('socket.socket', side_effect=AssertionError('offline')):
            report = self.execute()
        self.assertEqual(report['packets'], 80)
        self.assertEqual(report['pairs'], 40)
        self.assertEqual(len(list(self.output.glob('*.json'))), 81)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        manifest_raw = (self.output / 'manifest.json').read_bytes()
        self.assertEqual(beam.sha(manifest_raw), report['manifest_sha256'])
        manifest = beam.strict_json(manifest_raw)
        self.assertEqual(manifest['files_sha256'], self.seal)
        self.assertEqual(manifest['verified_handoff'], self.handoff)
        self.assertEqual(self.calls[0], 'locked')
        self.assertEqual(self.calls[-1], 'unlocked')
        for name, private in manifest['packets'].items():
            path = self.output / name
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(beam.sha(path.read_bytes()), private['sha256'])
            self.assertNotIn('fictional-40:', private['episode'])
            payload = beam.strict_json(path.read_bytes())
            self.assertEqual(payload['requirements'], REQUIREMENTS)
            self.assertEqual(set(payload), {'id', 'question', 'requirements', 'first_exposure_groups', 'visible_sets'})
            for secret in ('native-secret', 'hidden-history', 'vector', 'graph', 'fictional-'):
                self.assertNotIn(secret, path.read_text())
        self.assertEqual(stat.S_IMODE((self.output / 'manifest.json').stat().st_mode), 0o600)
        self.assertEqual(set(report), {'packets', 'pairs', 'manifest_sha256', 'evidence_sha256', 'packets_sha256'})
        self.assertNotIn('fictional', encoded(report).decode())
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.iterdir()})

    def test_digest_rows_and_source_seal_rejection(self):
        for key in ('files_sha256', 'rows', 'evidence_sha256'):
            changed = deepcopy(self.handoff)
            changed[key] = {} if key != 'rows' else []
            self.ledger.write_bytes(encoded(changed))
            self.sha = beam.sha(self.ledger.read_bytes())
            with self.assertRaises(ValueError):
                self.execute()
            self.assertFalse(self.output.exists())
        self.ledger.write_bytes(encoded(self.handoff))
        self.sha = '0' * 64
        with self.assertRaises(ValueError):
            self.execute()
        self.assertFalse(self.output.exists())

    def test_input_mutation_rejects_and_retains_private_attempt(self):
        count = 0
        def changed():
            nonlocal count
            count += 1
            if count == 2:
                raise ValueError('changed')
        with self.assertRaises(ValueError):
            self.execute(changed)
        self.assertTrue((self.output / 'manifest.json').is_file())
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        self.assertTrue(self.ledger.is_file())

    def test_cli_suppresses_private_exception_text(self):
        args = ['--' + key + '=' + value for key, value in {
            'run': 'r', 'cohort': 'c', 'source-map': 's', 'verified-ledger': 'l',
            'ledger-sha': '0' * 64, 'output': 'o'}.items()]
        with patch.object(packets, 'prepare', side_effect=ValueError('private secret')), \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(packets.main(args), 1)
        self.assertEqual(json.loads(out.getvalue()), {'error': 'ValueError'})

    def test_failed_preparation_preserves_replacement_directory(self):
        count = 0
        moved = self.root / 'moved-private'
        sentinel = self.output / 'user-file'

        def replaced():
            nonlocal count
            count += 1
            if count == 2:
                self.output.rename(moved)
                self.output.mkdir()
                sentinel.write_bytes(b'fictional user content')
                raise ValueError('replaced destination')

        with self.assertRaisesRegex(ValueError, 'replaced destination'):
            self.execute(replaced)
        self.assertEqual(sentinel.read_bytes(), b'fictional user content')
        self.assertTrue((moved / 'manifest.json').is_file())
        self.assertTrue(self.ledger.is_file())


    def test_successful_preparation_rejects_replacement_during_write(self):
        moved = self.root / 'owned-private'
        sentinel = self.output / 'user-file'
        original = packets.write_private
        writes = 0

        def replaced(fd, name, value):
            nonlocal writes
            writes += 1
            if writes == 1:
                self.output.rename(moved)
                self.output.mkdir()
                sentinel.write_bytes(b'fictional user content')
            original(fd, name, value)

        with patch.object(packets, 'write_private', side_effect=replaced):
            with self.assertRaisesRegex(ValueError, 'destination replaced'):
                self.execute()
        self.assertEqual(list(self.output.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_bytes(), b'fictional user content')
        self.assertEqual(len(list(moved.glob('*.json'))), 81)
        self.assertEqual(stat.S_IMODE(moved.stat().st_mode), 0o700)

    def test_evidence_exit_failure_retains_private_attempt(self):
        original = self.sealed

        @contextmanager
        def rejected(run):
            with original(run) as source:
                yield source
            raise ValueError('final evidence verification failed')

        self.sealed = rejected
        with self.assertRaisesRegex(ValueError, 'final evidence verification failed'):
            self.execute()
        self.assertTrue((self.output / 'manifest.json').is_file())
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        self.assertTrue(self.ledger.is_file())

    def test_replacement_after_evidence_exit_is_rejected(self):
        original = self.sealed
        moved = self.root / 'owned-private'

        @contextmanager
        def replaced(run):
            with original(run) as source:
                yield source
            self.output.rename(moved)
            self.output.mkdir()
            (self.output / 'user-file').write_bytes(b'user sentinel')

        self.sealed = replaced
        with self.assertRaisesRegex(ValueError, 'destination replaced'):
            self.execute()
        self.assertEqual([p.name for p in self.output.iterdir()], ['user-file'])
        self.assertEqual((self.output / 'user-file').read_bytes(), b'user sentinel')
        self.assertTrue((moved / 'manifest.json').is_file())

    def test_missing_or_symlink_destination_is_preserved_on_rejection(self):
        for replacement in ('missing', 'symlink'):
            with self.subTest(replacement=replacement):
                moved = self.root / ('owned-' + replacement)
                user = self.root / ('user-' + replacement)
                user.mkdir()
                sentinel = user / 'sentinel'
                sentinel.write_bytes(b'user sentinel')
                count = 0

                def changed():
                    nonlocal count
                    count += 1
                    if count == 2:
                        self.output.rename(moved)
                        if replacement == 'symlink':
                            self.output.symlink_to(user, target_is_directory=True)

                with self.assertRaisesRegex(ValueError, 'destination missing|destination replaced'):
                    self.execute(changed)
                self.assertEqual(sentinel.read_bytes(), b'user sentinel')
                self.assertEqual(list(user.iterdir()), [sentinel])
                self.assertTrue((moved / 'manifest.json').is_file())
                if replacement == 'symlink':
                    self.assertTrue(self.output.is_symlink())
                    self.output.unlink()


class ReceiptIntegrationTests(unittest.TestCase):
    def test_real_receipt_pair_malformed_output_and_tampered_receipt(self):
        # Reuse only the existing fictional runtime fixture, never its tests.
        import importlib.util
        path = Path(__file__).with_name('test_agentic_beam_evidence.py')
        spec = importlib.util.spec_from_file_location('fictional_evidence_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fixture = module.EvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        original = beam.Decision.__init__

        def init(decision, audit, invoke):
            counts = {}
            def changed(messages):
                result = invoke(messages)  # original fixture emits successful transport receipts
                request = beam.strict_json(messages[1][1])
                n = counts.get(request['episode'], 0)
                counts[request['episode']] = n + 1
                if request['arm'] == 'vector':
                    result['text'] = json.dumps({'history': 'h', 'op': 'open',
                                                'passage_id': 'p0', 'page': 0}) if n == 0 else '{'
                return result
            original(decision, audit, changed)
        with patch.object(beam.Decision, '__init__', init):
            fixture.fixture(timestamp='fictional\u2028time')
        with evidence.sealed_source(fixture.output) as (_, meta, events, receipts, _, _):
            rows, _ = evidence.reconcile(meta, events, receipts)
            self.assertEqual(rows[0]['normalized_status'], 'malformed_decision')
            key = '@decision:q0:vector'
            groups = evidence.attempts([e for e in events if e['episode'] == key], key,
                                      'model_input', 'model_output', 'model_failure',
                                      {'model_parse_failure', 'completion_rejected'})
            payload, private = packets.packet('q0:vector', 'fictional secret question',
                                               REQUIREMENTS, groups, {})
            self.assertEqual(len(payload['first_exposure_groups']), 1)
            body = payload['first_exposure_groups'][0]['pages'][0]
            self.assertEqual(body['text'], 'fictional secret passage')
            self.assertEqual(body['timestamp'], 'fictional\u2028time')
            self.assertEqual(body['end'], len(body['text']))
            self.assertEqual(next(iter(private['pages'].values()))['first_decision'], 2)
        def unsuccessful(records):
            for record in records:
                if record['kind'] == 'decision' and record['status'] == 'ok':
                    record['status'] = 'failed'
            return records
        fixture.receipt_change(unsuccessful)
        with evidence.sealed_source(fixture.output) as (_, meta, events, receipts, _, _):
            with self.assertRaisesRegex(ValueError, 'invalid receipt window'):
                evidence.reconcile(meta, events, receipts)


class OriginalInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        cohort = root / 'cohort'
        cohort.mkdir()
        abilities = sorted(packets.ABILITIES)
        queries, gold, chosen, audit = [], [], [], []
        for i in range(200):
            history = f'fictional-{i // 10}'
            qid = history + f':q{i % 10:02d}'
            queries.append({'id': qid, 'scope': history, 'question': 'Exact fictional question?'})
            rubric = [f'Fictional criterion {i}-{j}.' for j in range(6 if i < 51 else 5)]
            gold.append({'id': qid, 'scope': history, 'category': abilities[i % 10], 'reference': 'Fictional reference.', 'rubric': rubric})
            chosen.append({'id': qid, 'history': history, 'ability': abilities[i % 10]})
            if i % 10 < 2:
                audit.append(qid)
        source = {'version': 1, 'provenance': {}, 'entries': []}
        for g in gold:
            for j, rubric in enumerate(g['rubric']):
                source['entries'].append({'atom': g['id'] + f':n{j:03d}', 'rubric': rubric,
                    'mode': 'retained', 'conditions': [rubric], 'spans': [[rubric]]})
        (cohort / 'queries.jsonl').write_bytes(b''.join(encoded(q) for q in queries))
        (cohort / 'gold.jsonl').write_bytes(b''.join(encoded(g) for g in gold))
        from aobench.memory_data import REVISIONS
        (cohort / 'cohort.json').write_bytes(encoded({
            'dataset': 'beam', 'revision': REVISIONS['beam'],
            'ids': [q['id'] for q in queries], 'scopes': sorted({q['scope'] for q in queries}),
            'hashes': {k: beam.sha((cohort / (k + '.jsonl')).read_bytes())
                       for k in ('queries', 'gold')}}))
        cohort_sha = beam.sha((cohort / 'cohort.json').read_bytes())
        source['cohort_sha256'] = cohort_sha
        source_path = root / 'source.json'
        source_path.write_bytes(encoded(source))
        selection = {'questions': chosen, 'stop_audit_ids': audit, 'source_cohort_sha256': cohort_sha,
                     'source_projection_sha256': {k: beam.sha((cohort / (k + '.jsonl')).read_bytes())
                                                  for k in ('queries', 'gold')}}
        selection_path = root / 'selection.json'
        selection_path.write_bytes(encoded(selection))
        self.cohort, self.source_path, self.selection_path = cohort, source_path, selection_path
        self.audit, self.gold = audit, gold

    def pins(self):
        from contextlib import ExitStack
        stack = ExitStack()
        stack.enter_context(patch.object(packets, 'SELECTION', self.selection_path))
        stack.enter_context(patch.object(beam, 'SELECTION_SHA', beam.sha(self.selection_path.read_bytes())))
        stack.enter_context(patch.object(packets, 'SOURCE_SHA', beam.sha(self.source_path.read_bytes())))
        return stack

    def test_original_atoms_exact_requirements_and_pinned_bytes(self):
        cohort, source_path, selection_path = self.cohort, self.source_path, self.selection_path
        audit, gold = self.audit, self.gold
        original = packets.load_projection

        def projection(path, kind):
            self.assertNotEqual(Path(path), cohort)
            self.assertEqual(stat.S_IMODE(Path(path).stat().st_mode), 0o700)
            for name in ('cohort.json', 'queries.jsonl', 'gold.jsonl'):
                self.assertEqual((Path(path) / name).read_bytes(), (cohort / name).read_bytes())
                self.assertEqual(stat.S_IMODE((Path(path) / name).stat().st_mode), 0o600)
            return original(path, kind)
        with patch.object(packets, 'SELECTION', selection_path), \
             patch.object(beam, 'SELECTION_SHA', beam.sha(selection_path.read_bytes())), \
             patch.object(packets, 'SOURCE_SHA', beam.sha(source_path.read_bytes())), \
             patch.object(packets, 'load_projection', side_effect=projection):
            selected, qs, requirements, seals, unchanged = packets.original_inputs(cohort, source_path)
            self.assertEqual(selected['stop_audit_ids'], audit)
            self.assertEqual(qs[audit[0]]['question'], 'Exact fictional question?')
            self.assertEqual(requirements[audit[0]][0], {
                'rubric': gold[0]['rubric'][0], 'mode': 'retained', 'conditions': [gold[0]['rubric'][0]]})
            self.assertEqual(set(requirements), set(audit))
            self.assertEqual(len(seals), 5)
            unchanged()
            (cohort / 'queries.jsonl').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                unchanged()
            with self.assertRaisesRegex(ValueError, 'projection seal mismatch'):
                packets.original_inputs(cohort, source_path)
        with patch.object(packets, 'SELECTION', selection_path):
            with self.assertRaisesRegex(ValueError, 'selection seal mismatch'):
                packets.original_inputs(cohort, source_path)


    def test_transient_original_substitution_cannot_change_no_decision_question(self):
        original = packets.load_projection
        path = self.cohort / 'queries.jsonl'
        captured = path.read_bytes()
        altered = captured.replace(b'Exact fictional question?', b'Altered fictional question?')
        calls = []

        def substituted(root, kind):
            # A transient swap used to evade the eventual unchanged check.
            path.write_bytes(altered)
            try:
                result = original(root, kind)
                calls.append(kind)
                return result
            finally:
                path.write_bytes(captured)

        with self.pins(), patch.object(packets, 'load_projection', side_effect=substituted):
            _, questions, requirements, _, unchanged = packets.original_inputs(self.cohort, self.source_path)
            unchanged()
        self.assertEqual(calls, ['queries', 'gold'])
        qid = self.audit[0]
        payload, private = packets.packet(qid + ':vector', questions[qid]['question'],
                                           requirements[qid], [], {})
        self.assertEqual(payload['question'], 'Exact fictional question?')
        self.assertEqual(private['decisions'], [])
        self.assertNotIn('Altered', encoded(payload).decode())


if __name__ == '__main__':
    unittest.main()
