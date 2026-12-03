"""Synthetic inputs only; pinned author source is optional for local tests."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from aobench import author_metrics as metrics
from aobench.artifacts import digest, encoded, Journal, read_json
from aobench.scoring import bounded_query
from aobench.sqlite import connect


class DecoderTests(unittest.TestCase):
    def test_typed_legacy_text_and_order_through_child(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'synthetic.sqlite'
            conn = sqlite3.connect(path)
            conn.executescript("""CREATE TABLE t(x);
                INSERT INTO t VALUES (CAST(x'80' AS TEXT)), (CAST(x'80' AS TEXT)),
                  (CAST(x'81' AS TEXT)), (x'80'), ('Türkçe'), (NULL), (7), (1.5);""")
            conn.close()
            before = digest(path)
            sql = 'SELECT x FROM t ORDER BY rowid'
            status, ordered = bounded_query(path, sql, 2, 100, ordered=True)
            self.assertEqual(status, 'ok')
            self.assertEqual(ordered, [('\udc80',), ('\udc80',), ('\udc81',), (b'\x80',), ('Türkçe',), (None,), (7,), (1.5,)])
            self.assertEqual(ordered[0][0].encode('utf-8', 'surrogateescape'), b'\x80')
            self.assertEqual(bounded_query(path, sql, 2, 100), ('ok', set(ordered)))
            reverse = sql + ' DESC'
            self.assertEqual(bounded_query(path, reverse, 2, 100), ('ok', set(ordered)))
            self.assertNotEqual(bounded_query(path, reverse, 2, 100, ordered=True)[1], ordered)
            self.assertEqual(bounded_query(path, sql, 2, 100, evaluator_text=False)[0], 'invalid_sql')
            native = connect(path)
            try:
                self.assertIs(native.text_factory, str)
                with self.assertRaises(sqlite3.OperationalError):
                    native.execute(sql).fetchall()
            finally:
                native.close()
            self.assertEqual(digest(path), before)
            self.assertEqual(list(Path(directory).iterdir()), [path])


class AuthorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sources = self.root / 'sources'
        self.sources.mkdir()
        self.db = self.sources / 'synthetic.sqlite'
        conn = sqlite3.connect(self.db)
        conn.executescript('CREATE TABLE parent(id INTEGER PRIMARY KEY); CREATE TABLE child(pid INTEGER REFERENCES parent(id)); INSERT INTO parent VALUES(1),(2);')
        conn.close()

    def reference(self, name):
        root = Path(os.environ.get('AOBENCH_REFERENCE_ROOT', str(Path(__file__).resolve().parents[2])))
        path = root / ('reference-' + name)
        if not path.is_dir():
            self.skipTest('pinned author source unavailable')
        return path

    def test_protected_catalog_and_missing_file(self):
        before = digest(self.db)
        schema = metrics.protected_schema(self.db)
        self.assertEqual(schema, {'parent': ['id'], 'child': ['pid']})
        self.assertEqual(digest(self.db), before)
        missing = self.sources / 'missing.sqlite'
        with self.assertRaises(FileNotFoundError):
            metrics.protected_schema(missing)
        self.assertFalse(missing.exists())

    def test_checkout_revision_and_tracked_clean_guard(self):
        with patch.object(metrics.subprocess, 'check_output', side_effect=[b'wrong\n']):
            with self.assertRaisesRegex(ValueError, 'checkout'):
                metrics.checked_repo(self.root, metrics.MULTISPIDER_REV)
        with patch.object(metrics.subprocess, 'check_output', side_effect=[metrics.MULTISPIDER_REV.encode(), b' M tracked.py\n']):
            with self.assertRaisesRegex(ValueError, 'checkout'):
                metrics.checked_repo(self.root, metrics.MULTISPIDER_REV)
        with patch.object(metrics.subprocess, 'check_output', side_effect=[metrics.MULTISPIDER_REV.encode(), b'']) as git:
            self.assertEqual(metrics.checked_repo(self.root, metrics.MULTISPIDER_REV), self.root.resolve())
            self.assertTrue(all('--no-optional-locks' in call.args[0] for call in git.call_args_list))

    def test_turkish_fixed_method_without_importing_vendor_main(self):
        reference = self.reference('turspider')
        normalize = metrics.turkish_normalizer(reference)
        self.assertEqual(normalize('SELECT id FROM İsim JOIN Ülke'), 'SELECT id FROM isim JOIN ülke')
        self.assertEqual(normalize('SELECT id FROM Ref_Şablon_Türleri'), 'SELECT id FROM ref_şablon_türleri')
        with patch.object(metrics, 'TURKISH_SHA256', '0' * 64), self.assertRaises(ValueError):
            metrics.turkish_normalizer(reference)

    def tables(self):
        path = self.sources / 'synthetic_tables.json'
        path.write_text(json.dumps([{'db_id': 'db', 'table_names_original': ['parent', 'child'],
                                    'column_names_original': [[-1, '*'], [0, 'id'], [1, 'pid']],
                                    'foreign_keys': [[2, 1]]}]))
        return path

    def test_official_structural_parser_and_fk(self):
        reference = self.reference('multispider')
        tables = self.tables()
        # Only the synthetic table hash is substituted; author code/checkout stays pinned.
        try:
            import nltk
        except ImportError:
            self.skipTest('author-metrics extra (nltk==3.9.2) unavailable')
        nltk.data.path.insert(0, str(reference.parent / 'nltk-data'))
        self.addCleanup(nltk.data.path.pop, 0)
        before = digest(self.db)
        with patch.object(metrics, 'TABLES_SHA256', digest(tables)):
            official, evaluator = metrics.spanish_evaluator(reference, tables, {'db': {'path': str(self.db)}})
        schema = evaluator.schemas['db']
        sql = 'SELECT id FROM parent'
        official.get_sql(schema, sql)
        self.assertTrue(evaluator.evaluate_one('db', sql, sql)['exact'])
        self.assertFalse(evaluator.evaluate_one('db', sql, 'SELECT count(*) FROM parent')['exact'])
        self.assertTrue(evaluator.evaluate_one('db', sql, 'invalid synthetic SQL')['predicted_parse_error'])
        self.assertEqual(evaluator.kmaps['db']['__child.pid__'], evaluator.kmaps['db']['__parent.id__'])
        with self.assertRaises(Exception):
            official.get_sql(schema, 'invalid synthetic gold')
        self.assertEqual(digest(self.db), before)
        with self.assertRaises(ValueError):
            metrics.spanish_evaluator(reference, tables, {'db': {'path': str(self.db)}})

    def test_gold_first_and_assigned_zero(self):
        items = [{'id': str(i)} for i in range(6)]
        gold = {str(i): {'sql': 'synthetic'} for i in range(6)}
        predictions = {'1': {'status': 'infrastructure_error'}, '2': {'status': 'started'},
                       '3': {'status': 'ok', 'sql': ''}, '4': {'status': 'ok', 'sql': 'synthetic'}}
        order = []
        def check(item, sql):
            order.append(item['id'])
            return 'gold_parse_error' if item['id'] == '5' else 'ok'
        def compare(*args):
            self.assertEqual(len(order), 6)
            return 'prediction_parse_error', False
        records = metrics.evaluate_items(items, gold, predictions, check, compare)
        self.assertEqual([r['status'] for r in records], ['missing', 'generation_failed', 'unknown_outcome', 'empty', 'prediction_parse_error', 'evaluator_invalid_gold_parse_error'])
        self.assertEqual([r['correct'] for r in records], [False] * 5 + [None])

    def full_cohort(self, dataset):
        label = 'MultiSpider' if dataset == 'multispider' else 'TURSpider'
        lang = 'es' if dataset == 'multispider' else 'tr'
        original = [{'db_id': f'db{0 if i < 4 else 1 + (i - 4) % 19}',
                     'question': f'synthetic {lang} {i}', 'query': 'SELECT id FROM parent'} for i in range(1034)]
        source = self.sources / ('source.json' if lang == 'es' else 'source.tsv')
        if lang == 'es':
            source.write_text(json.dumps(original))
        else:
            source.write_text('db_id\tquestion\tquery\n' + ''.join(f"{r['db_id']}\t{r['question']}\t{r['query']}\n" for r in original))
        english = self.sources / 'english.json'
        english_rows = [dict(row, question=f'synthetic en {i}') for i, row in enumerate(original)]
        english.write_text(json.dumps(english_rows))
        # Independent fixture definition: rank integer indices in each database.
        anchors = set()
        for db in {r['db_id'] for r in original}:
            ids = [i for i, r in enumerate(original) if r['db_id'] == db]
            anchors.update(sorted(ids, key=lambda i: (
                hashlib.sha256(f'20261127:MultiSpider:{i}'.encode()).digest(), str(i)))[:8])
        self.assertEqual(len(anchors), 156)
        trusted = patch.dict(metrics.SOURCE_SHA256, {lang: digest(source), 'en': digest(english)})
        trusted.start()
        self.addCleanup(trusted.stop)
        inputs, gold = [], []
        for i, row in enumerate(original):
            for language in ([lang, 'en'] if lang == 'es' and i in anchors else [lang]):
                key = f'{label}:{i}:{language}'
                inputs.append({'id': key, 'db_id': row['db_id'], 'question': (english_rows[i] if language == 'en' else row)['question'], 'evidence': ''})
                gold.append({'id': key, 'db_id': row['db_id'], 'sql': row['query']})
        root = self.root / 'cohort'
        root.mkdir()
        (root / 'inputs.jsonl').write_bytes(b''.join(encoded(r) for r in inputs))
        (root / 'gold.jsonl').write_bytes(b''.join(encoded(r) for r in gold))
        from collections import Counter
        meta = {'dataset': dataset, 'registered_revision': metrics.REVISIONS[dataset],
                'ids': [r['id'] for r in inputs], 'inputs_sha256': digest(root / 'inputs.jsonl'),
                'gold_sha256': digest(root / 'gold.jsonl'), 'source_sha256': digest(source),
                'english_sha256': digest(english) if lang == 'es' else None,
                'counts': dict(Counter(r['db_id'] for r in inputs)),
                'databases': {f'db{i}': {'path': str(self.db), 'sha256': digest(self.db),
                                        'canonical_sha256': digest(self.db)} for i in range(20)}}
        (root / 'cohort.json').write_bytes(encoded(meta))
        run = self.root / 'run'
        manifest = {'operation': 'answer', 'arm': 'raw', 'ids': meta['ids'], 'cohort_sha256': digest(root / 'cohort.json')}
        with Journal(run, manifest) as journal:
            key = meta['ids'][0]
            journal.append({'id': key, 'status': 'started'})
            journal.append({'id': key, 'status': 'ok', 'sql': 'SELECT id FROM parent'})
        return root, run, source, english

    def test_full_spanish_binding_and_malformed_manifest_before_evaluation(self):
        root, run, source, english = self.full_cohort('multispider')
        meta, items, *_ = metrics.bound_inputs(root, run, source, english)
        self.assertEqual(len(items), 1034)
        self.assertEqual(len(meta['ids']), 1190)
        inputs = [json.loads(line) for line in (root / 'inputs.jsonl').read_text().splitlines()]
        gold = [json.loads(line) for line in (root / 'gold.jsonl').read_text().splitlines()]
        original_meta = read_json(root / 'cohort.json')
        original_manifest = read_json(run / 'manifest.json')
        def rebind(rows, refs):
            (root / 'inputs.jsonl').write_bytes(b''.join(encoded(r) for r in rows))
            (root / 'gold.jsonl').write_bytes(b''.join(encoded(r) for r in refs))
            updated = dict(original_meta, ids=[r['id'] for r in rows],
                           inputs_sha256=digest(root / 'inputs.jsonl'), gold_sha256=digest(root / 'gold.jsonl'))
            (root / 'cohort.json').write_bytes(encoded(updated))
            (run / 'manifest.json').write_bytes(encoded(dict(original_manifest, ids=updated['ids'],
                                                           cohort_sha256=digest(root / 'cohort.json'))))
        # Regenerating all local hashes cannot admit modified prompts/evidence.
        for language in ('es', 'en'):
            index = next(i for i, row in enumerate(inputs) if row['id'].endswith(':' + language))
            for field, value in (('question', 'altered'), ('evidence', 'injected')):
                with self.subTest(language=language, field=field):
                    changed = [dict(row) for row in inputs]
                    changed[index][field] = value
                    rebind(changed, gold)
                    with self.assertRaisesRegex(ValueError, 'question/evidence'):
                        metrics.bound_inputs(root, run, source, english)
        # Replace a selected anchor with a non-selected ID from the same DB.
        english_ids = {row['id'] for row in inputs if row['id'].endswith(':en')}
        index = next(i for i, row in enumerate(inputs) if row['id'].endswith(':en') and row['db_id'] == 'db1')
        foreign = next(row for row in inputs if row['db_id'] == 'db1' and row['id'].endswith(':es')
                       and row['id'][:-2] + 'en' not in english_ids)
        sid = foreign['id'].split(':')[1]
        changed, refs = [dict(row) for row in inputs], [dict(row) for row in gold]
        changed[index] = dict(foreign, id=f'MultiSpider:{sid}:en', question=f'synthetic en {sid}')
        refs[index] = dict(refs[index], id=changed[index]['id'])
        rebind(changed, refs)
        with self.assertRaisesRegex(ValueError, 'anchor assignment'):
            metrics.bound_inputs(root, run, source, english)
        rebind(inputs, gold)
        manifest = read_json(run / 'manifest.json')
        manifest['ids'] = manifest['ids'][:-1]
        (run / 'manifest.json').write_bytes(encoded(manifest))
        with patch.object(metrics, 'spanish_evaluator') as evaluator:
            with self.assertRaises(ValueError):
                metrics.score_author(root, run, self.root / 'out.json', source=source,
                                     reference=self.root / 'ref', english=english)
            evaluator.assert_not_called()
        self.assertFalse((self.root / 'out.json').exists())

    def test_full_turkish_snapshot_score_and_no_private_exports(self):
        root, run, source, _ = self.full_cohort('turspider')
        reference = self.reference('turspider')
        output = self.root / 'score.json'
        # Execution boundary is independently exercised with real ordered queries above.
        with patch.object(metrics, 'bounded_query', return_value=('ok', [(1,), (1,)])) as query:
            summary = metrics.score_author(root, run, output, source=source, reference=reference)
        self.assertEqual(summary['assigned'], 1034)
        self.assertEqual(summary['observed'], 1)
        self.assertEqual(summary['correct'], 1)
        self.assertEqual(summary['accuracy_on_valid_assigned'], 1 / 1034)
        self.assertEqual(summary['accuracy_on_valid_observed'], 1)
        self.assertEqual(summary['counts'], {'correct': 1, 'missing': 1033})
        self.assertTrue(all(call.kwargs.get('ordered') for call in query.call_args_list))
        payload = read_json(output)
        self.assertEqual(set(payload['items'][0]), {'id', 'status', 'correct'})
        self.assertNotIn('SELECT', output.read_text())
        self.assertNotIn('synthetic', output.read_text())
        self.assertEqual(digest(run / 'events.jsonl'), summary['predictions_sha256'])
        original_inputs = (root / 'inputs.jsonl').read_bytes()
        meta = read_json(root / 'cohort.json')
        for field in ('question', 'evidence'):
            rows = [json.loads(line) for line in original_inputs.splitlines()]
            rows[0][field] = 'altered'
            (root / 'inputs.jsonl').write_bytes(b''.join(encoded(r) for r in rows))
            meta['inputs_sha256'] = digest(root / 'inputs.jsonl')
            (root / 'cohort.json').write_bytes(encoded(meta))
            with self.assertRaisesRegex(ValueError, 'question/evidence'):
                metrics.bound_inputs(root, run, source)
        (root / 'inputs.jsonl').write_bytes(original_inputs)
        meta['inputs_sha256'] = digest(root / 'inputs.jsonl')
        source.write_bytes(source.read_bytes() + b'\n')
        meta['source_sha256'] = digest(source)
        (root / 'cohort.json').write_bytes(encoded(meta))
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            metrics.bound_inputs(root, run, source)

    def test_tampered_source_and_canonical_digest_fail(self):
        root, run, source, english = self.full_cohort('multispider')
        for path, hash_key in ((source, 'source_sha256'), (english, 'english_sha256')):
            before = path.read_bytes()
            path.write_bytes(before + b'\n')
            meta = read_json(root / 'cohort.json')
            meta[hash_key] = digest(path)
            (root / 'cohort.json').write_bytes(encoded(meta))
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                metrics.bound_inputs(root, run, source, english)
            path.write_bytes(before)
            meta[hash_key] = digest(path)
            (root / 'cohort.json').write_bytes(encoded(meta))
        source.write_text('[]')
        with self.assertRaises(ValueError):
            metrics.bound_inputs(root, run, source, english)
        meta = read_json(root / 'cohort.json')
        meta['databases']['db0']['canonical_sha256'] = '0' * 64
        (root / 'cohort.json').write_bytes(encoded(meta))
        with self.assertRaisesRegex(ValueError, 'provenance'):
            metrics.bound_inputs(root, run, source, english)
