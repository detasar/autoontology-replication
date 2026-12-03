"""Fictional offline records only; no benchmark data or inference."""
import copy
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from aobench.artifacts import encoded
from aobench.memory_data import ABILITIES, REVISIONS

SPEC = importlib.util.spec_from_file_location(
    'agentic_beam_grades', Path(__file__).resolve().parents[1]/'analysis'/'agentic-beam-grades.py')
g = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g)


class GradesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cohort = self.root/'cohort'
        self.cohort.mkdir()
        ids = [f'beam-{i//2:04d}:q{i:02d}' for i in range(4)]
        self.queries = [{'id': key, 'scope': key.split(':')[0],
                         'question': f'Fictional question {i}'} for i, key in enumerate(ids)]
        gold = [{'id': q['id'], 'scope': q['scope'], 'category': ABILITIES[i % len(ABILITIES)],
                 'reference': 'Fictional reference', 'rubric': ['first and second', 'third']}
                for i, q in enumerate(self.queries)]
        hashes = {}
        for name, rows in (('queries', self.queries), ('gold', gold)):
            raw = b''.join(encoded(r) for r in rows)
            (self.cohort/(name+'.jsonl')).write_bytes(raw)
            hashes[name] = g.sha(raw)
        meta = {'dataset': 'beam', 'revision': REVISIONS['beam'], 'ids': ids,
                'scopes': sorted({q['scope'] for q in self.queries}), 'hashes': hashes}
        (self.cohort/'cohort.json').write_bytes(encoded(meta))
        selection = {'source_cohort_sha256': g.sha(encoded(meta)), 'source_projection_sha256': hashes,
                     'questions': [{'id': q['id'], 'history': q['scope'], 'ability': gold[i]['category']}
                                   for i, q in enumerate(self.queries)]}
        source = {'version': 1, 'cohort_sha256': g.sha(encoded(meta)), 'provenance': {}, 'entries': []}
        for q in self.queries:
            for n, rubric in enumerate(('first and second', 'third')):
                source['entries'].append({'atom': q['id']+f':n{n:03d}', 'rubric': rubric,
                    'mode': 'conjunction' if n == 0 else 'retained',
                    'conditions': ['first', 'second'] if n == 0 else ['third'],
                    'spans': [['first'], ['second']] if n == 0 else [['third']]})
        controls = [{'question': f'Fabricated control {i}', 'answer': 'fictional control answer',
                     'rubric': 'control', 'mode': 'retained', 'conditions': ['control'],
                     'expected': ['F']} for i in range(2)]
        seals = {'audit.sqlite3': 'a'*64, 'receipts.jsonl': 'b'*64}
        ledger = {'version': 'agentic-beam-grading-handoff-v1', 'files_sha256': seals,
                  'evidence_sha256': g.sha(encoded(seals)), 'rows': []}
        for i, q in enumerate(self.queries):
            for arm in g.ARMS:
                status = 'insufficient' if i == 1 else 'tool_error' if i == 3 else 'answered'
                reply = None if i == 3 else {'text': '  ' if i == 2 else
                    'I cannot establish that.' if i == 1 else f'exact fictional {arm} reply', 'citations': []}
                ledger['rows'].append({'episode': q['id']+':'+arm, 'raw_status': status,
                    'normalized_status': status, 'reply': reply, 'failure_stage': None,
                    'assigned_score': 0 if i == 3 else None})
        self.values = {'selection': selection, 'source-map': source, 'controls': controls, 'ledger': ledger}
        for key, value in self.values.items():
            (self.root/(key+'.json')).write_bytes(encoded(value))
        # Explicitly nonlive digests, no production policy overrides in CLI.
        self.policy = {key: g.sha(encoded(self.values[key])) for key in ('selection', 'source-map', 'controls')}
        self.policy.update(questions=4, atoms=8, controls_n=2)
        self.args = SimpleNamespace(cohort=self.cohort, selection=self.root/'selection.json',
            source_map=self.root/'source-map.json', controls=self.root/'controls.json',
            verified_ledger=self.root/'ledger.json', ledger_sha=g.sha(encoded(ledger)), output=self.root/'prepared')
        self.original = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def prepare(self):
        summary = g.prepare(self.args, policy=self.policy)
        self.manifest_sha = summary['manifest_sha256']
        return summary

    def returns(self):
        self.prepare()
        folder = self.root/'returns'
        folder.mkdir()
        _, hidden, batches = g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
        for name, bundle in batches.items():
            controls = {r['id']: r['expected'] for r in hidden['controls'][name]}
            rows = [{'id': job['id'], 'marks': controls.get(job['id'],
                     ['F', 'N'] if job['mode'] == 'conjunction' else ['P'])} for job in bundle['jobs']]
            (folder/name).write_bytes(encoded(rows))
        return SimpleNamespace(prepared=self.args.output, manifest_sha=self.manifest_sha,
                               returns=folder, output=self.root/'report.json')

    def rewrite(self, key, value, rebind=True):
        path = self.root/(key+'.json')
        path.write_bytes(encoded(value))
        if key == 'ledger':
            self.args.ledger_sha = g.sha(encoded(value))
        elif rebind:
            self.policy[key] = g.sha(encoded(value))

    def test_packets_blinding_seal_and_unchanged_inputs(self):
        summary = self.prepare()
        self.assertEqual(summary['real_jobs'], 8)
        self.assertEqual(summary['batches'], 4)
        manifest, hidden, batches = g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
        self.assertEqual(manifest['route'], {'provider': 'subscription-agent', 'model': 'gpt-6.1-terra', 'reasoning': 'high'})
        self.assertEqual(manifest['assignments'], 8)
        self.assertEqual(manifest['evidence_sha256'], self.values['ledger']['evidence_sha256'])
        self.assertEqual(manifest['program_sha256'], g.program_digests())
        self.assertIn('beam_recovery.py', manifest['program_sha256'])
        self.assert_question_sessions(hidden, batches)
        for path in self.args.output.rglob('*'):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)
        for name, batch in batches.items():
            self.assertEqual(len(batch['jobs']), 4)
            self.assertLessEqual(len(batch['jobs']), 64)
            self.assertEqual(len(hidden['controls'][name]), 2)
            for job in batch['jobs']:
                self.assertEqual(set(job), {'id', 'question', 'answer', 'rubric', 'mode', 'conditions'})
                self.assertTrue(g.hash_value(job['id']))
                self.assertNotIn('beam-', json.dumps(job))
        replies = {j['answer'] for b in batches.values() for j in b['jobs']}
        self.assertIn('I cannot establish that.', replies)
        self.assertIn('exact fictional graph reply', replies)
        self.assertNotIn('  ', replies)
        self.assertEqual({p: p.read_bytes() for p in self.original}, self.original)
        with self.assertRaises(FileExistsError):
            self.prepare()

    def test_aggregate_partial_credit_and_coverage(self):
        args = self.returns()
        g.report(args, policy=self.policy)
        result = json.loads(args.output.read_bytes())
        self.assertEqual(result['paired']['n'], 4)
        self.assertEqual(result['paired']['control'], .25)
        self.assertEqual(result['paired']['treatment'], .25)
        self.assertEqual(result['paired']['delta'], 0)
        self.assertEqual(result['paired']['seed'], 20261127)
        self.assertEqual(result['assigned'], {'vector': 4, 'graph': 4})
        for arm in g.ARMS:
            self.assertEqual(result['coverage'][arm], {'natural': 1, 'abstention': 1, 'blank': 1, 'operational': 1})
        self.assertEqual(result['controls']['matches'], 8)
        self.assertNotIn('Fictional', args.output.read_text())
        self.assert_public_confidential(args.output.read_text())
        self.assertEqual({p: p.read_bytes() for p in self.original}, self.original)


    def assert_public_confidential(self, text):
        for q in self.queries:
            self.assertNotIn(q['id'], text)
            self.assertNotIn(q['scope'], text)
            self.assertNotIn(q['question'], text)
        for row in self.values['ledger']['rows']:
            self.assertNotIn(row['episode'], text)
            if row['reply'] and row['reply']['text'].strip():
                self.assertNotIn(row['reply']['text'], text)
        for entry in self.values['source-map']['entries']:
            self.assertNotIn(entry['rubric'], text)

    def assert_question_sessions(self, hidden, batches):
        # Private IDs let this assertion cover repeated criteria and both arms
        # without adding question identifiers to the reviewer packets.
        real = {row['id']: row for row in hidden['rows'] if row['generated']}
        observed = []
        sizes = []
        for name, bundle in batches.items():
            controls = {row['id'] for row in hidden['controls'][name]}
            self.assertEqual(len(controls), 2)
            jobs = [job for job in bundle['jobs'] if job['id'] not in controls]
            qids = [real[job['id']]['question'] for job in jobs]
            self.assertEqual(len(qids), len(set(qids)))
            self.assertLessEqual(len(jobs), 62)
            sizes.append(len(jobs))
            observed.extend(job['id'] for job in jobs)
        self.assertCountEqual(observed, real)
        if sizes:
            self.assertGreater(min(sizes), 0)
            self.assertLessEqual(max(sizes) - min(sizes), 1)

    def test_all_empty_preparation_has_no_reviewer_sessions(self):
        ledger = copy.deepcopy(self.values['ledger'])
        for row in ledger['rows']:
            if row['reply'] is not None:
                row['reply']['text'] = '  '
        self.rewrite('ledger', ledger)
        summary = self.prepare()
        self.assertEqual(summary['real_jobs'], 0)
        self.assertEqual(summary['batches'], 0)
        manifest, hidden, batches = g.sealed(
            self.args.output, self.policy, manifest_sha=self.manifest_sha)
        self.assertEqual(manifest['assignments'], 8)
        self.assertEqual(len(hidden['rows']), 16)
        self.assertEqual(hidden['controls'], {})
        self.assertEqual(batches, {})
        self.assert_question_sessions(hidden, batches)
        returns = self.root/'empty-returns'
        returns.mkdir()
        args = SimpleNamespace(prepared=self.args.output, manifest_sha=self.manifest_sha,
                               returns=returns, output=self.root/'empty-report.json')
        g.report(args, policy=self.policy)
        report = json.loads(args.output.read_bytes())
        self.assertEqual(report['assigned'], {'vector': 4, 'graph': 4})
        self.assertEqual(report['paired']['control'], 0)
        self.assertEqual(report['paired']['treatment'], 0)
        for arm in g.ARMS:
            self.assertEqual(report['coverage'][arm],
                             {'blank': 3, 'operational': 1})
        self.assert_public_confidential(args.output.read_text())

    def test_report_requires_independent_manifest_digest(self):
        args = self.returns()
        for digest in (None, '', 'z'*64, '0'*64):
            args.manifest_sha = digest
            with self.assertRaises(ValueError):
                g.report(args, policy=self.policy)
            self.assertFalse(args.output.exists())
        args.manifest_sha = self.manifest_sha
        # A second internally valid preparation carries a different saved reply.
        ledger = copy.deepcopy(self.values['ledger'])
        ledger['rows'][0]['reply']['text'] = 'different fictional submitted reply'
        self.rewrite('ledger', ledger)
        self.args.output = self.root/'second-preparation'
        self.prepare()
        _, hidden, batches = g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
        self.assertNotEqual(args.manifest_sha, self.manifest_sha)
        args.prepared = self.args.output
        args.returns = self.root/'second-returns'
        args.returns.mkdir()
        for name, bundle in batches.items():
            controls = {r['id']: r['expected'] for r in hidden['controls'][name]}
            rows = [{'id': job['id'], 'marks': controls.get(job['id'],
                     ['F', 'N'] if job['mode'] == 'conjunction' else ['P'])} for job in bundle['jobs']]
            (args.returns/name).write_bytes(encoded(rows))
        valid = SimpleNamespace(prepared=args.prepared, returns=args.returns,
                                manifest_sha=self.manifest_sha, output=self.root/'second-valid-report.json')
        g.report(valid, policy=self.policy)
        with self.assertRaises(ValueError):
            g.report(args, policy=self.policy)
        self.assertFalse(args.output.exists())

    def test_unclosed_dispositions_rejected(self):
        for status in ('interrupted', 'absent', 'never_attempted'):
            for raw in (None, status):
                with self.subTest(status=status, raw=raw):
                    ledger = copy.deepcopy(self.values['ledger'])
                    ledger['rows'][-1].update(raw_status=raw, normalized_status=status,
                                             reply=None, failure_stage=None, assigned_score=None)
                    self.rewrite('ledger', ledger)
                    with self.assertRaises(ValueError):
                        self.prepare()
                    self.assertFalse(self.args.output.exists())

    def test_program_digest_changes_ids_and_rejects_old_returns(self):
        args = self.returns()
        first_manifest, first_hidden, first_batches = g.sealed(
            args.prepared, self.policy, manifest_sha=args.manifest_sha)
        simulated = dict(g.program_digests())
        simulated['agentic-beam-grades.py'] = g.sha(b'distinct fictional grading program bytes')
        self.assertNotEqual(simulated, first_manifest['program_sha256'])
        self.args.output = self.root/'program-variant-prepared'
        with mock.patch.object(g, 'program_digests', return_value=simulated):
            self.prepare()
            manifest, hidden, batches = g.sealed(
                self.args.output, self.policy, manifest_sha=self.manifest_sha)
            self.assertNotEqual(first_manifest['identity'], manifest['identity'])
            self.assertEqual(first_manifest['input_sha256'], manifest['input_sha256'])
            self.assertEqual(manifest['program_sha256'], simulated)
            self.assertTrue({r['id'] for r in first_hidden['rows']}.isdisjoint(
                            {r['id'] for r in hidden['rows']}))
            self.assertTrue({j['id'] for b in first_batches.values() for j in b['jobs']}.isdisjoint(
                            {j['id'] for b in batches.values() for j in b['jobs']}))
            # The new preparation has a valid independently supplied manifest,
            # but the previous grading-program revision's returns are stale.
            args.prepared, args.manifest_sha = self.args.output, self.manifest_sha
            with self.assertRaises(ValueError):
                g.report(args, policy=self.policy)
            self.assertFalse(args.output.exists())
            for name, bundle in batches.items():
                controls = {r['id']: r['expected'] for r in hidden['controls'][name]}
                rows = [{'id': job['id'], 'marks': controls.get(job['id'],
                         ['F', 'N'] if job['mode'] == 'conjunction' else ['P'])}
                        for job in bundle['jobs']]
                (args.returns/name).write_bytes(encoded(rows))
            self.assertEqual(g.report(args, policy=self.policy)['status'], 'COMPLETE')

    def test_completed_operational_dispositions_remain_zero(self):
        for status in sorted(g.STOPS):
            with self.subTest(status=status):
                ledger = copy.deepcopy(self.values['ledger'])
                ledger['rows'][-1].update(raw_status='decision_error' if status == 'malformed_decision' else status,
                    normalized_status=status, reply=None, assigned_score=0,
                    failure_stage='parsing' if status == 'malformed_decision' else
                                  'transport' if status == 'decision_error' else None)
                self.rewrite('ledger', ledger)
                self.args.output = self.root/status
                self.prepare()
                _, hidden, _ = g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
                self.assertEqual(hidden['rows'][-1]['coverage'], 'operational')
                self.assertEqual(hidden['rows'][-1]['assigned_score'], 0)

    def test_private_case_ledger_scores_seal_and_confidentiality(self):
        args = self.returns()
        args.private_case_ledger = self.root/'private-cases.json'
        with mock.patch.object(g, 'program_digests', return_value=g.program_digests()), \
                mock.patch.object(g, 'write_new', wraps=g.write_new) as publish:
            g.report(args, policy=self.policy)
        self.assertEqual([call.args[0] for call in publish.call_args_list],
                         [args.output, args.private_case_ledger])
        private = json.loads(args.private_case_ledger.read_bytes())
        public = json.loads(args.output.read_bytes())
        self.assertEqual(stat.S_IMODE(args.private_case_ledger.stat().st_mode), 0o600)
        self.assertEqual(private['manifest_sha256'], args.manifest_sha)
        self.assertEqual(private['returns_sha256'], public['evidence']['returns_sha256'])
        manifest, _, _ = g.sealed(args.prepared, self.policy, manifest_sha=args.manifest_sha)
        self.assertEqual(private['batches_sha256'], manifest['batches'])
        self.assertEqual(len(private['cases']), 4)
        for i, case in enumerate(private['cases']):
            self.assertEqual(case['qid'], self.queries[i]['id'])
            self.assertEqual(case['history'], self.queries[i]['scope'])
            self.assertEqual(case['ability'], self.values['selection']['questions'][i]['ability'])
            for arm in g.ARMS:
                self.assertEqual(case['arms'][arm]['score'], .5 if i < 2 else 0)
                self.assertEqual(case['arms'][arm]['coverage'],
                                 ('natural', 'abstention', 'blank', 'operational')[i])
        self.assert_public_confidential(args.output.read_text())
        for path in (args.output, args.private_case_ledger):
            text = path.read_text()
            self.assertNotIn('exact fictional', text)
            self.assertNotIn('I cannot establish that.', text)
            self.assertNotIn('first and second', text)
            self.assertNotIn('third', text)
        saved = {p: p.read_bytes() for p in (args.output, args.private_case_ledger)}
        with self.assertRaises(FileExistsError):
            g.report(args, policy=self.policy)
        self.assertEqual({p: p.read_bytes() for p in saved}, saved)
        args.output = self.root/'another-report.json'
        with self.assertRaises(FileExistsError):
            g.report(args, policy=self.policy)
        self.assertFalse(args.output.exists())

    def test_private_case_ledger_destinations_are_disjoint(self):
        args = self.returns()
        for target in (args.output, args.prepared/'cases.json', args.returns/'cases.json'):
            args.private_case_ledger = target
            with self.assertRaises(ValueError):
                g.report(args, policy=self.policy)
            self.assertFalse(args.output.exists())

    def test_private_case_ledger_case_alias_rejected_before_publication(self):
        args = self.returns()
        alias = self.root/'same-directory'
        alias.symlink_to(self.root, target_is_directory=True)
        for parent in (self.root, alias):
            with self.subTest(parent=parent.name):
                args.output = self.root/'report.json'
                args.private_case_ledger = parent/'Report.json'
                with self.assertRaises(ValueError):
                    g.report(args, policy=self.policy)
                self.assertFalse(args.output.exists())
                self.assertFalse(args.private_case_ledger.exists())

    def test_exact_original_marks(self):
        job = {'id': '0'*64, 'question': 'fiction', 'answer': 'fiction', 'rubric': 'one and two',
               'mode': 'conjunction', 'conditions': ['one', 'two']}
        self.assertEqual(g.marks_grade(['F', 'N'], job), .5)
        self.assertEqual(g.marks_grade(['F', 'F'], job), 1)
        self.assertEqual(g.marks_grade(['N', 'N'], job), 0)
        for marks in (['P', 'F'], ['F'], ['F', 'N', 'N'], {'c1': 'F', 'c2': 'N'}):
            with self.assertRaises(ValueError):
                g.marks_grade(marks, job)

    def test_scope_and_full_original_rubric_match(self):
        for change in ('history', 'ability', 'rubric', 'missing_atom', 'duplicate_qid'):
            with self.subTest(change=change):
                selection = copy.deepcopy(self.values['selection'])
                source = copy.deepcopy(self.values['source-map'])
                if change in ('history', 'ability'):
                    selection['questions'][0][change] = 'foreign'
                elif change == 'duplicate_qid':
                    selection['questions'][1] = selection['questions'][0]
                elif change == 'rubric':
                    source['entries'][0]['rubric'] = 'new criterion'
                else:
                    source['entries'].pop()
                self.rewrite('selection', selection)
                self.rewrite('source-map', source)
                with self.assertRaises(ValueError):
                    self.prepare()

    def test_strict_ledger_schedule_and_consistency(self):
        for change in ('missing', 'duplicate', 'reordered', 'foreign', 'reply', 'score', 'stage', 'seal'):
            with self.subTest(change=change):
                ledger = copy.deepcopy(self.values['ledger'])
                if change == 'missing':
                    ledger['rows'].pop()
                elif change == 'duplicate':
                    ledger['rows'][1] = ledger['rows'][0]
                elif change == 'reordered':
                    ledger['rows'].reverse()
                elif change == 'foreign':
                    ledger['rows'][0]['episode'] = 'foreign:vector'
                elif change == 'reply':
                    ledger['rows'][-1]['reply'] = {'text': 'invented', 'citations': []}
                elif change == 'score':
                    ledger['rows'][0]['assigned_score'] = 0
                elif change == 'stage':
                    ledger['rows'][0]['failure_stage'] = 'transport'
                else:
                    ledger['evidence_sha256'] = 'f'*64
                self.rewrite('ledger', ledger)
                with self.assertRaises(ValueError):
                    self.prepare()

    def test_cli_pins_and_reviewed_hash(self):
        with self.assertRaises(ValueError):
            g.prepare(self.args)  # Fictional hashes never pass the live path.
        self.args.ledger_sha = '0'*64
        with self.assertRaises(ValueError):
            self.prepare()

    def test_bad_returns_rejected(self):
        args = self.returns()
        path = next(args.returns.iterdir())
        original = path.read_bytes()
        rows = json.loads(original)
        variants = [rows[:-1], rows + [rows[0]], [{'id': 'f'*64, 'marks': ['F']}]+rows[1:],
                    [{'id': rows[0]['id'], 'marks': []}]+rows[1:], {'results': rows}]
        for value in variants:
            with self.subTest(value_type=type(value).__name__):
                path.write_bytes(encoded(value))
                with self.assertRaises(ValueError):
                    g.report(args, policy=self.policy)
                self.assertFalse(args.output.exists())
        path.unlink()
        with self.assertRaises(ValueError):
            g.report(args, policy=self.policy)
        path.write_bytes(original)
        (args.returns/'stale.json').write_bytes(original)
        with self.assertRaises(ValueError):
            g.report(args, policy=self.policy)

    def test_altered_sealed_files_and_permissions(self):
        self.prepare()
        paths = [self.args.output/'manifest.json', self.args.output/'unblinding-private.json',
                 self.args.output/'sources'/'ledger.json', next((self.args.output/'inputs').iterdir())]
        for path in paths:
            original = path.read_bytes()
            path.write_bytes(original+b' ')
            with self.assertRaises(ValueError):
                g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
            path.write_bytes(original)
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
            path.chmod(0o600)
        packet = paths[-1]
        original = packet.read_bytes()
        packet.unlink()
        target = self.root/'symlink-target'
        target.write_bytes(original)
        packet.symlink_to(target)
        with self.assertRaises(ValueError):
            g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)

    def test_stale_ids_and_equal_original_weights(self):
        args = self.returns()
        # A return with a foreign opaque assignment cannot be reused.
        path = next(args.returns.iterdir())
        result = json.loads(path.read_bytes())
        result[0]['id'] = g.sha(b'fictional stale preparation')
        path.write_bytes(encoded(result))
        with self.assertRaises(ValueError):
            g.report(args, policy=self.policy)
        rows, grades = [], {}
        for qid, count, score in (('one', 1, 1), ('two', 3, 0)):
            for arm in g.ARMS:
                for i in range(count):
                    key = f'{qid}-{arm}-{i}'
                    rows.append({'id': key, 'question': qid, 'history': 'fictional', 'ability': 'fictional',
                                 'arm': arm, 'coverage': 'natural', 'generated': True})
                    grades[key] = score
        aggregate = g.aggregate(rows, grades)
        self.assertEqual(g.contrast(aggregate)['control'], .5)

    def test_multiple_batches_are_bounded_and_deterministic(self):
        # Extend only the fictional original rubric; no live pin is relaxed.
        gold_path = self.cohort/'gold.jsonl'
        gold = [json.loads(line) for line in gold_path.read_bytes().splitlines()]
        source = copy.deepcopy(self.values['source-map'])
        source['entries'] = []
        for row in gold:
            row['rubric'] = ['third']*34
            for index in range(34):
                source['entries'].append({'atom': row['id']+f':n{index:03d}',
                    'rubric': 'third', 'mode': 'retained', 'conditions': ['third'], 'spans': [['third']]})
        gold_path.write_bytes(b''.join(encoded(r) for r in gold))
        meta_path = self.cohort/'cohort.json'
        meta = json.loads(meta_path.read_bytes())
        meta['hashes']['gold'] = g.sha(gold_path.read_bytes())
        meta_path.write_bytes(encoded(meta))
        selection = copy.deepcopy(self.values['selection'])
        selection['source_cohort_sha256'] = g.sha(encoded(meta))
        selection['source_projection_sha256'] = meta['hashes']
        source['cohort_sha256'] = selection['source_cohort_sha256']
        self.rewrite('selection', selection)
        self.rewrite('source-map', source)
        self.policy['atoms'] = 136
        self.prepare()
        first = g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha)
        self.assertEqual(first[0]['real_jobs'], 136)
        self.assertEqual(len(first[2]), 68)
        self.assert_question_sessions(first[1], first[2])
        keys = []
        for name, bundle in first[2].items():
            self.assertEqual(len(bundle['jobs']), 4)
            self.assertLessEqual(len(bundle['jobs'])-2, 62)
            self.assertEqual(len(first[1]['controls'][name]), 2)
            keys.extend(j['id'] for j in bundle['jobs'])
        self.assertEqual(len(keys), len(set(keys)))
        self.args.output = self.root/'second-preparation'
        self.prepare()
        self.assertEqual(first, g.sealed(self.args.output, self.policy, manifest_sha=self.manifest_sha))


if __name__ == '__main__':
    unittest.main()
