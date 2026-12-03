import json
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import threading
import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch
from aobench.artifacts import Journal, read_lines
from aobench.memory import checked_journal, execute
from aobench.memory_judge import parse_atomic, parse_yes_no, ParseError, DeadlineError, make_ask, BEAM_MODEL
from aobench.memory_native import scope_name, select_context


def hit(i, scope='scope', text='recorded'):
    return NS(turn_index=i,conversation_id=scope,question=text,answer='',session_index=0,time_anchor=None)


def mapping(n):
    return [{'index':i,'source_turn':i,'part':0,'role':'user','session':0} for i in range(n)]


class RetrievalTests(unittest.TestCase):
    def test_malformed_assignment_blocks_retrieval_before_native_import(self):
        from unittest.mock import Mock
        from aobench.memory_native import answer
        reader = Mock()
        with self.assertRaisesRegex(ValueError, 'outbound sensitivity scan failed'):
            answer({'question':'password="unclosed multiword'},'scope',mapping(1),'raw',reader)
        reader.invoke.assert_not_called()

    def test_native_swallowed_errors_block_reader_and_legitimate_zero(self):
        import sys
        from types import ModuleType
        from unittest.mock import Mock
        from aobench.memory_native import answer
        modules = {name:ModuleType(name) for name in (
            'auto_ontology', 'auto_ontology.retrieval', 'auto_ontology.retrieval.conversation',
            'auto_ontology.retrieval.conversation.search',
            'auto_ontology.retrieval.conversation.semantic_search')}
        search = modules['auto_ontology.retrieval.conversation.search']
        semantic = modules['auto_ontology.retrieval.conversation.semantic_search']
        vector_logger = logging.getLogger('auto_ontology.vdb.postgres')
        semantic_logger = logging.getLogger(semantic.__name__)
        reader = Mock(return_value=NS(content='answer'))
        reader.invoke.return_value = NS(content='answer')
        def broken_vector(*args, **kwargs):
            vector_logger.error('synthetic private error must not be emitted')
            return []
        def broken_semantic(*args, **kwargs):
            semantic_logger.warning('synthetic private warning must not be emitted')
            return NS(nodes=[], turns=[])
        disabled = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
        try:
            with patch.dict(sys.modules,modules):
                for route in ('vector_error','empty_vector','semantic_error','path_error'):
                    reader.reset_mock()
                    search.search_turns = broken_vector if route=='vector_error' else lambda *a, **k: [] if route=='empty_vector' else [hit(0)]
                    semantic.search_semantic = broken_semantic
                    if route=='path_error':
                        def path_failure(*args, **kwargs):
                            vector_logger.error('synthetic path failure')
                            return NS(nodes=[], turns=[])
                        semantic.search_semantic = path_failure
                    with self.subTest(route=route), self.assertRaises(RuntimeError):
                        answer({'question':'Synthetic?'},'scope',mapping(1),'ontology',reader)
                    reader.invoke.assert_not_called()
                # A proven scope can have no paths, matched nodes or graph turns.
                # With no error signal this is ordinary vector fallback.
                semantic.search_semantic = lambda *a, **k: NS(nodes=[],turns=[])
                search.search_turns = lambda *a, **k: [hit(0)]
                result = answer({'question':'Synthetic?'},'scope',mapping(1),'ontology',reader)
                self.assertTrue(result['retrieval']['vector_fallback'])
                reader.invoke.assert_called_once()
        finally:
            logging.disable(disabled)

    def test_retrieval_failure_context_isolated_between_threads(self):
        from aobench.memory_native import retrieval_guard
        barrier = threading.Barrier(2,timeout=5)
        def work(fail):
            try:
                with retrieval_guard():
                    barrier.wait()
                    if fail:
                        logging.getLogger('auto_ontology.vdb.postgres').error('synthetic')
                    barrier.wait()
                return 'ok'
            except RuntimeError:
                return 'failed'
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(work,[True,False])),['failed','ok'])
        with retrieval_guard():
            pass

    def test_json_metadata_coverage_three_collections_two_scopes(self):
        """Offline pinned JSON-column projection contract; no database/model access."""
        import sys
        from types import ModuleType
        from aobench.memory_native import coverage
        modules = {name:ModuleType(name) for name in (
            'auto_ontology', 'auto_ontology.conversations', 'auto_ontology.conversations.store',
            'auto_ontology.conversations.semantic', 'auto_ontology.conversations.semantic.store',
            'auto_ontology.conversations.semantic.paths', 'auto_ontology.dal', 'auto_ontology.dal.session')}
        modules['auto_ontology.conversations.store'].fetch_turns = lambda scope: [
            {'id':'turn','conversation_id':scope,'turn_index':0,'question':'synthetic','answer':''}]
        semantic = modules['auto_ontology.conversations.semantic.store']
        semantic.fetch_nodes = lambda scope: [{'id':'node','conversation_id':scope,'turn_indexes':[0]}]
        semantic.fetch_edges = lambda ids: []
        modules['auto_ontology.conversations.semantic.paths'].path_rows = lambda nodes,edges: []
        calls = []
        fingerprint = ['vector1']
        class Connection:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def execute(inner, statement, params):
                sql = str(statement)
                if 'to_regclass' in sql:
                    return NS(scalar=lambda: True)
                # PostgreSQL rejects json || jsonb (42883). All pinned LangChain
                # metadata columns use json; an explicit cast is necessary.
                self.assertIn('langchain_metadata::jsonb || jsonb_build_object',sql)
                table = sql.split('FROM vdb."')[1].split('"')[0]
                calls.append((params['scope'],table))
                rows = [] if table=='1hop_pathes' else [{
                    'conversation_id':params['scope'], 'id':'turn' if table=='conversation' else 'node',
                    '_vector_sha':fingerprint[0]}]
                return NS(scalars=lambda:rows)
        modules['auto_ontology.dal.session'].get_engine = lambda: NS(connect=Connection)
        with patch.dict(sys.modules,modules):
            first = coverage('scope-a')
            second = coverage('scope-b')
            self.assertNotEqual(first['sha256'],second['sha256'])
            self.assertEqual(first['embeddings'],{'conversation':1,'conversation_semantic':1,'1hop_pathes':0})
            fingerprint[0] = 'vector2'
            self.assertNotEqual(first['sha256'],coverage('scope-a')['sha256'])
        self.assertEqual({t for _,t in calls},{'conversation','conversation_semantic','1hop_pathes'})

    def test_graph_priority_and_chronology_budget(self):
        text,stats = select_context('scope',mapping(20),[hit(i) for i in range(12)],[hit(i) for i in range(12,20)])
        self.assertEqual(stats['original_turns'],12)
        self.assertEqual(stats['graph_only_hits'],6)
        self.assertEqual(stats['graph_selected'],6)
        self.assertEqual(stats['selected_packets'],list(range(6))+list(range(12,18)))
        self.assertLessEqual(len(text),16000)
        self.assertLess(text.index('source 0,'),text.index('source 12,'))
        text,stats = select_context('scope',mapping(2),[hit(0,text='x'*16000),hit(1)])
        self.assertEqual(stats['selected_packets'],[1])

    def test_foreign_scope_and_unknown_packet(self):
        for h in (hit(0,'foreign'),hit(10)):
            with self.assertRaises(ValueError):
                select_context('scope',mapping(1),[h])
        self.assertNotEqual(scope_name('one','history'),scope_name('two','history'))
        self.assertNotEqual(scope_name('one','history'),scope_name('one','other'))

    def test_missing_graph_fails_before_vector_queries(self):
        # Mock only public upstream read interfaces; no DB/model calls.
        import sys
        from types import ModuleType
        from aobench.memory_native import coverage
        modules = {}
        for name in ('auto_ontology', 'auto_ontology.conversations', 'auto_ontology.conversations.store',
                     'auto_ontology.conversations.semantic', 'auto_ontology.conversations.semantic.store',
                     'auto_ontology.dal', 'auto_ontology.dal.session'):
            modules[name] = ModuleType(name)
        modules['auto_ontology.conversations.store'].fetch_turns = lambda scope: [{'conversation_id':scope}]
        semantic = modules['auto_ontology.conversations.semantic.store']
        semantic.fetch_nodes = lambda scope: []
        semantic.fetch_edges = lambda ids: []
        modules['auto_ontology.dal.session'].get_engine = lambda: self.fail('unexpected DB access')
        with patch.dict(sys.modules,modules):
            with self.assertRaisesRegex(ValueError,'missing graph'):
                coverage('scope')



