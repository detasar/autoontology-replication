import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from aobench.artifacts import Journal, digest, read_json, read_lines, write_new
from aobench.datasets import prepare, cohort, resolve_db
from aobench.runtime import client_payload, prefix, prose
from aobench.sqlite import execute, connect, Deadline, RowLimit
from aobench.scoring import score, prediction_ledger


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dbroot = self.root / "databases"
        (self.dbroot / "örnek").mkdir(parents=True)
        self.db = self.dbroot / "örnek" / "örnek.sqlite"
        c = sqlite3.connect(self.db)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript('CREATE TABLE "kişiler" ("ad" TEXT); INSERT INTO "kişiler" VALUES ("a"),("a"),("b");')
        c.close()

    def bird(self):
        p = self.root / "bird.jsonl"
        p.write_text(json.dumps({"question_id": 7, "db_id": "örnek", "question": "names?", "evidence": "official", "SQL": 'SELECT ad FROM kişiler', "difficulty": "simple", "secret_gold_other": "excluded"}) + "\n")
        out = self.root / "prepared"
        prepare("bird", p, self.dbroot, out)
        return out


class DataTests(Fixture):
    def test_gold_isolation_and_tamper(self):
        out = self.bird()
        (out / "gold.jsonl").unlink()  # Answer input loader must not open gold.
        meta, inputs = cohort(out)
        self.assertEqual(set(inputs[0]), {"id", "db_id", "question", "evidence"})
        self.assertEqual(inputs[0]["id"], "BIRD:7:en")
        (out / "inputs.jsonl").chmod(0o644)
        (out / "inputs.jsonl").write_text("{}\n")
        with self.assertRaises(ValueError):
            cohort(out)

    def test_multispider_alignment_and_eight(self):
        en = [{"db_id": "örnek", "question": f"q{i}", "query": "SELECT 1"} for i in range(12)]
        es = [{**r, "question": "es " + r["question"]} for r in en]
        ep, sp = self.root / "en.json", self.root / "es.json"
        ep.write_text(json.dumps(en)); sp.write_text(json.dumps(es))
        output = self.root / "paired"
        result = prepare("multispider", sp, self.dbroot, output, ep)
        self.assertEqual(result["assigned"], 16)
        rows = read_lines(output / "inputs.jsonl")
        self.assertEqual([r["id"][:-3] for r in rows[::2]], [r["id"][:-3] for r in rows[1::2]])
        import hashlib
        expected = sorted(range(12), key=lambda i: (hashlib.sha256(f"20261127:MultiSpider:{i}".encode()).hexdigest(), str(i)))[:8]
        self.assertEqual([r["id"] for r in rows[::2]], [f"MultiSpider:{i}:es" for i in expected])
        es[1]["query"] += " "
        sp.write_text(json.dumps(es))
        with self.assertRaises(ValueError):
            prepare("multispider", sp, self.dbroot, self.root / "bad", ep)

    def test_turkish_tab_delimited_and_localized_stem(self):
        target = self.db.with_name("yerelleştirilmiş.sqlite")
        self.db.rename(target)
        self.assertEqual(resolve_db(self.dbroot, "örnek"), target.resolve())
        p = self.root / "tr.csv"
        p.write_text("db_id\tquestion\thardness\tquery\nörnek\tAdlar?\teasy\tSELECT ad FROM kişiler\n", encoding="utf-8")
        prepare("turspider", p, self.dbroot, self.root / "tr")
        self.assertEqual(read_lines(self.root / "tr/inputs.jsonl")[0]["question"], "Adlar?")
        with self.assertRaises(ValueError):
            resolve_db(self.dbroot, "../örnek")

    def test_full_multilingual_retains_all_localized_rows_and_only_eight_anchors(self):
        import hashlib
        en = [{"id": i, "db_id": "örnek", "question": f"q{i}", "query": "SELECT 1"} for i in range(12)]
        es = [{**r, "question": "es " + r["question"]} for r in en]
        ep, sp = self.root / "en-full.json", self.root / "es-full.json"
        ep.write_text(json.dumps(en)); sp.write_text(json.dumps(es))
        output = self.root / "full"
        result = prepare("multispider", sp, self.dbroot, output, ep, full_eval_split=True)
        self.assertEqual(result["language_counts"], {"en": 8, "es": 12})
        rows = read_lines(output / "inputs.jsonl")
        expected = set(sorted(range(12), key=lambda i: (hashlib.sha256(f"20261127:MultiSpider:{i}".encode()).hexdigest(), str(i)))[:8])
        self.assertEqual({int(r["id"].split(":")[1]) for r in rows if r["id"].endswith(":en")}, expected)
        # Alignment is checked on every source row, including non-anchor rows.
        other = next(i for i in range(12) if i not in expected)
        es[other]["query"] += " "
        sp.write_text(json.dumps(es))
        with self.assertRaises(ValueError):
            prepare("multispider", sp, self.dbroot, self.root / "bad-full", ep, full_eval_split=True)
        tr = self.root / "tr-full.tsv"
        tr.write_text("db_id\tquestion\tquery\n" + "örnek\tQ?\tSELECT 1\n" * 12)
        result = prepare("turspider", tr, self.dbroot, self.root / "tr-full", full_eval_split=True)
        self.assertEqual(result["language_counts"], {"tr": 12})

    def test_full_flag_preserves_bird_assignment(self):
        out = self.bird()
        source = self.root / "bird.jsonl"
        second = self.root / "bird-full"
        prepare("bird", source, self.dbroot, second, full_eval_split=True)
        self.assertEqual(read_lines(out / "inputs.jsonl"), read_lines(second / "inputs.jsonl"))
        self.assertEqual(read_lines(out / "gold.jsonl"), read_lines(second / "gold.jsonl"))

    def test_duplicate_source_ids(self):
        p = self.root / "rows.jsonl"
        row = {"question_id": 1, "db_id": "örnek", "question": "q", "SQL": "SELECT 1"}
        p.write_text((json.dumps(row)+"\n")*2)
        with self.assertRaises(ValueError):
            prepare("bird", p, self.dbroot, self.root / "bad")


