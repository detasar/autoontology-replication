"""Offline pinned-source and Responses wire contracts; MockTransport never opens a socket."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from aobench.runtime import Receipts, install


class NativeContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.receipts = Receipts(Path(cls.temp.name)/"receipts.jsonl")
        install(os.environ["AO_UPSTREAM"], cls.receipts)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_catalog_config_canonicalization_and_verified_session(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from aobench.native import catalog_identity, physical_catalog_identity
        env = {'POSTGRES_HOST': 'localhost', 'POSTGRES_PORT': '05432',
               'POSTGRES_DATABASE': 'aobench_raw', 'POSTGRES_USER': 'study',
               'POSTGRES_PASSWORD': 'synthetic'}
        pg = MagicMock()
        pg.execute.return_value.one.return_value = ('aobench_raw', 101, '127.0.0.1', 5432)
        engine = MagicMock()
        engine.url = SimpleNamespace(host='127.0.0.1', port=5432, database='aobench_raw')
        engine.connect.return_value.__enter__.return_value = pg
        with patch.dict(os.environ, env, clear=True), patch('auto_ontology.dal.session.get_engine', return_value=engine):
            first = catalog_identity()
            with patch.dict(os.environ, {'POSTGRES_HOST': '127.0.0.1', 'POSTGRES_PORT': '5432'}):
                self.assertEqual(catalog_identity(), first)
            self.assertEqual(physical_catalog_identity()['oid'], 101)
            self.assertIn('current_database()', str(pg.execute.call_args.args[0]))
            self.assertNotIn('pg_control', str(pg.execute.call_args.args[0]))
            engine.url.database = 'aobench_other'
            with self.assertRaisesRegex(ValueError, 'engine configuration'):
                physical_catalog_identity()
            engine.url.database = 'aobench_raw'
            pg.execute.return_value.one.return_value = ('aobench_other', 102, '127.0.0.1', 5432)
            with self.assertRaisesRegex(ValueError, 'session differs'):
                physical_catalog_identity()

    def test_raw_native_rejects_orphan_semantics_vectors_and_nonempty_initial_state(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from aobench import native
        pg = MagicMock()
        engine = MagicMock()
        engine.connect.return_value.execution_options.return_value.__enter__.return_value = pg
        populated = set()
        def execute(statement, params=None):
            sql = str(statement)
            if 'to_regclass' in sql:
                value = params['name']
            elif hasattr(statement, 'get_final_froms'):
                value = int(statement.get_final_froms()[0].name in populated)
            else:
                value = int(sql.split('FROM ')[1] in populated)
            return SimpleNamespace(scalar=lambda: value)
        pg.execute.side_effect = execute
        with patch('auto_ontology.dal.session.get_engine', return_value=engine):
            native.validate_raw_catalog(empty=True)
            for name in ('term', 'table__term', 'column__semantic_fk', 'vdb.semantic_layer'):
                populated.clear()
                populated.add(name)
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'semantic'):
                    native.validate_raw_catalog()
            for name in ('catalog_database', 'catalog_column', 'vdb.data_objects_layer'):
                populated.clear()
                populated.add(name)
                with self.subTest(initial=name), self.assertRaises(ValueError):
                    native.validate_raw_catalog(empty=True)
            populated.clear()
            populated.add('catalog_database')
            native.validate_raw_catalog()  # A genuine interrupted raw ingest is valid.
        engine.connect.return_value.execution_options.assert_called_with(isolation_level='REPEATABLE READ')
        pg.exec_driver_sql.assert_called_with('SET TRANSACTION READ ONLY')

    def test_fingerprint_commits_vector_values_ids_scope_in_one_snapshot(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from aobench import native
        pg = MagicMock()
        engine = MagicMock()
        engine.connect.return_value.execution_options.return_value.__enter__.return_value = pg
        vectors = [{'langchain_id': 'one', 'database_name': 'source', 'embedding': '[0.25,0.5]',
                    'langchain_metadata': {'b': 2, 'a': 1}},
                   {'langchain_id': 'two', 'database_name': 'source', 'embedding': '[0.5,0.25]'}]
        collections = {'data_objects_layer': vectors, 'semantic_layer': []}
        def execute(statement, params=None):
            pg.exec_driver_sql.assert_called_with('SET TRANSACTION READ ONLY')
            sql = str(statement)
            if 'to_regclass' in sql:
                return SimpleNamespace(scalar=lambda: params['name'])
            if 'FROM vdb.' in sql:
                self.assertIn('embedding::text', sql)
                data = collections[sql.split('FROM vdb.')[1].split()[0]]
            else:
                data = [{'id': 'catalog-id', 'pk': ['x', 'y']}]
            return SimpleNamespace(scalars=lambda: iter(data))
        pg.execute.side_effect = execute
        with patch('auto_ontology.dal.session.get_engine', return_value=engine):
            original = native.catalog_fingerprint()
            self.assertEqual(engine.connect.call_count, 1)
            vectors.reverse()
            vectors[1]['langchain_metadata'] = {'a': 1, 'b': 2}
            self.assertEqual(native.catalog_fingerprint(), original)
            for key, value in [('embedding', '[0.75,0.5]'), ('langchain_id', 'other'),
                               ('database_name', 'other-scope')]:
                previous = vectors[1][key]
                vectors[1][key] = value
                self.assertNotEqual(native.catalog_fingerprint(), original)
                vectors[1][key] = previous
            collections['semantic_layer'] = collections.pop('data_objects_layer')
            collections['data_objects_layer'] = []
            self.assertNotEqual(native.catalog_fingerprint(), original)
        engine.connect.return_value.execution_options.assert_called_with(isolation_level='REPEATABLE READ')

    def test_concurrent_budget_install_is_once_and_caps_are_per_episode(self):
        import importlib
        import threading
        import time
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import ExitStack
        from aobench import native
        from auto_ontology.retrieval.text_to_sql.react import loop
        from auto_ontology.retrieval.text_to_sql import chat_sql
        from auto_ontology.retrieval.text_to_sql.agents import sql_execution
        sql_tool = importlib.import_module('auto_ontology.retrieval.text_to_sql.react.run_sql')
        real_import = importlib.import_module
        installed = []
        def delayed_import(name):
            installed.append(name)
            time.sleep(0.02)  # Force overlap of first-use callers.
            return real_import(name)
        def dispatch(ctx, name, *args):
            if name == 'sql':
                return chat_sql.execute_chat_sql(None, 'SELECT 1'), None
            return 'ok', None
        barrier = threading.Barrier(8)
        with ExitStack() as stack:
            stack.enter_context(patch.object(native, '_budget_installed', False))
            original = stack.enter_context(patch.object(chat_sql, 'execute_chat_sql', return_value='rows'))
            stack.enter_context(patch.object(sql_tool, 'execute_chat_sql'))
            stack.enter_context(patch.object(sql_execution, 'execute_chat_sql'))
            dispatched = stack.enter_context(patch.object(loop, '_dispatch', side_effect=dispatch))
            stack.enter_context(patch.object(loop, '_submit_draft', side_effect=lambda *a: chat_sql.execute_chat_sql(None, 'SELECT 1')))
            stack.enter_context(patch.object(native.importlib, 'import_module', side_effect=delayed_import))
            def episode(_):
                barrier.wait()
                native.install_budgets()
                state = {'tool_calls': 0, 'sql_runs': 0}
                token = native._episode.set(state)
                try:
                    for _ in range(4):
                        self.assertEqual(loop._dispatch(None, 'sql'), ('rows', None))
                    with self.assertRaisesRegex(RuntimeError, 'SQL budget'):
                        loop._dispatch(None, 'sql')
                    for _ in range(5):
                        self.assertEqual(loop._dispatch(None, 'lookup'), ('ok', None))
                    self.assertEqual(loop._dispatch(None, 'lookup'), ('Tool-call budget exhausted.', None))
                    self.assertIsNone(loop._submit_draft(None, 'SELECT 1', 10, []))
                    self.assertEqual(state, {'tool_calls': 10, 'sql_runs': 4})
                    state.update(tool_calls=9, sql_runs=3)
                    self.assertEqual(loop._submit_draft(None, 'SELECT 1', 9, []), 'rows')
                    self.assertEqual(state, {'tool_calls': 10, 'sql_runs': 4})
                finally:
                    native._episode.reset(token)
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(episode, range(8)))
            self.assertEqual(installed, ['auto_ontology.retrieval.text_to_sql.react.run_sql'])
            self.assertEqual(original.call_count, 8 * 5)
            self.assertEqual(dispatched.call_count, 8 * 10)

    def test_guard_applies_in_each_native_thread(self):
        import sqlite3
        from concurrent.futures import ThreadPoolExecutor
        from auto_ontology.connectors.sqlite import SQLiteDatabase
        path = Path(self.temp.name)/"thread.sqlite"
        c = sqlite3.connect(path)
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE x(a)'); c.close()
        db = SQLiteDatabase(str(path))
        def check(_):
            self.assertEqual(db.execute('SELECT 1').iloc[0,0], 1)
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute('CREATE TABLE forbidden(a)')
            with self.assertRaises(sqlite3.DatabaseError):
                db._conn.execute("ATTACH ':memory:' AS other")
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(check, range(4)))
        db.close()
        for suffix in ('-wal', '-shm', '-journal'):
            self.assertFalse(path.with_name(path.name + suffix).exists())

    def test_native_catalog_fallback_without_semantic_hits(self):
        from auto_ontology.retrieval.text_to_sql.react import catalog
        from auto_ontology.retrieval.text_to_sql.react.context import ToolContext
        from auto_ontology.catalog.constants import Labels
        ctx = ToolContext(connectors=[], database_name="synthetic")
        hit = {"id": "table1", "label": Labels.TABLE, "name": "widgets"}
        with patch.object(catalog, 'get_data_objects_retriever', return_value=object()), patch.object(catalog, '_get_candidates_information', return_value=[hit]), patch.object(catalog, 'fetch_semantic_coverage', return_value=(set(), set())):
            result = catalog._uncovered_physical_hits(ctx, 'widgets', ['Term'])
        self.assertEqual(result, [hit])

    def test_responses_schema_and_tool_ids(self):
        import httpx
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import HumanMessage, ToolMessage
        from pydantic import BaseModel
        from typing import Literal
        from aobench.runtime import client_payload
        class Color(BaseModel):
            color: Literal['red', 'blue']
        requests = []
        outputs = [
            [{"type": "message", "id": "msg_1", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": '{"color":"red"}', "annotations": []}]}],
            [{"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "lookup", "arguments": '{"name":"x"}', "status": "completed"}],
            [{"type": "message", "id": "msg_2", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": 'done', "annotations": []}]}],
        ]
        for arm in ('raw', 'ontology', 'schema'):
            outputs.append([{"type": "message", "id": f"msg_{arm}", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "SELECT 1", "annotations": []}]}])
        def handler(request):
            self.assertEqual(request.url.path, '/v1/responses')
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={"id": f"resp_{len(requests)}", "object": "response", "created_at": 1, "model": "gpt-6.1-sol", "status": "completed", "output": outputs.pop(0), "usage": {"input_tokens": 4, "output_tokens": 3, "total_tokens": 7}})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            llm = ChatOpenAI(**client_payload('gpt-6.1-sol', 1234, 'synthetic-key'), http_client=client)
            result = llm.with_structured_output(Color).invoke('choose red')
            self.assertEqual(result.color, 'red')
            tools = llm.bind_tools([{"type":"function", "function":{"name":"lookup", "parameters":{"type":"object", "properties":{"name":{"type":"string"}}, "required":["name"]}}}])
            question = HumanMessage(content='look up x')
            reply = tools.invoke([question])
            self.assertEqual(reply.tool_calls[0]['id'], 'call_1')
            tools.invoke([question, reply, ToolMessage(content='value', tool_call_id='call_1')])
            from types import SimpleNamespace
            from aobench.native import answer
            def episode(client, *args, **kwargs):
                client.invoke('synthetic question')
                return SimpleNamespace(submission=SimpleNamespace(sql='SELECT 1'), tool_calls=0)
            with patch('auto_ontology.utils.llm_invoke.get_llm_client', return_value=llm), patch('aobench.native.connector'), patch('aobench.native.schema_dump', return_value='CREATE TABLE x(a)'), patch('aobench.native.install_budgets'), patch('auto_ontology.retrieval.text_to_sql.react.loop.run_episode', side_effect=episode):
                for arm in ('raw', 'ontology', 'schema'):
                    self.assertEqual(answer({'db_id': 'synthetic', 'question': 'synthetic question', 'evidence': ''}, {}, arm)['sql'], 'SELECT 1')
        self.assertEqual(len(requests), 6)
        for request in requests:
            self.assertEqual(request['model'], 'gpt-6.1-sol')
            self.assertEqual(request['reasoning']['effort'], 'low')
        self.assertFalse(requests[0]['store'])
        self.assertEqual(requests[0]['model'], 'gpt-6.1-sol')
        self.assertEqual(requests[0]['reasoning']['effort'], 'low')
        self.assertEqual([x['call_id'] for x in requests[2]['input'] if x['type']=='function_call_output'], ['call_1'])
