"""Synthetic frozen artifacts only; no dataset, runtime, or model calls."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis.memory_reports import main, report, privacy_exclusions
from aobench.artifacts import digest, encoded, write_new
from aobench.compare import compare
from aobench.memory_data import ABILITIES
from aobench.memory_judge import AMA_REV, EVAL_REV
from aobench.memory_native import scope_name
from aobench.scoring import prediction_snapshot

RECEIPTS = Path(__file__).resolve().parents[1]/'analysis'/'measure-model-receipts.py'
spec = importlib.util.spec_from_file_location('receipts_report', RECEIPTS)
receipts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receipts)


class MemoryReportsTests(unittest.TestCase):
    def fixture(self, root, dataset='beam', *, missing_index=1,
                failure_status='transport_error', credit=1, category=None):
        cohort, phase = root/'cohort', root/'phase'
        cohort.mkdir(); phase.mkdir()
        scopes = [f'{dataset}-{i:04d}' for i in range(2)]
        ids = [s+':q00' for s in scopes]
        write_new(cohort/'cohort.json', {'dataset': dataset, 'scopes': scopes, 'ids': ids})
        sha = digest(cohort/'cohort.json')
        proof = root/'proof.json'
        write_new(proof, {dataset: {'manifest_sha256': sha, 'history_count': 2, 'assigned_questions': 2,
                                   'quarantined_fields_by_history': {scopes[0]: 1} if dataset == 'beam' else {}}})
        common = {'cohort_sha256': sha, 'dataset': dataset, 'instrument_sha256': 'f'*64,
                  'catalog': {'private': 'RAW_SENTINEL', 'path': str(root)}, 'reader_model': 'test', 'embedding_digest': 'e'*64,
                  'known_cap': '64', 'window_chars': 12000,
                  'scope_names': {s: scope_name(sha, s) for s in scopes}}
        def journal(name, manifest, rows):
            path = phase/name; path.mkdir()
            write_new(path/'manifest.json', manifest)
            events = []
            for row in rows:
                events.append({'id': row['id'], 'status': 'started'})
                if row['status'] != 'started':
                    events.append(row)
            (path/'events.jsonl').write_bytes(b''.join(encoded(r) for r in events))
            return prediction_snapshot(path)[2]
        coverage = {'physical_turns': 3, 'nodes': 2, 'edges': 1,
                    'embeddings': {'conversation': 3, 'conversation_semantic': 2, '1hop_pathes': 1},
                    'graph': 'RAW_SENTINEL'}
        build = journal('build', {**common, 'operation': 'build', 'ids': scopes, 'arm': None},
                        [{'id': s, 'status': 'ok', 'seconds': 1, 'coverage': coverage} for s in scopes])
        write_new(phase/'build'/'accepted.json', {'manifest_sha256': build['run_manifest_sha256'], 'physical_catalog': 'private'})
        outcomes = []
        for arm in ('raw', 'ontology'):
            retrieval = {'context_chars': 100 if arm == 'raw' else 200, 'budget_chars': 16000,
                         'original_turns': 1, 'graph_only_hits': 0, 'graph_selected': 0,
                         'raw_vector_hits': 1, 'graph_hits': 0, 'vector_fallback': True,
                         'raw_text': 'RAW_SENTINEL'}
            answers = [{'id': key, 'status': 'ok', 'seconds': 2, 'answer': 'RAW_SENTINEL', 'retrieval': retrieval}
                       if i != missing_index else
                       {'id': key, 'status': failure_status, 'seconds': 3, 'error': 'RAW_SENTINEL'}
                       for i, key in enumerate(ids)]
            ah = journal('a-'+arm, {**common, 'operation': 'answer', 'arm': arm, 'ids': ids, 'build_snapshot': build}, answers)
            write_new(phase/('a-'+arm)/'accepted.json', {'physical_catalog': 'private', 'manifest_sha256': ah['run_manifest_sha256']})
            atom_ids = [k+':n000' for k in ids]
            journal('j-'+arm, {**common, 'operation': 'judge', 'ids': atom_ids, 'answer_snapshot': ah,
                              'judge_model': 'fixed',
                              'reference_revision': EVAL_REV if dataset == 'beam' else AMA_REV,
                              'reference_sha256': None if dataset == 'beam' else 'a'*64},
                    [{'id': key, 'status': 'ok', 'seconds': 1, 'grade': credit} if i != missing_index else
                     {'id': key, 'status': 'ok', 'seconds': 0, 'grade': None, 'generation_status': failure_status}
                     for i, key in enumerate(atom_ids)])
            label = category if category is not None else (ABILITIES[0] if dataset == 'beam' else 'A')
            items = [{'id': k, 'cluster': s, 'category': label, 'score': credit if i != missing_index else None,
                      'status': 'graded' if i != missing_index else 'missing_grade', 'rubric_count': 1,
                      'atom_statuses': {'ok': 1} if i != missing_index else {'missing_generation': 1},
                      'lexical_f1': .25 if dataset == 'ama' and i != missing_index else None}
                     for i, (k, s) in enumerate(zip(ids, scopes))]
            summary = {**ah, 'arm': arm, 'dataset': dataset, 'cohort_sha256': sha, 'ids': ids, 'planned': 2,
                       'judged': 1, 'missed': 1, 'attempted': 2, 'generated': 1, 'status': 'PARTIAL',
                       'judge_model': 'fixed', 'metric': 'BEAM_atomic_credit' if dataset == 'beam' else 'AMA_binary_authors_criteria_OpenAI_alternative'}
            outcome = {'items': items, 'summary': summary}
            write_new(phase/('j-'+arm)/'outcomes.json', outcome); outcomes.append(outcome)
        write_new(phase/'paired.json', compare(*outcomes, [{'id': k, 'cluster': s} for k, s in zip(ids, scopes)]))
        return cohort, phase, proof

    def test_safe_export_and_assigned_zero_sensitivity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            args = self.fixture(root)
            result = report(*args)
            self.assertEqual(set(result), {'version', 'dataset', 'status', 'cohort_sha256', 'privacy_proof_sha256',
                                          'proof_manifest_sha256', 'estimand', 'build', 'arms', 'primary_paired',
                                          'secondary_no_whole_quarantine', 'frozen_artifacts'})
            self.assertEqual(result['build']['total'], {'physical_turns': 6, 'nodes': 4, 'edges': 2,
                                                       'embeddings': {'conversation': 6, 'conversation_semantic': 4, '1hop_pathes': 2}})
            self.assertEqual(result['arms']['raw']['scores'], {'assigned': 2, 'observed': 1, 'assigned_mean_failures_zero': .5, 'observed_mean': 1})
            self.assertEqual(result['arms']['raw']['successful_query_seconds'], {'n': 1, 'p50': 2, 'p95_nearest_rank': 2})
            self.assertEqual(result['arms']['ontology']['retrieval']['graph_empty_vector_fallback_rate'], 1)
            self.assertEqual(result['primary_paired']['n'], 2)
            self.assertEqual(result['secondary_no_whole_quarantine']['paired']['n'], 1)
            self.assertEqual(result['secondary_no_whole_quarantine']['paired']['control'], 0)
            self.assertEqual(result['secondary_no_whole_quarantine']['paired']['treatment'], 0)
            self.assertEqual(result['secondary_no_whole_quarantine']['status'], 'PARTIAL')
            self.assertEqual(set(result['build']['per_history']), {'beam-0000', 'beam-0001'})
            self.assertEqual(set(result['arms']['raw']['per_history']), {'beam-0000', 'beam-0001'})
            self.assertEqual(set(result['arms']['raw']['per_ability']), {ABILITIES[0]})
            public = json.dumps(result)
            for forbidden in ('RAW_SENTINEL', str(root)):
                self.assertNotIn(forbidden, public)
            forbidden_keys = {'private', 'provider_id', 'answer', 'rubric', 'prompt', 'question',
                              'reference', 'raw_text', 'graph', 'error', 'sql', 'path'}
            def check_keys(value):
                if isinstance(value, dict):
                    self.assertFalse(set(value) & forbidden_keys)
                    for child in value.values():
                        check_keys(child)
                elif isinstance(value, list):
                    for child in value:
                        check_keys(child)
            check_keys(result)
            output = root/'public.json'
            argv = [v for pair in zip(('--cohort', '--phase-run', '--privacy-proof', '--output'), (*args, output)) for v in map(str, pair)]
            self.assertEqual(main(argv), 0)
            before = output.read_bytes()
            exported = json.loads(before)
            self.assertEqual(exported, result)
            check_keys(exported)
            for forbidden in ('RAW_SENTINEL', str(root)):
                self.assertNotIn(forbidden, before.decode())
            self.assertEqual(main(argv), 1)
            self.assertEqual(output.read_bytes(), before)

    def test_ama_without_quarantine_has_no_sensitivity(self):
        with tempfile.TemporaryDirectory() as d:
            result = report(*self.fixture(Path(d), 'ama'))
            self.assertNotIn('secondary_no_whole_quarantine', result)
            self.assertEqual(result['arms']['raw']['supplementary_lexical_f1'], {'n': 1, 'mean': .25})
            self.assertEqual(set(result['arms']['raw']['per_ability']), {'A'})
            self.assertEqual(set(result['arms']['raw']['per_history']), {'ama-0000', 'ama-0001'})

    def test_full_beam_proof_before_journals(self):
        scopes = [f'beam-{i:04d}' for i in range(20)]
        ids = [s+f':q{i:02d}' for s in scopes for i in range(20)]
        exclusions = {'beam-0001': 35, 'beam-0002': 6, 'beam-0003': 1, 'beam-0019': 2}
        meta = {'dataset': 'beam', 'scopes': scopes, 'ids': ids,
                'mask_counts': {'quarantined_fields': 44, 'email': 62}}
        proof = {'manifest_sha256': 'a'*64, 'history_count': 20, 'assigned_questions': 400,
                 'quarantined_fields_by_history': exclusions, 'mask_counts': meta['mask_counts']}
        self.assertEqual(privacy_exclusions(meta, proof, 'a'*64), exclusions)
        for mutation in ('missing', 'empty', 'substituted', 'sum', 'mask', 'manifest', 'assignment'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as d:
                root = Path(d); cohort = root/'cohort'; cohort.mkdir()
                changed_meta = json.loads(json.dumps(meta))
                changed_proof = json.loads(json.dumps(proof))
                if mutation == 'missing':
                    del changed_proof['quarantined_fields_by_history']
                elif mutation == 'empty':
                    changed_proof['quarantined_fields_by_history'] = {}
                elif mutation == 'substituted':
                    changed_proof['quarantined_fields_by_history']['beam-0004'] = changed_proof['quarantined_fields_by_history'].pop('beam-0003')
                elif mutation == 'sum':
                    changed_proof['quarantined_fields_by_history']['beam-0001'] -= 1
                elif mutation == 'mask':
                    changed_proof['mask_counts']['email'] -= 1
                elif mutation == 'assignment':
                    changed_meta['ids'][0] = 'beam-0001:q20'
                write_new(cohort/'cohort.json', changed_meta)
                changed_proof['manifest_sha256'] = 'b'*64 if mutation == 'manifest' else digest(cohort/'cohort.json')
                path = root/'proof.json'; write_new(path, {'beam': changed_proof})
                with patch('analysis.memory_reports.snapshot') as journals:
                    with self.assertRaises((ValueError, KeyError)):
                        report(cohort, root/'no-journals', path)
                    journals.assert_not_called()

    def test_judge_reference_provenance(self):
        for dataset in ('beam', 'ama'):
            mutations = ('revision', 'digest', 'missing_revision', 'missing_digest')
            if dataset == 'ama':
                mutations += ('uppercase', 'digest_disagreement')
            for mutation in mutations:
                with self.subTest(dataset=dataset, mutation=mutation), tempfile.TemporaryDirectory() as d:
                    args = self.fixture(Path(d), dataset)
                    path = args[1]/'j-ontology'/'manifest.json'
                    value = json.loads(path.read_text())
                    if mutation == 'revision':
                        value['reference_revision'] = '0'*40
                    elif mutation.startswith('missing_'):
                        del value['reference_'+mutation.removeprefix('missing_').replace('digest', 'sha256')]
                    else:
                        value['reference_sha256'] = {'digest': 'bad', 'uppercase': 'A'*64,
                                                     'digest_disagreement': 'b'*64}[mutation]
                    path.write_bytes(encoded(value))
                    with self.assertRaises((ValueError, KeyError)):
                        report(*args)

    def test_official_labels_only(self):
        for dataset, labels in (('beam', ABILITIES), ('ama', ('A', 'B', 'C', 'D'))):
            for label in labels:
                with self.subTest(dataset=dataset, label=label), tempfile.TemporaryDirectory() as d:
                    result = report(*self.fixture(Path(d), dataset, category=label))
                    self.assertEqual(set(result['arms']['raw']['per_ability']), {label})
            for label in ('RAW_SENTINEL', 'ability_01', 'fact', 'a', 1, ['A']):
                with self.subTest(dataset=dataset, label=label), tempfile.TemporaryDirectory() as d:
                    # Reject before trying to compare unhashable malformed labels.
                    args = self.fixture(Path(d), dataset)
                    target = args[1]/'j-raw'/'outcomes.json'
                    value = json.loads(target.read_text())
                    value['items'][0]['category'] = label
                    target.write_bytes(encoded(value))
                    with self.assertRaises(ValueError):
                        report(*args)

    def test_subset_completeness_uses_its_own_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            result = report(*self.fixture(Path(d), missing_index=0))
            self.assertEqual(result['status'], 'PARTIAL')
            subset = result['secondary_no_whole_quarantine']
            self.assertEqual(subset['status'], 'COMPLETE')
            self.assertEqual(subset['paired']['n'], 1)
            self.assertEqual(subset['paired']['control'], 1)
            self.assertEqual(subset['paired']['treatment'], 1)

    def test_half_credit_only_for_beam(self):
        for dataset in ('beam', 'ama'):
            with self.subTest(dataset=dataset), tempfile.TemporaryDirectory() as d:
                args = self.fixture(Path(d), dataset, credit=.5)
                if dataset == 'ama':
                    with self.assertRaises(ValueError):
                        report(*args)
                else:
                    result = report(*args)
                    self.assertEqual(result['arms']['raw']['atomic_credit_distribution'], {'0.5': 1})

    def test_frozen_unresolved_answer_and_terminal_failures(self):
        for status in ('started', 'parse_error', 'deadline', 'transport_error', 'infrastructure_error'):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as d:
                result = report(*self.fixture(Path(d), failure_status=status))
                self.assertEqual(result['status'], 'PARTIAL')
                for arm in result['arms'].values():
                    self.assertEqual(arm['attempted'], 2)
                    self.assertEqual(arm['generated'], 1)
                    self.assertEqual(arm['generation_unknown_unresolved'], int(status == 'started'))
                    self.assertEqual(arm['generation_failed'], int(status != 'started'))
                    self.assertEqual(arm['unattempted'], 0)
                    self.assertEqual(arm['missing_judgments'], 1)
                    self.assertEqual(arm['successful_query_seconds'], {'n': 1, 'p50': 2, 'p95_nearest_rank': 2})
                    self.assertEqual(arm['retrieval']['successful_items'], 1)

    def test_reject_cross_arm_lineage(self):
        with tempfile.TemporaryDirectory() as d:
            args = self.fixture(Path(d)); _, phase, _ = args
            target = phase/'a-ontology'/'manifest.json'
            raw = json.loads(target.read_text()); raw['arm'] = 'raw'
            target.write_bytes(encoded(raw))
            with self.assertRaises(ValueError):
                report(*args)

    def test_reject_duplicates_wrong_group_changed_predictions_and_open_judgment(self):
        for mutation in ('duplicate', 'group', 'changed', 'started', 'paired'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as d:
                args = self.fixture(Path(d)); cohort, phase, _ = args
                if mutation in {'duplicate', 'group'}:
                    path = cohort/'cohort.json'; value = json.loads(path.read_text())
                    value['ids'] = [value['ids'][0]]*2 if mutation == 'duplicate' else ['ama-0000:q00']
                    path.write_bytes(encoded(value))
                elif mutation == 'paired':
                    (phase/'paired.json').write_text('{}')
                else:
                    path = phase/('a-raw' if mutation == 'changed' else 'j-raw')/'events.jsonl'
                    if mutation == 'changed':
                        path.write_bytes(path.read_bytes().replace(b'RAW_SENTINEL', b'CHANGED'))
                    else:
                        rows = path.read_bytes().splitlines(); path.write_bytes(b'\n'.join(rows[:-1])+b'\n')
                with self.assertRaises(ValueError):
                    report(*args)

    def test_receipt_terminal_and_missing_usage(self):
        rows = [
            {'kind': 'judge', 'call_id': 'PRIVATE_CALL_A', 'status': 'started'},
            {'kind': 'judge', 'call_id': 'PRIVATE_CALL_A', 'status': 'unknown_cost'},
            {'kind': 'judge', 'call_id': 'PRIVATE_CALL_A', 'status': 'ok', 'model': 'gpt-5-2025-08-07',
             'provider_id': 'PRIVATE_PROVIDER', 'tokens': {'input_tokens': 100, 'output_tokens': 10}},
            {'kind': 'judge', 'call_id': 'PRIVATE_CALL_B', 'status': 'started'},
            {'kind': 'judge', 'call_id': 'PRIVATE_CALL_C', 'status': 'ok', 'tokens': None},
            {'kind': 'judge', 'call_id': 'PRIVATE_CALL_D', 'status': 'ok', 'tokens': {'input_tokens': 5}},
        ]
        result = receipts.judge_usage(rows)
        self.assertEqual(result['calls'], 4)
        self.assertEqual(result['metered_calls'], 2)
        self.assertEqual(result['cost_estimable_calls'], 1)
        self.assertEqual(result['unknown_cost_calls'], 3)
        self.assertEqual(result['unknown_usage_calls'], 2)
        self.assertEqual(result['unresolved_start_count'], 1)
        self.assertEqual(result['unresolved_call_ids'], ['call_000002'])
        known = result['usage_by_model']['gpt-5-2025-08-07']
        self.assertEqual(known['estimated_usd'], '0.000225')
        self.assertNotIn('cache_read', known)
        self.assertNotIn('PRIVATE', json.dumps(result))
        with tempfile.TemporaryDirectory() as d:
            stage = Path(d)
            model = {'kind': 'model', 'status': 'ok', 'model': 'gpt-5-2025-08-07',
                     'tokens': {'input_tokens': 100, 'output_tokens': 10}, 'seconds': 1}
            (stage/'receipts.jsonl').write_bytes(b''.join(encoded(r) for r in [model, *rows]))
            summary = receipts.summarize_stage(stage)
            self.assertEqual(summary['model_usage']['gpt-5-2025-08-07']['input_tokens'], 100)
            self.assertEqual(summary['model_receipts_with_unresolved_start'], 0)
            self.assertEqual(summary['judge_usage'], result)

    def test_missing_stage_and_grade_receipts_are_unobserved(self):
        with tempfile.TemporaryDirectory() as d:
            args = self.fixture(Path(d))
            grade = args[1]/'j-raw'
            # A grade exists, but no receipt file proves its provider usage.
            self.assertEqual(report(*args)['arms']['raw']['judged'], 1)
            for stage in (grade, args[1]/'missing-stage'):
                summary = receipts.summarize_stage(stage)
                self.assertEqual(summary['stage_available'], stage == grade)
                self.assertFalse(summary['receipts_available'])
                for field in ('judge_usage', 'model_usage', 'receipts_by_kind_and_status',
                              'model_receipts_with_unresolved_start', 'per_receipt_elapsed_seconds'):
                    self.assertIsNone(summary[field])
                self.assertNotIn(str(Path(d)), json.dumps(summary))
            self.assertIsNone(receipts.summarize_stage(args[1]/'missing-stage')['items_by_status'])
            (grade/'receipts.jsonl').write_text('')
            summary = receipts.summarize_stage(grade)
            self.assertTrue(summary['receipts_available'])
            self.assertEqual(summary['judge_usage']['calls'], 0)
            self.assertEqual(summary['model_usage'], {})
            self.assertEqual(summary['model_receipts_with_unresolved_start'], 0)


if __name__ == '__main__':
    unittest.main()