class SQLiteTests(Fixture):
    def test_readonly_all_entry_points(self):
        before = digest(self.db)
        self.assertEqual(execute(self.db, 'SELECT ad FROM kişiler'), {("a",), ("b",)})
        for sql in ('DELETE FROM kişiler', 'CREATE TABLE x(a)', "ATTACH ':memory:' AS x", 'DETACH main', "SELECT load_extension('x')", 'PRAGMA writable_schema=ON', 'PRAGMA journal_mode=WAL', 'VACUUM'):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                execute(self.db, sql)
        self.assertEqual(digest(self.db), before)
        with self.assertRaises(sqlite3.ProgrammingError):
            execute(self.db, 'SELECT 1; SELECT 2')
        wal = self.db.with_name(self.db.name + '-wal')
        wal.write_bytes(b'pending WAL data')
        with self.assertRaisesRegex(ValueError, 'nonempty WAL'):
            connect(self.db)

    def test_timeout_and_row_limit(self):
        with self.assertRaises(Deadline):
            execute(self.db, 'WITH RECURSIVE x(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM x) SELECT sum(n) FROM x', timeout_s=0.005)
        with self.assertRaises(RowLimit):
            execute(self.db, 'SELECT ad FROM kişiler', max_rows=1)
        self.assertEqual(execute(self.db, 'SELECT 1'), {(1,)})

    def test_set_semantics(self):
        self.assertEqual(execute(self.db, 'SELECT ad FROM kişiler'), execute(self.db, 'SELECT DISTINCT ad FROM kişiler ORDER BY ad DESC'))
        self.assertNotEqual(execute(self.db, 'SELECT NULL'), execute(self.db, 'SELECT 0'))
        from aobench.scoring import bounded_query
        before = digest(self.db)
        for sql in ('SELECT ad FROM kişiler', 'SELECT DISTINCT ad FROM kişiler ORDER BY ad DESC'):
            self.assertEqual(bounded_query(self.db, sql, 2, 100000), ('ok', {("a",), ("b",)}))
        self.assertEqual(digest(self.db), before)
        for suffix in ('-wal', '-shm', '-journal'):
            self.assertFalse(self.db.with_name(self.db.name + suffix).exists())


