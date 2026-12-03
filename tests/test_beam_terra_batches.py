"""Invented records only; no study artifacts, model transport, or live daemon."""
import contextlib
from collections import Counter
import copy
import io
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from analysis import beam_recovery as recovery
from analysis import beam_terra_batches as batches
from analysis import beam_verified_condition_judge as judge
from aobench.artifacts import digest, encoded, write_new
from aobench.memory_data import ABILITIES, REVISIONS
from aobench.scoring import prediction_snapshot


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.args = self.fixture(self.root, 4)

    def fixture(self, root, count):
        cohort, phase = root/'cohort', root/'phase'
        cohort.mkdir(); phase.mkdir()
        ids = [f'beam-{i % 2:04d}:q{i:03d}' for i in range(count)]
        queries = [{'id': key, 'scope': key.split(':')[0],
                    'question': f'Invented question {i}?'} for i, key in enumerate(ids)]
        gold = [{'id': q['id'], 'scope': q['scope'], 'category': ABILITIES[i % len(ABILITIES)],
                 'reference': 'Invented reference',
                 'rubric': ['first and second', 'third'] if i % 2 == 0 else ['third']}
                for i, q in enumerate(queries)]
        hashes = {}
        for kind, rows in (('queries', queries), ('gold', gold)):
            path = cohort/(kind+'.jsonl')
            path.write_bytes(b''.join(encoded(r) for r in rows))
            hashes[kind] = digest(path)
        write_new(cohort/'cohort.json', {'dataset': 'beam', 'revision': REVISIONS['beam'],
            'scopes': sorted({q['scope'] for q in queries}), 'ids': ids, 'hashes': hashes})
        common = {'version': 1, 'dataset': 'beam', 'cohort_sha256': digest(cohort/'cohort.json'),
                  'instrument_sha256': recovery.code_hash(), 'workers': 1}
        published = {}
        for arm in recovery.ARMS:
            answers, atoms = [], []
            for i, key in enumerate(ids):
                generated = i != 3 and not (i == 2 and arm == 'raw')
                answer = {'id': key, 'status': 'ok' if generated else 'transport_error', 'seconds': 1}
                if generated:
                    answer['answer'] = f'Invented saved {arm} answer {i}'
                answers.append(answer)
                for index, _ in enumerate(gold[i]['rubric']):
                    row = {'id': f'{key}:n{index:03d}', 'status': 'ok', 'seconds': 1,
                           'grade': .5 if generated else None}
                    if not generated:
                        row['generation_status'] = 'transport_error'
                    atoms.append(row)
            ah = self.journal(phase/('a-'+arm),
                {**common, 'operation': 'answer', 'arm': arm, 'ids': ids}, answers)
            jh = self.journal(phase/('j-'+arm),
                {**common, 'operation': 'judge', 'ids': [r['id'] for r in atoms],
                 'answer_snapshot': ah, 'judge_model': recovery.judge.BEAM_MODEL,
                 'reference_revision': recovery.judge.EVAL_REV, 'reference_sha256': None}, atoms)
            published['a-'+arm], published['j-'+arm] = ah, jh
        entries = []
        for g in gold:
            for index, rubric in enumerate(g['rubric']):
                conjunction = rubric == 'first and second'
                entries.append({'atom': f'{g["id"]}:n{index:03d}', 'rubric': rubric,
                    'mode': 'conjunction' if conjunction else 'retained',
                    'conditions': ['first', 'second'] if conjunction else [rubric],
                    'spans': [['first'], ['second']] if conjunction else [[rubric]]})
        values = {'source_map': {'version': 1, 'cohort_sha256': digest(cohort/'cohort.json'),
                    'provenance': {'kind': 'invented source verification'}, 'entries': entries},
                  'controls': [
                      {'question': 'Invented sentinel A?', 'answer': 'red and blue',
                       'rubric': 'red and blue', 'mode': 'conjunction',
                       'conditions': ['red', 'blue'], 'expected': ['F', 'F']},
                      {'question': 'Invented sentinel B?', 'answer': 'some', 'rubric': 'all',
                       'mode': 'retained', 'conditions': ['all'], 'expected': ['P']}],
                  'protocol': {'kind': 'invented protocol'},
                  'public_status': {'artifact_digests': published}}
        args = SimpleNamespace(cohort=cohort, phase=phase, run_root=root/'run', result_dir=root/'report')
        for key, value in values.items():
            path = root/(key+'.json')
            write_new(path, value)
            setattr(args, key, path)
            if key != 'public_status':
                setattr(args, ('source' if key == 'source_map' else key)+'_sha256', digest(path))
        return args

    def journal(self, root, manifest, rows):
        root.mkdir()
        write_new(root/'manifest.json', manifest)
        (root/'events.jsonl').write_bytes(b''.join(
            encoded({'id': r['id'], 'status': 'started'}) + encoded(r) for r in rows))
        return prediction_snapshot(root)[2]

    def load(self, path):
        return batches.read(path)

    def overwrite(self, path, value):
        path.write_bytes(encoded(value))

    def returns(self, real_marks=None):
        _, hidden, bundles = batches.sealed(self.args)
        for name, bundle in bundles.items():
            controls = {r['id']: r['expected'] for r in hidden['controls'][name]}
            rows = []
            for job in bundle['jobs']:
                marks = controls.get(job['id'])
                if marks is None:
                    marks = (real_marks(job) if real_marks else
                             ['F', 'N'] if job['mode'] == 'conjunction' else ['P'])
                rows.append({'id': job['id'], 'marks': marks})
            write_new(self.args.run_root/'returns'/name, rows)

    def first_return(self):
        return self.args.run_root/'returns'/'batch-01.json'

    def change_source(self, mutate):
        source = self.load(self.args.source_map)
        mutate(source)
        self.overwrite(self.args.source_map, source)
        self.args.source_sha256 = digest(self.args.source_map)

    def test_blinding_private_permissions_and_full_slot_coverage(self):
        with patch.object(judge.LocalTransport, '__init__', side_effect=AssertionError('no transport')):
            result = batches.prepare(self.args)
        manifest, hidden, bundles = batches.sealed(self.args)
        self.assertEqual(result['expected_real_jobs'], 8)
        self.assertEqual(manifest['atom_slots'], 12)
        self.assertEqual(manifest['question_slots'], 8)
        self.assertEqual(manifest['model'], 'gpt-6.1-terra')
        self.assertEqual(manifest['route']['reasoning'], 'high')
        for path in (self.args.run_root, self.args.run_root/'inputs', self.args.run_root/'returns'):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700)
        ids = set()
        for name, bundle in bundles.items():
            self.assertEqual(set(bundle), {'jobs'})
            self.assertEqual(len(bundle['jobs']), 10)
            for job in bundle['jobs']:
                self.assertEqual(set(job), judge.JOB_KEYS)
                self.assertRegex(job['id'], '^[0-9a-f]{64}$')
                self.assertNotIn(job['id'], ids)
                ids.add(job['id'])
            raw = encoded(bundle).decode()
            self.assertNotIn('beam-000', raw)
            self.assertNotIn('expected', raw)
            self.assertNotIn('provenance', raw)
            self.assertNotIn('grade', raw)
            self.assertEqual(len(hidden['controls'][name]), 2)
        self.assertEqual(len({r['id'] for r in hidden['rows']}), 12)
        self.assertEqual(batches.check(self.args)['missing_batches'], [1])

    def test_balanced_deterministic_rotation_and_per_batch_control_ids(self):
        folder = self.root/'large'
        folder.mkdir()
        args = self.fixture(folder, 80)
        first = batches.build(args)
        self.assertEqual(first, batches.build(args))
        manifest, hidden, bundles = first
        sizes = [len(b['jobs'])-2 for b in bundles.values()]
        self.assertEqual(len(sizes), (manifest['real_jobs']+61)//62)
        self.assertLessEqual(max(sizes), 62)
        self.assertLessEqual(max(sizes)-min(sizes), 1)
        seen = set()
        owners = {r['id']: r['question'] for r in hidden['rows']}
        for name, bundle in bundles.items():
            controls = hidden['controls'][name]
            for c in controls:
                self.assertNotIn(c['id'], seen)
                seen.add(c['id'])
            question_counts = Counter(owners[j['id']] for j in bundle['jobs'] if j['id'] in owners)
            self.assertLessEqual(max(question_counts.values()), 1)
        args.run_root = folder/'different-run'
        different = batches.build(args)
        self.assertNotEqual(manifest['run_identity_sha256'], different[0]['run_identity_sha256'])
        self.assertTrue({r['id'] for r in hidden['rows']}.isdisjoint(
            {r['id'] for r in different[1]['rows']}))

    def test_retained_and_conjunctive_scores_equal_original_weights(self):
        batches.prepare(self.args)
        self.returns()
        _, hidden, _ = batches.sealed(self.args)
        check, _, _, grades, _, _ = batches.inspect_returns(self.args)
        self.assertEqual(check['status'], 'COMPLETE')
        questions = batches.aggregate(hidden['rows'], grades)
        self.assertEqual([q['raw'] for q in questions], [.5, .5, 0, 0])
        self.assertEqual([q['ontology'] for q in questions], [.5, .5, .5, 0])
        batches.report(self.args)
        public = self.load(self.args.result_dir/'summary.json')
        self.assertEqual(public['all_assigned']['n'], 4)
        self.assertEqual(public['all_assigned']['delta'], .125)
        self.assertEqual(public['all_assigned']['better'], 1)
        self.assertEqual(public['all_assigned']['ties'], 3)
        self.assertEqual(public['both_generated_only']['n'], 2)
        self.assertEqual(public['both_generated_only']['delta'], 0)
        self.assertEqual(public['controls']['accepted_checks'], 2)
        self.assertEqual(public['generation']['raw']['accepted'], 2)
        self.assertEqual(public['generation']['raw']['failed'], 2)
        self.assertEqual(public['generation']['ontology']['accepted'], 3)
        self.assertEqual(public['generation']['ontology']['failed'], 1)
        self.assertEqual(public['covered_question_slots'], 8)
        self.assertEqual(sum(v['contribution_to_overall_delta'] for v in
                             public['by_generation_pattern'].values()), .125)
        self.assertEqual(public['half_weight_replacement']['0']['delta'], 0)
        self.assertEqual(public['half_weight_replacement']['1']['delta'], .25)
        for marker in ('Invented', 'beam-000', 'saved raw', 'rubric', 'question":'):
            self.assertNotIn(marker, (self.args.result_dir/'summary.json').read_text())
        for name, expected in public['evidence']['private_leaf_sha256'].items():
            self.assertEqual(digest(self.args.result_dir/name), expected)
        self.assertEqual(public['evidence']['return_sha256']['batch-01.json'], digest(self.first_return()))
        self.assertEqual(public['execution']['fresh_metered_api_calls'], 0)
        atoms = self.load(self.args.result_dir/'atoms-private.json')
        for atom in atoms:
            if atom['generated']:
                self.assertEqual(atom['grade'], atom['assigned_score'])
                self.assertEqual(atom['grade_source'], 'accepted_return')
            else:
                self.assertIsNone(atom['grade'])
                self.assertEqual(atom['assigned_score'], 0.0)
                self.assertEqual(atom['grade_source'], 'failed_generation_assigned_zero')

    def test_return_mutations_during_aggregation_prevent_complete(self):
        batches.prepare(self.args)
        self.returns()
        path = self.first_return()
        original = path.read_bytes()
        extra = path.with_name('batch-99.json')
        aggregate = batches.aggregate
        for mutation in ('removed', 'changed', 'extra'):
            with self.subTest(mutation=mutation):
                self.args.result_dir = self.root/('report-'+mutation)

                def mutate(*args, **kwargs):
                    result = aggregate(*args, **kwargs)
                    if mutation == 'removed':
                        path.unlink(missing_ok=True)
                    elif mutation == 'changed':
                        path.write_bytes(original+b'\n')
                    else:
                        extra.write_bytes(original)
                    return result

                with patch.object(batches, 'aggregate', side_effect=mutate):
                    with self.assertRaises((ValueError, FileNotFoundError)):
                        batches.report(self.args)
                self.assertFalse((self.args.result_dir/'summary.json').exists())
                path.write_bytes(original)
                extra.unlink(missing_ok=True)

    def test_return_mutation_after_private_leaves_prevents_complete(self):
        batches.prepare(self.args)
        self.returns()

        def publish(path, value):
            write_new(path, value)
            if path.name == 'questions-private.json':
                self.first_return().unlink()

        with patch.object(batches, 'write_new', side_effect=publish):
            with self.assertRaises(ValueError):
                batches.report(self.args)
        self.assertFalse((self.args.result_dir/'summary.json').exists())

    def test_deeply_nested_return_preserves_independent_batch_progress(self):
        folder = self.root/'large'
        folder.mkdir()
        self.args = self.fixture(folder, 80)
        batches.prepare(self.args)
        self.returns()
        intact = batches.check(self.args)
        # Python 3.13's JSON C parser can exceed the Python recursion limit.
        depth = 10000
        raw = b'['*depth+b'0'+b']'*depth
        with self.assertRaises(RecursionError):
            batches.decode(raw)
        self.first_return().write_bytes(raw)
        summary, _, _, grades, hashes, _ = batches.inspect_returns(self.args)
        self.assertEqual(summary['invalid_batches'], [1])
        self.assertEqual(summary['accepted_batches'], intact['accepted_batches']-1)
        self.assertGreater(summary['accepted_real_jobs'], 0)
        self.assertNotIn('batch-01.json', hashes)
        intact_ids = {job['id'] for name in hashes for job in
                      self.load(self.args.run_root/'inputs'/name)['jobs']}
        self.assertEqual(set(grades), intact_ids)
        with self.assertRaises(ValueError):
            batches.report(self.args)
        self.assertFalse(self.args.result_dir.exists())

    def test_new_directory_parent_sync_and_interruption(self):
        sync = batches.sync_directory
        with patch.object(batches, 'sync_directory', wraps=sync) as synced:
            batches.prepare(self.args)
            synced.assert_called_once_with(self.args.run_root.parent)
        self.returns()
        with patch.object(batches, 'sync_directory', side_effect=OSError('interrupted')) as synced:
            with self.assertRaises(OSError):
                batches.report(self.args)
            synced.assert_called_once_with(self.args.result_dir.parent)
        self.assertFalse((self.args.result_dir/'summary.json').exists())
        self.args.result_dir = self.root/'synced-report'
        with patch.object(batches, 'sync_directory', wraps=sync) as synced:
            batches.report(self.args)
            synced.assert_called_once_with(self.args.result_dir.parent)
        self.args.run_root = self.root/'interrupted-run'
        with patch.object(batches, 'sync_directory', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                batches.prepare(self.args)
        self.assertFalse((self.args.run_root/'manifest.json').exists())

    def test_new_marks_replace_pilot_marks_and_controls_never_enter_benchmark(self):
        batches.prepare(self.args)
        self.returns(lambda job: ['N']*len(job['conditions']))
        batches.report(self.args)
        public = self.load(self.args.result_dir/'summary.json')
        self.assertEqual(public['all_assigned']['control'], 0)
        self.assertEqual(public['all_assigned']['treatment'], 0)
        self.assertEqual(len(self.load(self.args.result_dir/'atoms-private.json')), 12)
        self.assertEqual(public['controls']['expected_marks'], {'F': 2, 'P': 1})
        self.assertEqual(public['controls']['expected_marks'], public['controls']['observed_marks'])

    def test_control_disagreement_is_diagnostic_and_preserves_evidence(self):
        batches.prepare(self.args)
        self.returns()
        _, _, hidden, grades, _, _ = batches.inspect_returns(self.args)
        original_scores = batches.aggregate(hidden['rows'], grades)
        path = self.first_return()
        original_digest = digest(path)
        rows = self.load(path)
        control = next(c for c in hidden['controls'][path.name]
                       if c['expected'] == ['P'])
        next(row for row in rows if row['id'] == control['id'])['marks'] = ['N']
        self.overwrite(path, rows)
        changed_digest = digest(path)
        self.assertNotEqual(changed_digest, original_digest)

        summary, _, _, grades, hashes, _ = batches.inspect_returns(self.args)
        self.assertEqual(summary['status'], 'COMPLETE')
        self.assertEqual(summary['accepted_batches'], summary['expected_batches'])
        self.assertEqual(summary['accepted_real_jobs'], summary['expected_real_jobs'])
        self.assertEqual(summary['invalid_batches'], [])
        self.assertEqual(summary['controls'], {
            'expected_checks': 2, 'observed_checks': 2, 'matches': 1, 'mismatches': 1,
            'expected_marks_for_observed_checks': {'F': 2, 'P': 1},
            'observed_marks': {'F': 2, 'N': 1}})
        self.assertEqual(hashes, {path.name: changed_digest})
        self.assertEqual(batches.aggregate(hidden['rows'], grades), original_scores)

        result = batches.report(self.args)
        public = self.load(self.args.result_dir/'summary.json')
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertEqual(public['status'], 'COMPLETE')
        self.assertEqual(public['all_assigned'], batches.contrasts(original_scores))
        self.assertEqual(public['atom_slots'], len(hidden['rows']))
        self.assertEqual(public['controls'], {
            'expected_checks': 2, 'accepted_checks': 2, 'matches': 1, 'mismatches': 1,
            'expected_marks': {'F': 2, 'P': 1}, 'observed_marks': {'F': 2, 'N': 1},
            'excluded_from_benchmark': True})
        self.assertEqual(public['evidence']['return_sha256'], hashes)
        self.assertEqual(digest(path), changed_digest)
        for name, expected in public['evidence']['private_leaf_sha256'].items():
            self.assertEqual(digest(self.args.result_dir/name), expected)
        self.assertEqual(result['summary_sha256'], digest(self.args.result_dir/'summary.json'))

    def test_atomic_return_acceptance_and_strict_parse(self):
        batches.prepare(self.args)
        self.returns()
        path = self.first_return()
        original = path.read_bytes()
        rows = json.loads(original)
        _, hidden, _ = batches.sealed(self.args)
        real = next(i for i, row in enumerate(rows) if row['id'] in
                    {r['id'] for r in hidden['rows']})
        controls = {c['id'] for c in hidden['controls'][path.name]}
        control = next(i for i, row in enumerate(rows) if row['id'] in controls)
        variants = [rows[:-1], rows+[rows[0]], rows+[{'id': 'f'*64, 'marks': ['N']}],
                    {'jobs': rows}, []]
        for index, changes in ((real, {'marks': []}), (real, {'marks': ['F', 'N', 'F']}),
                               (real, {'marks': ['PROSE']}), (real, {'marks': [True]}),
                               (real, {'extra': 'private'}), (control, {'marks': []})):
            changed = copy.deepcopy(rows)
            changed[index].update(changes)
            variants.append(changed)
        raw_variants = [encoded(v) for v in variants] + [b'not JSON',
            original.replace(b'"marks":', b'"marks":[],"marks":', 1),
            b'NaN', original+b' trailing prose']
        for raw in raw_variants:
            with self.subTest(variant=raw_variants.index(raw)):
                path.write_bytes(raw)
                summary, _, _, grades, _, _ = batches.inspect_returns(self.args)
                self.assertEqual(summary['invalid_batches'], [1])
                self.assertEqual(summary['accepted_real_jobs'], 0)
                self.assertEqual(grades, {})
                with self.assertRaises(ValueError):
                    batches.report(self.args)
                self.assertFalse(self.args.result_dir.exists())
        # Operator replacement of a quarantined malformed return restores this
        # same batch; no new preparation and no rescore of another batch.
        path.write_bytes(original)
        self.assertEqual(batches.check(self.args)['status'], 'COMPLETE')

    def test_conjunction_rejects_partial_and_retained_supports_half(self):
        for mode, rubric, conditions, marks, expected in (
                ('conjunction', 'a and b', ['a', 'b'], ['F', 'F'], 1),
                ('conjunction', 'a and b', ['a', 'b'], ['N', 'N'], 0),
                ('conjunction', 'a and b', ['a', 'b'], ['F', 'N'], .5),
                ('retained', 'a', ['a'], ['P'], .5),
                ('retained', ' a\t\n', [' a\t\n'], ['P'], .5)):
            job = {'id': 'a'*64, 'question': 'q', 'answer': 'a', 'rubric': rubric,
                   'mode': mode, 'conditions': conditions}
            self.assertEqual(batches.marks_grade(marks, job), expected)
            if mode == 'conjunction':
                with self.assertRaises(ValueError):
                    batches.marks_grade(['P', 'F'], job)

    def test_missing_extra_symlink_and_substituted_returns(self):
        batches.prepare(self.args)
        with self.assertRaises(ValueError):
            batches.report(self.args)
        self.returns()
        path = self.first_return()
        original = path.read_bytes()
        path.rename(path.with_name('batch-02.json'))
        summary = batches.check(self.args)
        self.assertEqual(summary['missing_batches'], [1])
        self.assertEqual(summary['extra_return_files'], 1)
        with self.assertRaises(ValueError):
            batches.report(self.args)
        path.with_name('batch-02.json').unlink()
        other = self.root/'foreign-return.json'
        other.write_bytes(original)
        path.symlink_to(other)
        self.assertEqual(batches.check(self.args)['invalid_batches'], [1])
        path.unlink()
        path.write_bytes(original)
        self.assertEqual(batches.check(self.args)['status'], 'COMPLETE')

    def test_immutable_seal_and_bound_inputs(self):
        batches.prepare(self.args)
        self.returns()
        root = self.args.run_root
        for path in (root/'manifest.json', root/'unblinding-private.json',
                     root/'inputs'/'batch-01.json', self.args.protocol,
                     self.args.public_status, self.args.source_map, self.args.controls):
            original = path.read_bytes()
            # Even semantically equal JSON cannot substitute different sealed bytes.
            path.write_bytes(original+b'\n')
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                batches.check(self.args)
            path.write_bytes(original)
        manifest = self.load(root/'manifest.json')
        for mutate in (lambda v: v.update(model='foreign'),
                       lambda v: v['route'].update(reasoning='low'),
                       lambda v: v.update(plan_sha256='0'*64),
                       lambda v: v['program_sha256'].update({'beam_terra_batches.py': '0'*64})):
            changed = copy.deepcopy(manifest)
            mutate(changed)
            self.overwrite(root/'manifest.json', changed)
            with self.assertRaises(ValueError):
                batches.check(self.args)
        self.overwrite(root/'manifest.json', manifest)
        before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
        batches.check(self.args)
        batches.report(self.args)
        after = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
        self.assertEqual(before, after)
        with self.assertRaises(FileExistsError):
            batches.prepare(self.args)
        with self.assertRaises(FileExistsError):
            batches.report(self.args)

    def test_source_map_constraints(self):
        original = self.args.source_map.read_bytes()
        mutations = [lambda s: s['entries'].pop(),
            lambda s: s['entries'].append(s['entries'][0]),
            lambda s: s['entries'][0].update(atom='foreign'),
            lambda s: s['entries'][0].update(rubric='changed original'),
            lambda s: s['entries'][0].update(conditions=['first', 'first']),
            lambda s: s['entries'][0].update(conditions=['first', ' first\t\n']),
            lambda s: s['entries'][0].update(conditions=['first second', 'first\t  second']),
            lambda s: s['entries'][0].update(conditions=['first']),
            lambda s: s['entries'][0].update(conditions=['first', ' ']),
            lambda s: s['entries'][0].update(spans=[['missing substring'], ['second']]),
            lambda s: s['entries'][0].update(spans=[[], ['second']]),
            lambda s: s['entries'][0].update(spans=[['first']]),
            lambda s: s['entries'][1].update(conditions=['rewritten retained']),
            lambda s: s.update(cohort_sha256='f'*64),
            lambda s: s.update(version=True)]
        for index, mutate in enumerate(mutations):
            self.args.source_map.write_bytes(original)
            self.change_source(mutate)
            with self.subTest(index=index), self.assertRaises(ValueError):
                batches.prepare(self.args)
            self.assertFalse(self.args.run_root.exists())

    def test_control_and_protocol_validation(self):
        original = self.args.controls.read_bytes()
        controls = json.loads(original)
        variants = [controls[:1], [controls[0], controls[0]],
                    [controls[0], {**controls[0], 'expected': ['N', 'N']}],
                    [{**controls[0], 'id': 'forbidden'}, controls[1]],
                    [{**controls[0], 'expected': ['P', 'F']}, controls[1]],
                    [{**controls[0], 'question': 'Invented question 0?'}, controls[1]]]
        for value in variants:
            self.overwrite(self.args.controls, value)
            self.args.controls_sha256 = digest(self.args.controls)
            with self.assertRaises(ValueError):
                batches.prepare(self.args)
        self.args.controls.write_bytes(original)
        self.args.controls_sha256 = digest(self.args.controls)
        self.overwrite(self.args.protocol, [])
        self.args.protocol_sha256 = digest(self.args.protocol)
        with self.assertRaises(ValueError):
            batches.prepare(self.args)

    def test_public_frozen_digest_mismatch_and_generation_snapshot_change(self):
        original = self.args.public_status.read_bytes()
        status = json.loads(original)
        status['artifact_digests']['a-raw']['predictions_sha256'] = '0'*64
        self.overwrite(self.args.public_status, status)
        with self.assertRaises(ValueError):
            batches.prepare(self.args)
        self.args.public_status.write_bytes(original)
        batches.prepare(self.args)
        path = self.args.phase/'a-raw'/'events.jsonl'
        path.write_bytes(path.read_bytes().replace(b'Invented saved', b'changed saved'))
        with self.assertRaises(ValueError):
            batches.check(self.args)

    def test_disjoint_paths_and_recovery_reverse_compatibility(self):
        before = recovery.frozen(self.args.cohort, self.args.phase)
        phase_bytes = {p: p.read_bytes() for p in self.args.phase.rglob('*') if p.is_file()}
        root = self.args.run_root
        for output in (self.args.phase/'new', self.args.cohort/'new', self.root,
                       self.args.controls, self.args.source_map/'new'):
            self.args.run_root = output
            with self.assertRaises(ValueError):
                batches.prepare(self.args)
        self.args.run_root = root
        batches.prepare(self.args)
        self.returns()
        for output in (root/'report', self.args.phase/'report', self.args.cohort/'report',
                       self.root, self.args.protocol/'report'):
            self.args.result_dir = output
            with self.assertRaises(ValueError):
                batches.report(self.args)
        self.assertEqual(before, recovery.frozen(self.args.cohort, self.args.phase))
        self.assertEqual(phase_bytes, {p: p.read_bytes() for p in phase_bytes})
        with self.assertRaises(ValueError):
            recovery.disjoint(root/'child', root)

    def test_cli_help_and_safe_error(self):
        for command in ('prepare', 'check', 'report'):
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream), self.assertRaises(SystemExit) as exit_:
                batches.main([command, '--help'])
            self.assertEqual(exit_.exception.code, 0)
            for option in ('--cohort', '--phase', '--public-status', '--source-map',
                           '--source-sha256', '--controls', '--protocol', '--run-root'):
                self.assertIn(option, stream.getvalue())
        argv = ['check']
        for key in ('cohort', 'phase', 'public_status', 'source_map', 'source_sha256',
                    'controls', 'controls_sha256', 'protocol', 'protocol_sha256', 'run_root'):
            argv += ['--'+key.replace('_', '-'), str(getattr(self.args, key))]
        stream = io.StringIO()
        with patch.object(batches, 'check', side_effect=ValueError('PRIVATE ANSWER CONTENT')):
            with contextlib.redirect_stdout(stream):
                code = batches.main(argv)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()), {'status': 'error', 'error_type': 'ValueError'})


if __name__ == '__main__':
    unittest.main()