class JudgeTests(unittest.TestCase):
    def test_judge_receipts_correlate_concurrent_success_and_unknown_cost(self):
        import uuid
        from unittest.mock import Mock
        from aobench.memory_judge import JudgeTransport
        from aobench.runtime import Receipts
        barrier = threading.Barrier(2,timeout=5)
        def create(**kwargs):
            barrier.wait()
            if kwargs['input'][-1]['content']=='Synthetic failure':
                raise RuntimeError('private exception')
            return NS(status='completed',model=BEAM_MODEL,id='synthetic',usage=None,
                      output=[NS(type='function_call',name='grade',arguments='{"score":1,"reason":"exact"}')])
        client = Mock()
        client.responses.create.side_effect = create
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'receipts.jsonl'
            receipts = Receipts(path)
            with patch('aobench.runtime._key',return_value='synthetic'), patch('httpx.Client'), \
                 patch('openai.OpenAI',return_value=client):
                ask = make_ask('beam',receipts,workers=2)
                def work(prompt):
                    try:
                        ask(prompt)
                    except JudgeTransport:
                        pass
                with ThreadPoolExecutor(max_workers=2) as pool:
                    list(pool.map(work,['Synthetic success','Synthetic failure']))
            rows = read_lines(path)
            self.assertEqual(len(rows),4)
            calls = {r['call_id'] for r in rows}
            self.assertEqual(len(calls),2)
            for call_id in calls:
                uuid.UUID(call_id)
                events = [r for r in rows if r['call_id']==call_id]
                self.assertEqual(events[0]['status'],'started')
                self.assertIn(events[1]['status'],('ok','unknown_cost'))
            self.assertEqual(Counter(r['status'] for r in rows),{'started':2,'ok':1,'unknown_cost':1})
            self.assertNotIn('Synthetic failure',path.read_text())
            self.assertNotIn('private exception',path.read_text())
            self.assertEqual(client.responses.create.call_count,2)

    def test_malformed_assignments_block_judge_transport(self):
        from unittest.mock import Mock
        client = Mock()
        with patch('aobench.runtime._key',return_value='synthetic'), patch('httpx.Client'), \
             patch('openai.OpenAI',return_value=client):
            ask = make_ask('beam',Mock())
            opaque = 'synthetic' + 'opaque' * 4
            auth = 'Author' + 'ization'
            for prompt,system in (('password="unclosed',None), ('Synthetic?',"secret='unclosed"),
                                  ('{"pass' + 'word"\n: ' + json.dumps(opaque) + '}', None),
                                  (auth + ': Bearer ' + opaque + '\n ' + opaque, None),
                                  ('Synthetic?', auth + ': "Bearer" ' + opaque)):
                with self.assertRaisesRegex(ValueError,'outbound sensitivity scan failed'):
                    ask(prompt,system=system)
            client.responses.create.assert_not_called()

    def test_output_function_request_is_store_false_and_never_retries(self):
        from unittest.mock import Mock
        response = NS(status='completed', model=BEAM_MODEL, id='synthetic-response', usage=None,
                      output=[NS(type='function_call',name='grade',arguments='{"score":1,"reason":"exact"}')])
        client = Mock()
        client.responses.create.return_value = response
        receipts = Mock()
        with patch('aobench.runtime._key',return_value='synthetic'), \
             patch('httpx.Client') as transport, patch('openai.OpenAI',return_value=client) as factory:
            ask = make_ask('beam',receipts)
            self.assertIn('1',ask('Synthetic question and nugget',system='Synthetic rubric'))
        self.assertEqual(factory.call_args.kwargs['max_retries'],0)
        request = client.responses.create.call_args.kwargs
        self.assertFalse(request['store'])
        self.assertEqual(request['model'],BEAM_MODEL)
        self.assertTrue(request['tools'][0]['strict'])
        self.assertEqual(request['tool_choice'],{'type':'function','name':'grade'})
        self.assertEqual(client.responses.create.call_count,1)

    def test_strict_yes_no(self):
        self.assertEqual(parse_yes_no(' YES\n'),1)
        self.assertEqual(parse_yes_no('no'),0)
        for value in ('yes.','yes because','not yes','{"verdict":"yes"}',''):
            with self.assertRaises(ParseError):
                parse_yes_no(value)

    def test_strict_output_contract_synthetic(self):
        response = NS(status='completed',output=[NS(type='function_call',name='grade',arguments='{"score":0.5,"reason":"partial"}')])
        self.assertIn('0.5',parse_atomic(response))
        for args in ('{"score":true,"reason":"x"}','{"score":NaN,"reason":"x"}',
                     '{"score":1,"reason":"x","extra":1}','bad'):
            response.output[0].arguments=args
            with self.assertRaises(ParseError):
                parse_atomic(response)
        response.output=[]
        with self.assertRaises(ParseError):
            parse_atomic(response)

    def test_failure_and_resume_no_implicit_retry(self):
        with tempfile.TemporaryDirectory() as d:
            manifest = {'ids':['one','two']}
            args = NS(resume=False,retry_failed=False)
            with checked_journal(d,manifest,args) as journal:
                execute(journal,'one',lambda:{'grade':0.0})
                def fail():
                    raise DeadlineError('judge deadline')
                execute(journal,'two',fail)
                self.assertEqual(journal.latest['one']['grade'],0)
                self.assertEqual(journal.latest['two']['status'],'deadline')
            args.resume=True
            with checked_journal(d,manifest,args) as journal:
                self.assertFalse(journal.pending('one'))
                with self.assertRaises(ValueError):
                    journal.pending('two')
            args.retry_failed=True
            with checked_journal(d,manifest,args) as journal:
                execute(journal,'two',lambda:{'grade':1})
                self.assertEqual(journal.latest['two']['grade'],1)
            with (Path(d)/'events.jsonl').open('ab') as f:
                f.write(b'{')
            with self.assertRaises(ValueError):
                checked_journal(d,manifest,args)