class ResumeTests(Fixture):
    def test_prediction_evaluator_error_keeps_generated_and_assigned_zero(self):
        out = self.bird()
        meta, _ = cohort(out)
        run = self.root / "run"
        manifest = {"operation":"answer", "cohort_sha256":digest(out / "cohort.json"),
                    "ids":meta["ids"], "arm":"raw"}
        with Journal(run, manifest) as journal:
            journal.append({"id":meta["ids"][0], "status":"started"})
            journal.append({"id":meta["ids"][0], "status":"ok", "sql":"SELECT 1"})
        with patch("aobench.scoring.bounded_query", side_effect=[("ok", {(1,)}), ("evaluator_error", None)]):
            summary = score(out, run, self.root / "score.json")
        self.assertEqual(summary["status"], "PARTIAL")
        self.assertEqual(summary["generated"], 1)
        self.assertEqual(summary["valid_gold"], 1)
        self.assertEqual(summary["evaluator_invalid"], 0)
        self.assertEqual(summary["accuracy_on_valid_assigned"], 0)
        row = read_json(self.root / "score.json")["items"][0]
        self.assertEqual((row["status"], row["correct"]), ("evaluator_error", False))

    def test_score_binds_snapshot_even_if_generation_resumes_later(self):
        import hashlib
        out = self.bird()
        meta, _ = cohort(out)
        run = self.root / "run"
        manifest = {"operation": "answer", "cohort_sha256": digest(out / "cohort.json"),
                    "ids": meta["ids"], "arm": "raw"}
        with Journal(run, manifest):
            pass
        def query(*args):
            with Journal(run, manifest, resume=True) as journal:
                journal.append({"id": meta["ids"][0], "status": "started"})
                journal.append({"id": meta["ids"][0], "status": "ok", "sql": "SELECT 1"})
            return "ok", {(1,)}
        with patch("aobench.scoring.bounded_query", side_effect=query):
            result = score(out, run, self.root / "score.json")
        self.assertEqual(result["counts"], {"missing": 1})
        self.assertEqual(result["predictions_sha256"], hashlib.sha256(b"").hexdigest())
        self.assertNotEqual(result["predictions_sha256"], digest(run / "events.jsonl"))

    def test_prediction_snapshot_lock_boundary_and_digest(self):
        import hashlib
        from aobench.scoring import prediction_snapshot
        run = self.root / "snapshot"
        with Journal(run, {"ids": ["a", "b"]}) as journal:
            journal.append({"id": "a", "status": "started"})
            with self.assertRaises(FileExistsError):
                prediction_snapshot(run)
        _, latest, snapshot = prediction_snapshot(run)
        self.assertEqual(set(latest), {"a"})  # Stable partial cohorts remain usable.
        data = (run / "events.jsonl").read_bytes()
        self.assertEqual(snapshot["predictions_sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(snapshot["predictions_bytes"], len(data))
        (run / "events.jsonl").write_bytes(data.rstrip(b"\n"))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            prediction_snapshot(run)
        (run / "events.jsonl").write_bytes(data + b'{"id":')
        with self.assertRaises(ValueError):
            prediction_snapshot(run)

    def test_unknown_cost_and_manifest_integrity(self):
        run = self.root / "run"
        manifest = {"ids": ["a"]}
        with Journal(run, manifest) as journal:
            journal.append({"id": "a", "status": "started"})
        with Journal(run, manifest, resume=True) as journal:
            with self.assertRaises(ValueError):
                journal.pending("a")
        with self.assertRaises(ValueError):
            Journal(run, {"ids": ["b"]}, resume=True)
        with Journal(run, manifest, resume=True, retry_failed=True) as journal:
            self.assertTrue(journal.pending("a"))
            journal.append({"id": "a", "status": "started", "explicit_retry": True})
            journal.append({"id": "a", "status": "ok", "sql": "SELECT 1"})
        with Journal(run, manifest, resume=True) as journal:
            self.assertFalse(journal.pending("a"))
        _, ledger = prediction_ledger(run)
        self.assertEqual(ledger["a"]["sql"], "SELECT 1")

    def test_single_writer_and_duplicate_predictions(self):
        run = self.root / "run"
        with Journal(run, {"ids": ["a"]}) as journal:
            with self.assertRaises(FileExistsError):
                Journal(run, {"ids": ["a"]}, resume=True)
            journal.append({"id": "a", "status": "started"})
            journal.append({"id": "a", "status": "ok"})
            journal.append({"id": "a", "status": "ok"})
        with self.assertRaises(ValueError):
            prediction_ledger(run)

    def test_missing_and_invalid_gold_distinct(self):
        out = self.bird()
        meta, inputs = cohort(out)
        run = self.root / "run"
        manifest = {"operation": "answer", "cohort_sha256": digest(out / "cohort.json"), "ids": meta["ids"], "arm": "raw"}
        with Journal(run, manifest):
            pass
        summary = score(out, run, self.root / "score.json", seconds=2)
        self.assertEqual(summary["valid_gold"], 1)
        self.assertEqual(summary["counts"], {"missing": 1})
        self.assertEqual(summary["status"], "PARTIAL")
        completed = self.root / "completed"
        with Journal(completed, manifest) as journal:
            journal.append({"id": inputs[0]["id"], "status": "started"})
            journal.append({"id": inputs[0]["id"], "status": "ok", "sql": "SELECT DISTINCT ad FROM kişiler ORDER BY ad DESC"})
        first = score(out, completed, self.root / "correct-first.json", seconds=2)
        second = score(out, completed, self.root / "correct-second.json", seconds=2)
        self.assertEqual(first, second)
        self.assertEqual(first["accuracy_on_valid_assigned"], 1.0)
        self.assertEqual(first["counts"], {"correct": 1})
        self.assertEqual(first["predictions_sha256"], digest(completed / "events.jsonl"))
        for suffix in ('-wal', '-shm', '-journal'):
            self.assertFalse(self.db.with_name(self.db.name + suffix).exists())
        with patch("aobench.scoring.bounded_query", return_value=("invalid_sql", None)):
            summary = score(out, run, self.root / "invalid.json")
        self.assertEqual(summary["evaluator_invalid"], 1)
        self.assertIsNone(summary["accuracy_on_valid_assigned"])


class ContractTests(unittest.TestCase):
    def test_upstream_resolution_is_explicit_and_offline_help_works(self):
        from aobench.cli import parser
        from aobench.runtime import resolve_upstream
        from contextlib import redirect_stdout
        from io import StringIO
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "AO_UPSTREAM"):
                resolve_upstream()
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as result:
                parser().parse_args(["--help"])
            self.assertEqual(result.exception.code, 0)
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            with patch.dict(os.environ, {"AO_UPSTREAM": first}):
                self.assertEqual(resolve_upstream(), Path(first).resolve())
                self.assertEqual(resolve_upstream(second), Path(second).resolve())

    def test_payload_and_prefix(self):
        payload = client_payload("gpt-6.1-sol", 1234, "synthetic-key")
        self.assertEqual(payload["model"], "gpt-6.1-sol")
        self.assertTrue(payload["use_responses_api"])
        self.assertFalse(payload["store"])
        self.assertEqual(payload["max_retries"], 0)
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(client_payload("gpt-5.4-nano-2026-03-17", 1234, "synthetic-key")["reasoning_effort"], "none")
        self.assertEqual(prefix("embeddinggemma:latest", "query"), "task: search result | query: ")
        self.assertEqual(prefix("embeddinggemma:latest", "passage"), "title: none | text: ")
        with self.assertRaises(ValueError):
            client_payload("unregistered", 123, "dummy")

    def test_prose_boundary(self):
        from langchain_core.messages import AIMessage
        msg = AIMessage(content=[{"type": "text", "text": '"quoted"'}], tool_calls=[{"id": "call_1", "name": "x", "args": {}}])
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            self.assertEqual(prose(msg), '"quoted"')
        self.assertEqual(msg.tool_calls[0]["id"], "call_1")


class BuildValidationTests(Fixture):
    def setup_build(self):
        from aobench.cli import instrument_hash, parser
        from aobench.runtime import EMBED_DIGEST
        self.prepared = self.bird()
        self.raw = self.root / 'raw'
        self.output = self.root / 'ontology'
        self.upstream = self.root / 'upstream'
        self.upstream.mkdir()
        (self.upstream / 'uv.lock').write_text('synthetic lock')
        self.identity = {'host': 'localhost', 'port': '1', 'database': 'aobench_ontology'}
        self.physical = {'database': 'aobench_ontology', 'oid': 102,
                         'server_address': '127.0.0.1', 'server_port': 1}
        self.report = {'source_tables': 2, 'catalog_tables': 2, 'source_columns': 2,
                       'catalog_columns': 2, 'source_pk_columns': 0, 'source_fk_columns': 0,
                       'source_fk_pairs': 0, 'missing_pk_columns': [], 'missing_fk_columns': [],
                       'missing_fk_pairs': [], 'missing_tables': [], 'missing_columns': [],
                       'semantic_tables': 0, 'uncompiled_tables': ['a', 'b'],
                       'vectors': {'data_objects_layer': 2, 'semantic_layer': 0}}
        raw_manifest = {'operation': 'ingest', 'cohort_sha256': digest(self.prepared / 'cohort.json'),
                        'instrument_sha256': instrument_hash(), 'ids': ['örnek'],
                        'catalog': {**self.identity, 'database': 'aobench_raw'}}
        with Journal(self.raw, raw_manifest) as journal:
            journal.append({'id': 'örnek', 'status': 'started'})
            journal.append({'id': 'örnek', 'status': 'ok'})
        from aobench.cli import raw_acceptance
        write_new(self.raw / 'raw.accepted.json', raw_acceptance(
            self.raw, raw_manifest, {**self.physical, 'database': 'aobench_raw', 'oid': 101}))
        write_new(self.raw / 'coverage.json', {'örnek': self.report})
        write_new(self.raw / 'catalog.json', {'sha256': 'raw-fingerprint'})
        return parser().parse_args(['compile', '--cohort', str(self.prepared), '--raw-run', str(self.raw),
                                   '--output', str(self.output), '--upstream', str(self.upstream),
                                   '--embedding-digest', EMBED_DIGEST, '--database-image', 'synthetic'])

    def run_build(self, args, *, semantic=1, vectors=2, fingerprint='raw-fingerprint'):
        from contextlib import ExitStack
        from aobench.cli import run_native
        self.compiled = False
        def compile_db(_):
            self.compiled = True
            return {'table_visits': 2}
        def coverage(_):
            row = {**self.report}
            if self.compiled or (self.output / 'catalog.json').exists():
                row.update(semantic_tables=semantic, uncompiled_tables=['b'],
                           vectors={'data_objects_layer': 2, 'semantic_layer': vectors})
            return {'örnek': row}
        with ExitStack() as stack:
            stack.enter_context(patch('aobench.native.catalog_identity', return_value=self.identity))
            stack.enter_context(patch('aobench.native.physical_catalog_identity', return_value=self.physical))
            stack.enter_context(patch('aobench.native.validate_raw_catalog'))
            stack.enter_context(patch('aobench.cli.importlib.metadata.version', return_value='synthetic'))
            stack.enter_context(patch('aobench.cli.install'))
            stack.enter_context(patch('aobench.native.register_sources', return_value=[]))
            stack.enter_context(patch('aobench.native.coverage', side_effect=coverage))
            stack.enter_context(patch('aobench.native.catalog_fingerprint', return_value=fingerprint))
            stack.enter_context(patch('aobench.native.compile_database', side_effect=compile_db))
            return run_native(args)

    def test_zero_semantic_tables_or_vectors_fails_compile(self):
        args = self.setup_build()
        for tables, vectors in [(0, 2), (1, 0)]:
            args.output = str(self.root / f'zero-{tables}-{vectors}')
            self.output = Path(args.output)
            result = self.run_build(args, semantic=tables, vectors=vectors)
            self.assertEqual(result['status'], 'PARTIAL')
            self.assertEqual(read_lines(self.output / 'events.jsonl')[-1]['status'], 'intervention_unusable')
            partial = list(self.output.glob('coverage.partial.*.json'))
            self.assertEqual(len(partial), 1)
            self.assertEqual(read_json(partial[0])['örnek']['semantic_tables'], tables)
            self.assertFalse((self.output / 'catalog.json').exists())

    def test_positive_partial_semantic_coverage_and_completed_build_validation(self):
        from aobench.cli import completed_build
        args = self.setup_build()
        self.assertEqual(self.run_build(args)['status'], 'COMPLETE')
        coverage_path = self.output / 'coverage.json'
        report = read_json(coverage_path)
        self.assertEqual(report['örnek']['uncompiled_tables'], ['b'])
        chash = digest(self.prepared / 'cohort.json')
        completed_build(self.output, 'compile', chash, ['örnek'])
        with self.assertRaisesRegex(ValueError, 'assignment'):
            completed_build(self.output, 'compile', chash, ['örnek', 'absent'])
        for mutation in ('zero_tables', 'zero_vectors', 'missing_db'):
            changed = json.loads(json.dumps(report))
            if mutation == 'zero_tables':
                changed['örnek']['semantic_tables'] = 0
            elif mutation == 'zero_vectors':
                changed['örnek']['vectors']['semantic_layer'] = 0
            else:
                changed = {}
            coverage_path.write_text(json.dumps(changed))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                completed_build(self.output, 'compile', chash, ['örnek'])
            import copy
            answer_args = copy.copy(args)
            answer_args.operation = 'answer'
            answer_args.arm = 'ontology'
            answer_args.catalog_run = str(self.output)
            answer_args.output = str(self.root / 'answers')
            with self.subTest(answer=mutation), self.assertRaises(ValueError):
                self.run_build(answer_args)
            self.assertFalse((self.root / 'answers').exists())

    def test_resume_rechecks_coverage_after_failed_preflight(self):
        args = self.setup_build()
        args.resume = True
        self.report['vectors']['data_objects_layer'] = 1
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, 'coverage differs'):
                self.run_build(args)
            self.assertFalse(self.compiled)
            self.assertFalse((self.output / 'clone.accepted.json').exists())

    def test_resume_fresh_and_failed_preflight_cannot_skip_clone_check(self):
        args = self.setup_build()
        args.resume = True
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, 'raw clone'):
                self.run_build(args, fingerprint='invalid-clone')
            self.assertFalse(self.compiled)
            self.assertFalse((self.output / 'clone.accepted.json').exists())
        self.assertEqual(self.run_build(args)['status'], 'COMPLETE')
        marker = (self.output / 'clone.accepted.json').read_bytes()
        args.retry_failed = True
        self.assertEqual(self.run_build(args)['status'], 'COMPLETE')
        self.assertFalse(self.compiled)
        self.assertEqual((self.output / 'clone.accepted.json').read_bytes(), marker)
        (self.raw / 'catalog.json').write_text('{"sha256":"different-raw-lineage"}')
        with self.assertRaisesRegex(ValueError, 'lineage'):
            self.run_build(args)
        self.assertFalse(self.compiled)

    def test_resume_unverified_existing_attempt_fails_closed(self):
        args = self.setup_build()
        self.assertEqual(self.run_build(args)['status'], 'COMPLETE')
        (self.output / 'clone.accepted.json').unlink()
        args.resume = True
        args.retry_failed = True
        with self.assertRaisesRegex(ValueError, 'lack validated'):
            self.run_build(args)
        self.assertFalse(self.compiled)

    def run_ingest(self, args, *, empty=True, semantic=False, interrupted=False, physical=None):
        from contextlib import ExitStack
        from aobench.cli import run_native
        def check(*, empty=False):
            if semantic or (empty and not self.empty_catalog):
                raise ValueError('raw catalog preflight rejected')
        self.empty_catalog = empty
        def ingest(*_):
            # The receipt must already be complete and bound before the first write.
            receipt = read_json(Path(args.output) / 'raw.accepted.json')
            self.assertEqual(receipt['manifest_sha256'], digest(Path(args.output) / 'manifest.json'))
            self.assertEqual(receipt['ids'], ['örnek'])
            if interrupted:
                raise KeyboardInterrupt('synthetic crash')
            return {}
        with ExitStack() as stack:
            for name, value in [('catalog_identity', self.identity),
                                ('physical_catalog_identity', physical or self.physical),
                                ('register_sources', []), ('coverage', {'örnek': self.report}),
                                ('catalog_fingerprint', 'raw-fingerprint')]:
                stack.enter_context(patch('aobench.native.' + name, return_value=value))
            stack.enter_context(patch('aobench.native.validate_raw_catalog', side_effect=check))
            stack.enter_context(patch('aobench.native.ingest', side_effect=ingest))
            stack.enter_context(patch('aobench.cli.install'))
            stack.enter_context(patch('aobench.cli.importlib.metadata.version', return_value='synthetic'))
            return run_native(args)

    def test_raw_fresh_resume_and_failed_preflight_require_emptiness(self):
        args = self.setup_build()
        args.operation, args.resume = 'ingest', True
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, 'preflight'):
                self.run_ingest(args, empty=False)
            self.assertFalse((self.output / 'raw.accepted.json').exists())
            self.assertFalse((self.output / 'events.jsonl').exists())
        self.assertEqual(self.run_ingest(args)['status'], 'COMPLETE')
        from aobench.cli import completed_build
        completed_build(self.output, 'ingest', digest(self.prepared / 'cohort.json'), ['örnek'])

    def test_raw_interrupted_resume_checks_receipt_and_native_semantics(self):
        args = self.setup_build()
        args.operation = 'ingest'
        with self.assertRaises(KeyboardInterrupt):
            self.run_ingest(args, interrupted=True)
        marker = (self.output / 'raw.accepted.json').read_bytes()
        args.resume, args.retry_failed = True, True
        with self.assertRaisesRegex(ValueError, 'lineage'):
            self.run_ingest(args, empty=False, physical={**self.physical, 'oid': 999})
        with self.assertRaisesRegex(ValueError, 'preflight'):
            self.run_ingest(args, empty=False, semantic=True)
        self.assertEqual(self.run_ingest(args, empty=False)['status'], 'COMPLETE')
        self.assertEqual((self.output / 'raw.accepted.json').read_bytes(), marker)
        (self.output / 'raw.accepted.json').unlink()
        with self.assertRaisesRegex(ValueError, 'lack validated'):
            self.run_ingest(args, empty=False)

    def test_raw_completion_rejects_semantic_coverage_and_raw_answer_checks_native(self):
        from aobench.cli import completed_build, run_native
        from contextlib import ExitStack
        args = self.setup_build()
        args.operation = 'ingest'
        self.assertEqual(self.run_ingest(args)['status'], 'COMPLETE')
        path = self.output / 'coverage.json'
        clean = read_json(path)
        for kind in ('tables', 'vectors'):
            changed = json.loads(json.dumps(clean))
            if kind == 'tables':
                changed['örnek']['semantic_tables'] = 1
            else:
                changed['örnek']['vectors']['semantic_layer'] = 1
            path.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'raw coverage'):
                completed_build(self.output, 'ingest', digest(self.prepared / 'cohort.json'), ['örnek'])
        # A contradictory physical catalog must fail even with clean/tampered counts.
        path.write_text(json.dumps(clean))
        args.operation, args.arm, args.catalog_run = 'answer', 'raw', str(self.output)
        args.output = str(self.root / 'raw-answers')
        with ExitStack() as stack:
            stack.enter_context(patch('aobench.native.catalog_identity', return_value=self.identity))
            stack.enter_context(patch('aobench.native.physical_catalog_identity', return_value=self.physical))
            stack.enter_context(patch('aobench.cli.install'))
            stack.enter_context(patch('aobench.cli.importlib.metadata.version', return_value='synthetic'))
            stack.enter_context(patch('aobench.native.validate_raw_catalog', side_effect=ValueError('semantic edge')))
            answer = stack.enter_context(patch('aobench.native.answer'))
            register = stack.enter_context(patch('aobench.native.register_sources'))
            with self.assertRaisesRegex(ValueError, 'semantic edge'):
                run_native(args)
            answer.assert_not_called()
            register.assert_not_called()

    def test_compile_requires_distinct_database_names_and_stable_physical_resume(self):
        args = self.setup_build()
        self.identity = {'host': '127.0.0.1', 'port': '01', 'database': 'aobench_raw'}
        with self.assertRaisesRegex(ValueError, 'separate clone'):
            self.run_build(args)
        self.assertFalse(self.output.exists())
        self.identity['database'] = 'aobench_ontology'
        self.physical['database'] = 'aobench_raw'
        with self.assertRaisesRegex(ValueError, 'distinct physical'):
            self.run_build(args)
        self.assertFalse(self.compiled)
        self.physical['database'] = 'aobench_ontology'
        args.resume = True
        self.assertEqual(self.run_build(args)['status'], 'COMPLETE')
        self.physical['oid'] += 1
        with self.assertRaisesRegex(ValueError, 'lineage'):
            self.run_build(args)
        self.assertFalse(self.compiled)

    def test_vector_only_fingerprint_change_rejects_clone_and_answer(self):
        import copy
        args = self.setup_build()
        with self.assertRaisesRegex(ValueError, 'raw clone'):
            self.run_build(args, fingerprint='vector-values-changed')
        self.assertFalse(self.compiled)
        args.resume = True
        self.assertEqual(self.run_build(args)['status'], 'COMPLETE')
        answer = copy.copy(args)
        answer.operation, answer.arm = 'answer', 'ontology'
        answer.catalog_run = str(self.output)
        answer.output = str(self.root / 'changed-vector-answer')
        with self.assertRaisesRegex(ValueError, 'contents differ'):
            self.run_build(answer, fingerprint='vector-values-changed')


class DeclaredForeignKeyTests(Fixture):
    def test_canonical_targets_composite_implicit_and_shared_source(self):
        from aobench.native import declared_schema, missing_declared
        c = sqlite3.connect(self.db)
        c.executescript('''
            CREATE TABLE Parent (A INTEGER, B INTEGER, PRIMARY KEY (B, A));
            CREATE TABLE Other (ID INTEGER PRIMARY KEY);
            CREATE TABLE Child (X INTEGER, Y INTEGER,
                FOREIGN KEY (x,y) REFERENCES pArEnT,
                FOREIGN KEY (X) REFERENCES other(id),
                FOREIGN KEY (X) REFERENCES PARENT(a));
        ''')
        c.close()
        ro = connect(self.db)
        try:
            _, _, _, declared = declared_schema(ro)
        finally:
            ro.close()
        expected = {('Child', 'X', 'Parent', 'B'), ('Child', 'Y', 'Parent', 'A'),
                    ('Child', 'X', 'Other', 'ID'), ('Child', 'X', 'Parent', 'A')}
        self.assertEqual(declared, expected)
        # Source-only matching would incorrectly accept all four relationships.
        wrong = {('child', 'x', 'other', 'id'), ('Child', 'Y', 'Parent', 'B'),
                 ('Child', 'X', 'Inferred', 'ID')}
        self.assertEqual(missing_declared(declared, wrong), expected - {('Child', 'X', 'Other', 'ID')})
        self.assertEqual(missing_declared(declared, {tuple(v.swapcase() for v in row) for row in expected}), set())