class ConcurrentMemoryTests(unittest.TestCase):
    def test_atomic_claims_and_fsynced_history_without_duplicate_work(self):
        with tempfile.TemporaryDirectory() as d:
            keys = [str(i) for i in range(20)]
            manifest = {'ids':keys}
            calls = Counter()
            lock = threading.Lock()
            def work(key):
                with lock:
                    calls[key] += 1
                if key == '0':
                    raise DeadlineError('synthetic')
                return {'grade':1.0}
            with Journal(d, manifest, retry_failed=True) as journal:
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(lambda key: execute(journal, key, lambda: work(key)), keys * 5))
                self.assertEqual(calls, {key:1 for key in keys})
                self.assertEqual(len(journal.snapshot()), 20)
                rows = read_lines(Path(d) / 'events.jsonl')
                self.assertEqual(rows, journal.events)
                self.assertEqual(len(rows), 40)
                for key in keys:
                    self.assertEqual([r['status'] for r in rows if r['id']==key],
                                     ['started', 'deadline' if key=='0' else 'ok'])
                from aobench.scoring import prediction_snapshot
                with self.assertRaises(FileExistsError):
                    prediction_snapshot(d)
            with Journal(d, manifest, resume=True) as journal:
                self.assertEqual(journal.snapshot()['0']['status'], 'deadline')
                self.assertFalse(journal.pending('1'))
            _, snapshot, _ = prediction_snapshot(d)
            self.assertEqual(len(snapshot), 20)

    def test_native_parallel_build_and_failed_no_pending_resume(self):
        from aobench.memory import run_native
        from aobench.runtime import EMBED_DIGEST
        from aobench.artifacts import write_new
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cohort = root / 'cohort'; cohort.mkdir()
            write_new(cohort / 'cohort.json', {})
            args = NS(operation='build', cohort=cohort, output=root/'build', workers=2,
                      resume=False, retry_failed=False, embedding_digest=EMBED_DIGEST,
                      database_image='synthetic-image', upstream='synthetic')
            jobs = [{'id':'one'}, {'id':'two'}]
            barrier = threading.Barrier(2, timeout=5)
            calls = []
            initialized = threading.Event()
            def build(job, scope):
                self.assertTrue(initialized.is_set())
                calls.append(job['id'])
                barrier.wait()
                if job['id']=='two':
                    raise DeadlineError('synthetic')
                return {'coverage':{}, 'mapping':[]}
            with patch('aobench.memory.load_projection',return_value=({'dataset':'beam','scopes':['one','two']},jobs)), \
                 patch('aobench.native.catalog_identity',return_value={}), \
                 patch('aobench.native.physical_catalog_identity',return_value={}), \
                 patch('aobench.native.validate_raw_catalog'), \
                 patch('aobench.runtime.resolve_upstream',return_value='synthetic'), \
                 patch('aobench.runtime.install',return_value={}) as install, \
                 patch('aobench.memory_native.assert_empty_memory'), \
                 patch('aobench.memory_native.initialize_storage',side_effect=initialized.set), \
                 patch('aobench.memory_native.build',side_effect=build):
                first = run_native(args)
                self.assertEqual(sorted(calls), ['one','two'])
                self.assertEqual(first, {'status':'PARTIAL','assigned':2,'attempted':2,
                                         'completed':1,'failures':{'deadline':1}})
                self.assertEqual(install.call_args.kwargs['workers'], 2)
                args.resume = True
                install.reset_mock()
                resumed = run_native(args)
                self.assertEqual(resumed, first)
                install.assert_not_called()
                self.assertEqual(sorted(calls), ['one','two'])

    def test_parallel_atom_judging_and_resume(self):
        from aobench.memory import judge
        from aobench.artifacts import digest, write_new, read_json
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cohort = root/'cohort'; cohort.mkdir()
            write_new(cohort/'cohort.json', {})
            queries = [{'id':str(i), 'scope':'history', 'question':'Synthetic?'} for i in range(2)]
            gold = [{**q, 'reference':'yes', 'category':'fact', 'rubric':['one','two']} for q in queries]
            meta = {'dataset':'beam', 'ids':['0','1']}
            answers = {q['id']:{'status':'ok','answer':'yes'} for q in queries}
            answer_meta = {'operation':'answer','cohort_sha256':digest(cohort/'cohort.json'),
                           'ids':meta['ids'], 'arm':'raw'}
            args = NS(operation='judge', cohort=cohort, output=root/'judge', run='synthetic',
                      eval_root='synthetic', workers=2, resume=False, retry_failed=False)
            barrier = threading.Barrier(2, timeout=5)
            calls = []
            def grade(dataset, query, gold, answer, nugget, ask, beam):
                calls.append((query['id'],nugget))
                barrier.wait()
                return 1.0
            with patch('aobench.memory.prediction_snapshot',return_value=(answer_meta,answers,{})), \
                 patch('aobench.memory.load_projection',side_effect=lambda _,kind:(meta,queries if kind=='queries' else gold)), \
                 patch('aobench.memory_judge.beam_reference',return_value=object()), \
                 patch('aobench.memory_judge.make_ask',return_value=object()) as factory, \
                 patch('aobench.memory_judge.grade_atom',side_effect=grade):
                result = judge(args)
                self.assertEqual(result['judged'], 2)
                self.assertEqual(Counter(calls), {(str(i),n):1 for i in range(2) for n in ('one','two')})
                self.assertEqual(factory.call_args.kwargs['workers'], 2)
                safe = read_json(root/'judge'/'outcomes.json')
                self.assertEqual([i['score'] for i in safe['items']], [1.0,1.0])
                args.resume=True
                factory.reset_mock()
                self.assertEqual(judge(args), result)
                factory.assert_not_called()
                self.assertEqual(len(calls), 4)

    def test_worker_bounds_for_all_stages(self):
        from aobench.memory import workers_bound
        for value in (0,9,-1):
            with self.assertRaises(ValueError):
                workers_bound(value)
        self.assertEqual(workers_bound('8'),8)
