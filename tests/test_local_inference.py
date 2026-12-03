"""Offline local-mode regression tests. All HTTP uses MockTransport."""
import asyncio
from contextlib import ExitStack, contextmanager
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from aobench import cli, memory
from aobench.artifacts import read_json, write_new
from aobench.local_inference import (
    DUMMY_KEY, ENDPOINT, OLLAMA, LocalProfile, client_payload, load_profile,
    make_chat, require_same_profile, transport_clients, verify_profile,
)
from aobench.runtime import Receipts, EMBED_DIGEST

PROFILE = LocalProfile('gpt-oss:20b', 'sha256:' + 'a' * 64, 'gpt-oss')


@contextmanager
def offline_http(handler):
    """Keep the production hooks and SDK clients, replacing only network I/O."""
    import httpx
    sync, asynchronous = httpx.Client, httpx.AsyncClient
    class OfflineClient(sync):
        def __init__(self, **kwargs):
            kwargs.setdefault('transport', httpx.MockTransport(handler))
            super().__init__(**kwargs)
    class OfflineAsyncClient(asynchronous):
        def __init__(self, **kwargs):
            kwargs.setdefault('transport', httpx.MockTransport(handler))
            super().__init__(**kwargs)
    with patch('httpx.Client', OfflineClient), patch('httpx.AsyncClient', OfflineAsyncClient):
        yield


class LocalInferenceTests(unittest.TestCase):
    def test_chat_wire_read_timeout_sync_and_async(self):
        import httpx
        timeouts = []
        def handler(request):
            self.assertEqual(str(request.url), ENDPOINT + '/chat/completions')
            timeouts.append(dict(request.extensions['timeout']))
            return httpx.Response(200, json={'id': 'offline', 'object': 'chat.completion',
                'created': 1, 'model': PROFILE.model, 'choices': [{'index': 0,
                'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}]})
        with tempfile.TemporaryDirectory() as d, offline_http(handler), \
                patch('aobench.local_inference.verify_profile', return_value=PROFILE):
            chat = make_chat(PROFILE, Receipts(Path(d) / 'receipts.jsonl'), 1024)
            try:
                self.assertEqual(chat.invoke('offline synthetic').content, 'ok')
                self.assertEqual(asyncio.run(chat.ainvoke('offline synthetic')).content, 'ok')
            finally:
                chat.http_client.close()
                asyncio.run(chat.http_async_client.aclose())
        self.assertEqual(timeouts, [
            {'connect': 120, 'read': 900, 'write': 120, 'pool': 120},
            {'connect': 120, 'read': 900, 'write': 120, 'pool': 120},
        ])

    def test_transport_rejects_guarded_key_casing_before_dispatch(self):
        import httpx
        profiles = (PROFILE, LocalProfile('gemma:pilot', PROFILE.digest, 'gemma4_unified'),
                    LocalProfile('qwen:pilot', PROFILE.digest, 'qwen35', 'none'))
        for profile in profiles:
            sent = []
            def handler(request):
                sent.append(request)
                return httpx.Response(200, json={})
            with offline_http(handler), patch('aobench.local_inference.verify_profile', return_value=profile):
                for path in ('/v1/chat/completions', '/v1/embeddings'):
                    sync, asynchronous = transport_clients(path, profile=profile)
                    self.addCleanup(sync.close)
                    body = {'model': profile.model, 'temperature': 0, 'stream': False}
                    effort = profile.effective_reasoning_effort()
                    if path.endswith('completions') and effort is not None:
                        body['reasoning_effort'] = effort
                    self.assertEqual(sync.post(OLLAMA + path, json=body).status_code, 200)
                    count = len(sent)
                    for field, value in (('model', 'other:tag'), ('stream', True), ('temperature', 1),
                                         ('reasoning_effort', 'high'), ('reasoning', {}),
                                         ('think', True), ('thinking', True), ('options', {})):
                        for key in (field.title(), field.upper()):
                            with self.subTest(profile=profile, path=path, key=key), self.assertRaises(ValueError):
                                sync.post(OLLAMA + path, json={**body, key: value})
                    duplicate = json.dumps(body)[:-1] + ', "model":' + json.dumps(profile.model) + '}'
                    with self.assertRaises(ValueError):
                        sync.post(OLLAMA + path, content=duplicate)
                    with self.assertRaises(ValueError):
                        sync.post(OLLAMA + path, json={**body, '\u017ftream': True})
                    self.assertEqual(len(sent), count)
                    asyncio.run(asynchronous.aclose())

    def test_explicit_qwen_none_round_trip_wire_and_receipts(self):
        import httpx
        spec = {'model': 'aobench-qwen38:local-pilot',
                'digest': 'e659f6ae5a1027f672bdf549b00260aad68c44863192a4a10aea1542e2c52a1b',
                'reasoning_effort': 'none'}
        row = {'name': spec['model'], 'digest': spec['digest'], 'details': {'family': 'qwen35'}}
        sent = []
        def handler(request):
            if request.url.path == '/api/tags':
                return httpx.Response(200, json={'models': [row]})
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={'id': 'offline', 'object': 'chat.completion',
                'created': 1, 'model': spec['model'], 'choices': [{'index': 0,
                'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}]})
        with tempfile.TemporaryDirectory() as d, offline_http(handler):
            path = Path(d) / 'profile.json'
            path.write_text(json.dumps(spec))
            loaded = load_profile(path)
            profile = verify_profile(loaded)
            self.assertEqual(profile.reasoning_effort, 'none')
            self.assertEqual(profile.metadata()['ollama_think'], False)
            legacy = LocalProfile(profile.model, profile.digest, 'qwen35')
            self.assertNotIn('reasoning_effort', client_payload(legacy, 1024))
            with self.assertRaises(ValueError):
                require_same_profile({'local_profile': legacy.metadata()}, profile)
            log = Receipts(Path(d) / 'receipts.jsonl')
            chat = make_chat(profile, log, 1024)
            try:
                self.assertEqual(chat.invoke('offline synthetic').content, 'ok')
                self.assertEqual(asyncio.run(chat.ainvoke('offline synthetic')).content, 'ok')
                self.assertTrue(all(b['reasoning_effort'] == 'none' for b in sent))
                completed = [r for r in map(json.loads, log.path.read_text().splitlines()) if r['status'] == 'ok']
                self.assertEqual(len(completed), 2)
                for receipt in completed:
                    self.assertEqual(receipt['request_reasoning_effort'], 'none')
                    self.assertEqual(receipt['reasoning_effort'], 'none')
                    self.assertIs(receipt['ollama_think'], False)
                    self.assertEqual(receipt['family'], 'qwen35')
                    self.assertTrue(receipt['inventory_verified_at'])
                guard = chat.http_client.event_hooks['request'][0]
                body = sent[-1]
                for change in ({'reasoning_effort': value} for value in
                               (None, 'low', False, 0, {}, {'effort': 'none'})):
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        guard(httpx.Request('POST', ENDPOINT + '/chat/completions', json={**body, **change}))
                conflicts = [{'temperature': 1}]
                for field, value in (('reasoning', {'effort': 'high'}), ('reasoning', {}),
                                     ('think', False), ('thinking', False), ('options', {}),
                                     ('reasoning_effort', 'none')):
                    for key in (field, field.upper(), field.title()):
                        if key != 'reasoning_effort':
                            conflicts.append({key: value})
                for change in conflicts:
                    count = len(sent)
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        chat.invoke('offline rejected', extra_body=change)
                    self.assertEqual(len(sent), count, 'guard must refuse before wire dispatch')
                    self.assertEqual(sum(r['status'] == 'ok' for r in
                                         map(json.loads, log.path.read_text().splitlines())), 2)
                duplicate = json.dumps(body)[:-1] + ', "reasoning_effort":"none"}'
                with self.assertRaises(ValueError):
                    guard(httpx.Request('POST', ENDPOINT + '/chat/completions', content=duplicate))
                del body['reasoning_effort']
                with self.assertRaises(ValueError):
                    guard(httpx.Request('POST', ENDPOINT + '/chat/completions', json=body))
                for family in ('gpt-oss', 'qwen3', 'gemma4_unified'):
                    row['details']['family'] = family
                    with self.assertRaises(ValueError):
                        verify_profile(loaded)
                row['details']['family'] = 'qwen35'
                row['digest'] = '0' * 64
                with self.assertRaises(ValueError):
                    verify_profile(loaded)
            finally:
                chat.http_client.close()
                asyncio.run(chat.http_async_client.aclose())
            for bad in ('low', 'high', '', None, False, 0, [], {}):
                path.write_text(json.dumps({**spec, 'reasoning_effort': bad}))
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    load_profile(path)
            path.write_text(json.dumps({**spec, 'think': False}))
            with self.assertRaises(ValueError):
                load_profile(path)

    def test_strict_profile_and_alias_inventory(self):
        import httpx
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'profile.json'
            for value in ({'model': PROFILE.model, 'digest': PROFILE.digest},
                          {'model': PROFILE.model, 'digest': 'a'*64}):
                path.write_text(json.dumps(value))
                self.assertEqual(load_profile(path), LocalProfile(PROFILE.model, PROFILE.digest))
            invalid = [None, [], {}, {'model': 'gpt-oss', 'digest': PROFILE.digest},
                       {'model': PROFILE.model, 'digest': 'abc'},
                       {'model': 'http://elsewhere:20b', 'digest': PROFILE.digest},
                       {**PROFILE.metadata()}, {'model': 7, 'digest': PROFILE.digest}]
            for value in invalid:
                path.write_text(json.dumps(value))
                with self.subTest(value=value), self.assertRaises(ValueError):
                    load_profile(path)
            path.write_text('{"model":"x:y","model":"z:y","digest":"' + PROFILE.digest + '"}')
            with self.assertRaises(ValueError):
                load_profile(path)
        real_client = httpx.Client
        inventories = [[], [{'name': PROFILE.model, 'digest': 'sha256:'+'b'*64}],
                       [{'name': 'other:tag', 'digest': PROFILE.digest}],
                       [{'name': PROFILE.model, 'model': 'other:tag', 'digest': PROFILE.digest}],
                       [{'name': PROFILE.model, 'digest': PROFILE.digest}]*2,
                       [{'name': PROFILE.model, 'model': PROFILE.model, 'digest': PROFILE.digest, 'details': {'family': 'gpt-oss'}}]]
        for index, rows in enumerate(inventories):
            def handler(request):
                self.assertEqual(str(request.url), OLLAMA+'/api/tags')
                return httpx.Response(200, json={'models': rows})
            def factory(**kwargs):
                self.assertFalse(kwargs['trust_env'])
                self.assertFalse(kwargs['follow_redirects'])
                return real_client(**kwargs, transport=httpx.MockTransport(handler))
            with patch('httpx.Client', side_effect=factory):
                if index == len(inventories)-1:
                    verify_profile(PROFILE)
                else:
                    with self.assertRaises(ValueError):
                        verify_profile(PROFILE)

    def test_actual_bare_inventory_shapes_and_remote_duplicates(self):
        import httpx
        cases = [
            ('aobench-gpt-oss:local-pilot', '107fa291b399e9d4da203f8e797628cd5b71dc2968ec389fef999d664641cc68', 'gpt-oss'),
            ('aobench-gemma4:local-pilot', '16e2290d9f56e7b93a279340bb2b1ed94888d5a1217b2fd2c5448041ab26bc44', 'gemma4_unified'),
            ('embeddinggemma:latest', EMBED_DIGEST, 'gemma3'),
        ]
        for alias, digest, family in cases:
            row = {'name':alias, 'model':alias, 'digest':digest, 'details':{'family':family}}
            profile = LocalProfile(alias, 'sha256:'+digest)
            rows = [row]
            with offline_http(lambda request:httpx.Response(200, json={'models':rows})):
                self.assertEqual(verify_profile(profile).family, family)
                row['digest'] = profile.digest
                self.assertEqual(verify_profile(profile).digest, profile.digest)
                for field in ('remote_host', 'remote_model', 'cloud'):
                    row[field] = 'remote'
                    with self.assertRaisesRegex(ValueError, '^local inventory verification failed$'):
                        verify_profile(profile)
                    del row[field]
                for bad in (digest.upper(), digest[:-1], 'sha256:sha256:'+digest):
                    row['digest'] = bad
                    with self.assertRaises(ValueError):
                        verify_profile(profile)
                row['digest'] = digest
                rows.append(dict(row))
                with self.assertRaises(ValueError):
                    verify_profile(profile)

    def test_safetensors_show_family_resolution_and_dispatch_pin(self):
        import httpx
        cases = [
            ('aobench-gpt-oss:local-pilot', '107fa291b399e9d4da203f8e797628cd5b71dc2968ec389fef999d664641cc68', 'gpt-oss'),
            ('aobench-gemma4:local-pilot', '16e2290d9f56e7b93a279340bb2b1ed94888d5a1217b2fd2c5448041ab26bc44', 'gemma4_unified'),
            ('embeddinggemma:latest', EMBED_DIGEST, 'gemma3'),
            ('gemma4:12b', '16e2290d9f56e7b93a279340bb2b1ed94888d5a1217b2fd2c5448041ab26bc44', 'gemma4_unified'),
        ]
        for alias, digest, family in cases:
            with self.subTest(alias=alias):
                profile = LocalProfile(alias, digest)
                row = {'name':alias, 'model':alias, 'digest':digest,
                       'details':{'family':'', 'format':'safetensors'}}
                shown = {'details':{'family':family, 'format':'safetensors'},
                         'model_info':{'general.architecture':family}, 'runner':'mlx'}
                calls = []
                def handler(request):
                    calls.append((request.method, str(request.url)))
                    if request.url.path == '/api/tags':
                        return httpx.Response(200, json={'models':[row]})
                    self.assertEqual((request.method, str(request.url)), ('POST', OLLAMA+'/api/show'))
                    self.assertEqual(json.loads(request.content), {'model':alias})
                    return httpx.Response(200, json=shown)
                with offline_http(handler):
                    pinned = verify_profile(profile)
                    self.assertEqual(pinned.family, family)
                    self.assertEqual(pinned.digest, 'sha256:'+digest)
                    self.assertEqual(client_payload(pinned, 1024).get('reasoning_effort'),
                                     'low' if family == 'gpt-oss' else None)
                    self.assertEqual(calls, [('GET', OLLAMA+'/api/tags'), ('POST', OLLAMA+'/api/show')])
                    del row['details']['family']
                    self.assertEqual(verify_profile(profile), pinned)
                    row['details']['family'] = ''
                    for field in ('remote_host', 'remote_model', 'cloud'):
                        shown[field] = 'remote'
                        with self.assertRaisesRegex(ValueError, '^local inventory verification failed$'):
                            verify_profile(profile)
                        del shown[field]
                    shown['details']['family'] = 'changed-family'
                    sync, asynchronous = transport_clients('/v1/chat/completions', profile=pinned)
                    body = {'model':alias, 'temperature':0}
                    if family == 'gpt-oss':
                        body['reasoning_effort'] = 'low'
                    with self.assertRaisesRegex(ValueError, '^local inventory verification failed$'):
                        sync.event_hooks['request'][0](httpx.Request('POST', ENDPOINT+'/chat/completions', json=body))
                    sync.close(); asyncio.run(asynchronous.aclose())
                    for bad in ('', None, 12):
                        shown['details']['family'] = bad
                        with self.assertRaises(ValueError):
                            verify_profile(profile)
                    row['digest'] = '0'*64
                    calls.clear()
                    with self.assertRaises(ValueError):
                        verify_profile(profile)
                    self.assertEqual(calls, [('GET', OLLAMA+'/api/tags')])
                # A redirect must never result in a second request to its target.
                calls.clear()
                def redirect(request):
                    calls.append(str(request.url))
                    if request.url.path == '/api/tags':
                        row['digest'] = digest
                        return httpx.Response(200, json={'models':[row]})
                    return httpx.Response(307, headers={'location':'https://example.invalid/api/show'})
                with offline_http(redirect), self.assertRaises(ValueError):
                    verify_profile(profile)
                self.assertEqual(calls, [OLLAMA+'/api/tags', OLLAMA+'/api/show'])

    def test_environment_scrub_serializes_concurrent_mutation(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from aobench.local_inference import isolate_environment
        deleting, release, second_snapshot = (threading.Event() for _ in range(3))
        class SlowEnvironment(dict):
            iterations = 0
            def __iter__(self):
                snapshot = list(super().__iter__())
                self.iterations += 1
                if self.iterations > 1:
                    second_snapshot.set()
                return iter(snapshot)
            def __delitem__(self, key):
                deleting.set()
                if not release.wait(2):
                    raise AssertionError('scrub not released')
                super().__delitem__(key)
        env = SlowEnvironment(OPENAI_API_KEY='AMBIENT-SENTINEL', LANGSMITH_TRACING='true', KEEP='yes')
        with patch('aobench.local_inference.os.environ', env), ThreadPoolExecutor(2) as pool:
            first = pool.submit(isolate_environment)
            try:
                self.assertTrue(deleting.wait(2))
                second = pool.submit(isolate_environment)
                self.assertFalse(second_snapshot.wait(0.05))
            finally:
                release.set()
            first.result(timeout=2)
            second.result(timeout=2)
        self.assertEqual(env, {'KEEP':'yes', 'LANGCHAIN_TRACING_V2':'false', 'LANGSMITH_TRACING':'false'})
        self.assertNotIn('AMBIENT-SENTINEL', str(env))

    def test_cancelled_queued_async_chat_does_not_steal_permit(self):
        import threading
        from unittest.mock import AsyncMock
        from langchain_openai import ChatOpenAI
        class ObservedGate(threading.BoundedSemaphore):
            def acquire(self, *args, **kwargs):
                attempted.set()
                return super().acquire(*args, **kwargs)
        attempted = threading.Event()
        gate = ObservedGate(1)
        gate.acquire()
        attempted.clear()
        result = NS(generations=[NS(generation_info={'finish_reason':'stop'})],
                    llm_output={'model_name':PROFILE.model})
        receipts = Mock()
        with patch('aobench.local_inference.verify_profile', return_value=PROFILE), \
             patch.object(ChatOpenAI, '_agenerate', new_callable=AsyncMock, return_value=result) as generate:
            chat = make_chat(PROFILE, receipts, 1024, gate=gate)
            async def scenario():
                queued = asyncio.create_task(chat._agenerate([]))
                try:
                    async def wait_for_attempt():
                        while not attempted.is_set():
                            await asyncio.sleep(0.001)
                    await asyncio.wait_for(wait_for_attempt(), 1)
                    queued.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await queued
                    receipts.emit.assert_not_called()
                finally:
                    gate.release()
                # Let an orphaned to_thread acquire steal the permit on the old code.
                await asyncio.sleep(0.05)
                try:
                    self.assertIs(await asyncio.wait_for(chat._agenerate([]), 1), result)
                    self.assertTrue(gate.acquire(blocking=False))
                    gate.release()
                finally:
                    # Also unblock an old-code orphan if this regression fails.
                    gate.acquire(blocking=False)
                    gate.release()
                    await chat.http_async_client.aclose()
            try:
                asyncio.run(scenario())
            finally:
                chat.http_client.close()
        generate.assert_awaited_once()
        self.assertEqual([call.kwargs['status'] for call in receipts.emit.call_args_list], ['started','ok'])

    def test_alias_family_send_checks_and_ambient_isolation(self):
        import httpx
        alias = LocalProfile('aobench-gpt-oss:local-pilot', 'sha256:'+'a'*64)
        rows = [{'name':alias.model, 'model':alias.model, 'digest':'a'*64,
                 'details':{'family':'gpt-oss'}}]
        sent = []
        def handler(request):
            if request.url.path == '/api/tags':
                return httpx.Response(200, json={'models':rows})
            sent.append(json.loads(request.content))
            self.assertNotIn('AMBIENT-SENTINEL', str(request.headers))
            self.assertEqual(sent[-1]['reasoning_effort'], 'low')
            return httpx.Response(200, json={'id':'offline', 'object':'chat.completion', 'created':1,
                'model':alias.model, 'choices':[{'index':0, 'message':{'role':'assistant','content':'yes'}, 'finish_reason':'stop'}]})
        ambient = {key:'AMBIENT-SENTINEL' for key in ('OPENAI_API_KEY', 'OPENAI_ADMIN_KEY',
            'OPENAI_WEBHOOK_SECRET', 'OPENAI_ORG_ID', 'OPENAI_PROJECT_ID', 'OPENAI_CUSTOM_HEADERS',
            'openai_proxy', 'HTTPS_PROXY', 'NETRC', 'CUSTOM_HEADERS')}
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, ambient), offline_http(handler):
            receipts = Receipts(Path(d)/'receipts.jsonl')
            chat = make_chat(alias, receipts, 1024)
            self.assertEqual(chat.invoke('inert').content, 'yes')
            self.assertEqual(asyncio.run(chat.ainvoke('inert')).content, 'yes')
            # Verify again immediately before each sync/async send, not only at construction.
            rows[0]['remote_host'] = 'cloud'
            for call in (lambda:chat.invoke('inert'), lambda:asyncio.run(chat.ainvoke('inert'))):
                with self.assertRaisesRegex(ValueError, '^local model request failed$'):
                    call()
            self.assertEqual(len(sent), 2)
            events = [json.loads(line) for line in receipts.path.read_text().splitlines()]
            completed = [row for row in events if row['status']=='ok']
            self.assertEqual(len(completed), 2)
            for row in completed:
                self.assertEqual(row['family'], 'gpt-oss')
                self.assertEqual(row['reasoning_effort'], 'low')
                self.assertEqual(row['finish_reason'], 'stop')
                self.assertEqual(row['request_status'], 'succeeded')
                self.assertIn('inventory_verified_at', row)
            self.assertNotIn('AMBIENT-SENTINEL', receipts.path.read_text())
            chat.http_client.close()
            asyncio.run(chat.http_async_client.aclose())

    def test_embedding_transport_pin_headers_and_response(self):
        import httpx
        from openai import OpenAI
        profile = LocalProfile('embeddinggemma:latest', 'sha256:'+EMBED_DIGEST, 'gemma3')
        row = {'name':profile.model, 'digest':EMBED_DIGEST, 'details':{'family':'gemma3'}}
        response_model = profile.model
        sent = []
        def handler(request):
            if request.url.path == '/api/tags':
                return httpx.Response(200, json={'models':[row]})
            sent.append(json.loads(request.content))
            self.assertNotIn('AMBIENT-SENTINEL', str(request.headers))
            return httpx.Response(200, json={'model':response_model, 'data':[
                {'index':0, 'object':'embedding', 'embedding':[0.0]*768}], 'object':'list',
                'usage':{'prompt_tokens':1,'total_tokens':1}})
        with tempfile.TemporaryDirectory() as d, offline_http(handler):
            receipts = Receipts(Path(d)/'receipts.jsonl')
            sync, asynchronous = transport_clients('/v1/embeddings', profile=profile, receipts=receipts)
            client = OpenAI(api_key=DUMMY_KEY, base_url=ENDPOINT, http_client=sync, max_retries=0,
                            default_headers={'x-surprise':'AMBIENT-SENTINEL'})
            self.assertEqual(len(client.embeddings.create(model=profile.model, input=['inert']).data[0].embedding),768)
            response_model = 'other:tag'
            with self.assertRaises(Exception):
                client.embeddings.create(model=profile.model, input=['inert'])
            row['digest'] = '0'*64
            with self.assertRaises(Exception):
                client.embeddings.create(model=profile.model, input=['inert'])
            self.assertEqual(len(sent),2)
            events = [json.loads(line) for line in receipts.path.read_text().splitlines()]
            self.assertEqual([r['status'] for r in events], ['started','ok','started','failed'])
            self.assertEqual(events[1]['digest'], profile.digest)
            self.assertIn('inventory_verified_at', events[1])
            client.close(); asyncio.run(asynchronous.aclose())

    def test_payload_and_lineage(self):
        payload = client_payload(PROFILE, 1024)
        self.assertEqual(payload['api_key'], DUMMY_KEY)
        self.assertEqual(payload['base_url'], ENDPOINT)
        self.assertFalse(payload['use_responses_api'])
        self.assertEqual(payload['max_retries'], 0)
        self.assertEqual(payload['temperature'], 0)
        self.assertEqual(payload['reasoning_effort'], 'low')
        for value in (None, 0, -1, True, 100000):
            with self.assertRaises(ValueError):
                client_payload(PROFILE, value)
        require_same_profile({}, None)
        require_same_profile({'local_profile': PROFILE.metadata()}, PROFILE)
        for build, selected in (({}, PROFILE), ({'local_profile': PROFILE.metadata()}, None),
                                ({'local_profile': {**PROFILE.metadata(), 'digest': 'b'*64}}, PROFILE)):
            with self.assertRaises(ValueError):
                require_same_profile(build, selected)

    def test_transport_refuses_other_urls_and_ignores_proxies(self):
        with patch.dict(os.environ, {'HTTP_PROXY':'http://invalid', 'HTTPS_PROXY':'http://invalid',
                                    'ALL_PROXY':'http://invalid'}):
            sync, asynchronous = transport_clients('/v1/chat/completions')
        import httpx
        for url in ('https://api.openai.com/v1/chat/completions',
                    'http://localhost:11434/v1/chat/completions',
                    OLLAMA+'/v1/responses', OLLAMA+'/v1/chat/completions?redirect=x'):
            with self.assertRaises(ValueError):
                sync.event_hooks['request'][0](httpx.Request('POST', url))
            with self.assertRaises(ValueError):
                asyncio.run(asynchronous.event_hooks['request'][0](httpx.Request('POST', url)))
        sync.close()
        asyncio.run(asynchronous.aclose())

    def test_chat_schema_tools_async_receipts_and_surprise_model(self):
        import httpx
        from langchain_core.messages import HumanMessage, ToolMessage
        from pydantic import BaseModel
        class Color(BaseModel):
            color: str
        requests = []
        replies = [
            {'content':'{"color":"red"}'},
            {'tool_calls':[{'id':'call_1','type':'function','function':{'name':'Color','arguments':'{"color":"red"}'}}]},
            {'tool_calls':[{'id':'call_2','type':'function','function':{'name':'lookup','arguments':'{}'}}]},
            {'content':'done'}, {'content':'async done'}, {'content':'secret surprise'},
        ]
        def handler(request):
            self.assertEqual(str(request.url), ENDPOINT+'/chat/completions')
            self.assertEqual(request.headers['authorization'], 'Bearer '+DUMMY_KEY)
            body = json.loads(request.content)
            requests.append(body)
            self.assertEqual(body['model'], PROFILE.model)
            self.assertEqual(body['temperature'], 0)
            self.assertEqual(body.get('max_completion_tokens', body.get('max_tokens')), 1024)
            self.assertEqual(body['reasoning_effort'], 'low')
            reply = replies.pop(0)
            finish = 'tool_calls' if 'tool_calls' in reply else 'stop'
            return httpx.Response(200, json={'id':'DO-NOT-LOG-ID', 'object':'chat.completion',
                'created':1, 'model':PROFILE.model if replies else 'DO-NOT-LOG-MODEL',
                'choices':[{'index':0,'message':{'role':'assistant','content':None, **reply},'finish_reason':finish}]})
        with tempfile.TemporaryDirectory() as d:
            receipts = Receipts(Path(d)/'receipts.jsonl')
            sync = httpx.Client(transport=httpx.MockTransport(handler), trust_env=False)
            asynchronous = httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
            with patch('aobench.local_inference.verify_profile', return_value=PROFILE), \
                 patch('aobench.local_inference.transport_clients', return_value=(sync, asynchronous)), \
                 patch('aobench.runtime._key', side_effect=AssertionError('credential read')):
                chat = make_chat(PROFILE, receipts, 1024)
                self.assertEqual(chat.with_structured_output(Color, method='json_schema').invoke('private prompt').color, 'red')
                self.assertEqual(chat.with_structured_output(Color, method='function_calling').invoke('private prompt').color, 'red')
                tools = chat.bind_tools([{'type':'function','function':{'name':'lookup','parameters':{'type':'object','properties':{}}}}])
                question = HumanMessage(content='private prompt')
                reply = tools.invoke([question])
                self.assertEqual(reply.tool_calls[0]['id'], 'call_2')
                self.assertEqual(tools.invoke([question, reply, ToolMessage(content='private result', tool_call_id='call_2')]).content, 'done')
                self.assertEqual(asyncio.run(chat.ainvoke('private prompt')).content, 'async done')
                with self.assertRaisesRegex(ValueError, 'local model request failed'):
                    chat.invoke('private prompt')
            text = receipts.path.read_text()
            for secret in ('private', 'DO-NOT-LOG', 'secret surprise', DUMMY_KEY):
                self.assertNotIn(secret, text)
            rows = [json.loads(line) for line in text.splitlines()]
            self.assertEqual(len(rows), 12)
            self.assertEqual(rows[-1]['status'], 'failed')
            for row in rows:
                self.assertEqual(row['model'], PROFILE.model)
                self.assertEqual(row['digest'], PROFILE.digest)
                self.assertEqual(row['endpoint'], ENDPOINT)
                self.assertIn('timestamp', row)
            sync.close()
            asyncio.run(asynchronous.aclose())
        self.assertEqual(requests[0]['response_format']['type'], 'json_schema')
        self.assertEqual(requests[3]['messages'][-1]['tool_call_id'], 'call_2')

    def test_failed_transport_is_single_attempt_and_missing_reply_model_fails(self):
        import httpx
        for status, reply in ((500, {'error':{'message':'private transport body'}}),
                              (200, {'id':'synthetic', 'object':'chat.completion', 'created':1,
                                     'choices':[{'index':0, 'message':{'role':'assistant','content':'private reply'},
                                                 'finish_reason':'stop'}]})):
            calls = []
            def handler(request):
                calls.append(str(request.url))
                return httpx.Response(status, json=reply)
            with tempfile.TemporaryDirectory() as d:
                sync = httpx.Client(transport=httpx.MockTransport(handler), trust_env=False)
                asynchronous = httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
                receipts = Receipts(Path(d)/'receipts.jsonl')
                with patch('aobench.local_inference.verify_profile', return_value=PROFILE), \
                 patch('aobench.local_inference.transport_clients', return_value=(sync, asynchronous)), \
                     patch('aobench.runtime._key', side_effect=AssertionError('credential read')):
                    chat = make_chat(PROFILE, receipts, 1024)
                    with self.assertRaises(Exception):
                        chat.invoke('private prompt')
                self.assertEqual(calls, [ENDPOINT+'/chat/completions'])
                self.assertNotIn('private', receipts.path.read_text())
                self.assertEqual(json.loads(receipts.path.read_text().splitlines()[-1])['status'], 'failed')
                sync.close()
                asyncio.run(asynchronous.aclose())

    def test_ama_local_judge_binary_and_beam_rejected(self):
        from aobench.memory_judge import make_ask, grade_atom, ParseError
        client = Mock()
        client.invoke.return_value = NS(type='ai', content='yes', response_metadata={'finish_reason':'stop'})
        with patch('aobench.local_inference.verify_profile') as verify, \
             patch('aobench.local_inference.make_chat', return_value=client) as factory, \
             patch('aobench.runtime._key', side_effect=AssertionError('credential read')):
            ask = make_ask('ama', Mock(), local_profile=PROFILE)
            self.assertEqual(grade_atom('ama', {'question':'q'}, {'reference':'r'}, 'a', 'binary', ask), 1)
            prompt = client.invoke.call_args.args[0][0][1]
            self.assertIn('"candidate": "a"', prompt)
            self.assertNotIn('ontology', prompt)
            self.assertEqual(factory.call_args.kwargs['kind'], 'judge')
            verify.assert_called_once_with(PROFILE)
            client.invoke.return_value = NS(type='ai', content='yes, correct', response_metadata={'finish_reason':'stop'})
            with self.assertRaises(ParseError):
                ask('q')
            for invalid in (
                NS(type='ai', content='yes', response_metadata={'finish_reason':'length'}),
                NS(type='ai', content='yes', response_metadata={'finish_reason':'stop'}, tool_calls=[{}]),
                NS(type='ai', content='yes', response_metadata={'finish_reason':'stop'}, additional_kwargs={'refusal':'refused'}),
                NS(type='ai', content=[{'type':'text','text':'yes'}], response_metadata={'finish_reason':'stop'}),
                NS(type='human', content='yes', response_metadata={'finish_reason':'stop'}),
                NS(type='ai', content='yes', response_metadata={}),
            ):
                client.invoke.return_value = invalid
                with self.assertRaises(ParseError):
                    ask('q')
            with self.assertRaises(ValueError):
                make_ask('beam', Mock(), local_profile=PROFILE)

    def test_coverage_entrypoint_local_and_cloud_shape(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            stack.enter_context(patch('aobench.native.catalog_identity'))
            stack.enter_context(patch('aobench.native.register_sources', return_value=[]))
            stack.enter_context(patch('aobench.native.coverage', return_value={'db':'report'}))
            stack.enter_context(patch('aobench.cli.cohort', return_value=({}, [])))
            install = stack.enter_context(patch('aobench.cli.install'))
            stack.enter_context(patch('aobench.cli.selected_profile', side_effect=[PROFILE, None]))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            for index, profile in enumerate((PROFILE, None)):
                output = Path(d)/str(index)
                argv = ['coverage','--cohort','unused','--output',str(output),
                        '--embedding-digest',EMBED_DIGEST,'--database-image','synthetic']
                if profile:
                    argv += ['--local-profile','profile.json']
                self.assertEqual(cli.main(argv), 0)
                self.assertEqual(read_json(output), {'coverage':{'db':'report'}, 'local_profile':PROFILE.metadata()}
                                 if profile else {'db':'report'})
                self.assertEqual(install.call_args.kwargs.get('local_profile'), profile)

    def test_sql_entrypoints_bind_manifests_and_acceptance(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            root = Path(d)
            cohort = root/'cohort'; cohort.mkdir(); write_new(cohort/'cohort.json', {})
            upstream = root/'upstream'; upstream.mkdir(); (upstream/'uv.lock').write_text('synthetic')
            identity = {'database':'aobench_local'}
            report = {'db': {'missing_tables':[], 'missing_columns':[], 'missing_pk_columns':[],
                             'missing_fk_columns':[], 'missing_fk_pairs':[], 'semantic_tables':0,
                             'vectors':{'semantic_layer':0}}}
            stack.enter_context(patch('aobench.cli.selected_profile', return_value=PROFILE))
            stack.enter_context(patch('aobench.cli.resolve_upstream', return_value=upstream))
            stack.enter_context(patch('aobench.cli.cohort', return_value=(
                {'dataset':'bird','inputs_sha256':'inputs','ids':['q'], 'databases':{'db':{}}},
                [{'id':'q','db_id':'db'}])))
            stack.enter_context(patch('aobench.native.catalog_identity', return_value=identity))
            stack.enter_context(patch('aobench.native.physical_catalog_identity', return_value=identity))
            stack.enter_context(patch('aobench.native.validate_raw_catalog'))
            stack.enter_context(patch('aobench.native.catalog_fingerprint', return_value='fingerprint'))
            stack.enter_context(patch('aobench.native.register_sources', return_value=[]))
            stack.enter_context(patch('aobench.native.coverage', return_value=report))
            stack.enter_context(patch('aobench.native.ingest', return_value={}))
            stack.enter_context(patch('aobench.native.answer', return_value={'sql':'SELECT 1'}))
            stack.enter_context(patch('aobench.native.install_budgets'))
            install = stack.enter_context(patch('aobench.cli.install', return_value={}))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            common = ['--cohort',str(cohort),'--embedding-digest',EMBED_DIGEST,
                      '--database-image','synthetic','--local-profile','unused']
            self.assertEqual(cli.main(['ingest','--output',str(root/'raw'), *common]), 0)
            raw = read_json(root/'raw'/'manifest.json')
            self.assertEqual(raw['local_profile'], PROFILE.metadata())
            self.assertEqual(read_json(root/'raw'/'raw.accepted.json')['local_profile'], PROFILE.metadata())
            self.assertEqual(cli.main(['answer','--arm','raw','--catalog-run',str(root/'raw'),
                                      '--output',str(root/'answers'), *common]), 0)
            self.assertEqual(read_json(root/'answers'/'manifest.json')['local_profile'], PROFILE.metadata())
            # Use the real clone acceptance function and real marker publication, mocking only DB contents.
            clone_identity = {'database':'aobench_ontology'}
            journal = NS(root=root/'clone', events=[]); journal.root.mkdir()
            manifest = {'catalog':clone_identity, 'local_profile':PROFILE.metadata()}
            write_new(journal.root/'manifest.json', manifest)
            cli.validate_clone(journal, root/'raw', manifest, {}, clone_identity)
            self.assertEqual(read_json(journal.root/'clone.accepted.json')['local_profile'], PROFILE.metadata())
            semantic = {'db': {**report['db'], 'semantic_tables':1, 'vectors':{'semantic_layer':1}}}
            with patch('aobench.native.catalog_identity', return_value=clone_identity), \
                 patch('aobench.native.physical_catalog_identity', return_value=clone_identity), \
                 patch('aobench.native.coverage', side_effect=[report, semantic, semantic]), \
                 patch('aobench.native.compile_database', return_value={}) as compiler:
                self.assertEqual(cli.main(['compile','--raw-run',str(root/'raw'),
                                          '--output',str(root/'compiled'),*common]), 0)
                compiler.assert_called_once_with('db')
                self.assertEqual(read_json(root/'compiled'/'manifest.json')['local_profile'], PROFILE.metadata())
                self.assertEqual(read_json(root/'compiled'/'clone.accepted.json')['local_profile'], PROFILE.metadata())
            # Compile entrypoint must reject a conflicting raw profile before runtime construction.
            install.reset_mock()
            with patch('aobench.cli.completed_build', return_value={**raw, 'local_profile':{}}):
                self.assertEqual(cli.main(['compile','--raw-run',str(root/'raw'),
                                          '--output',str(root/'conflict'),*common]), 1)
            install.assert_not_called()

    def test_memory_native_entrypoints_and_reader_profile(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            root = Path(d); cohort = root/'cohort'; cohort.mkdir(); write_new(cohort/'cohort.json', {})
            meta = {'dataset':'ama','scopes':['history'], 'ids':['q']}
            jobs = [{'id':'history'}]
            def projection(_, kind):
                return meta, jobs if kind == 'transcripts' else [{'id':'q','scope':'history'}]
            stack.enter_context(patch('aobench.memory.selected_profile', return_value=PROFILE))
            stack.enter_context(patch('aobench.memory.load_projection', side_effect=projection))
            stack.enter_context(patch('aobench.runtime.resolve_upstream', return_value='unused'))
            stack.enter_context(patch('aobench.native.catalog_identity', return_value={}))
            stack.enter_context(patch('aobench.native.physical_catalog_identity', return_value={}))
            stack.enter_context(patch('aobench.native.validate_raw_catalog'))
            stack.enter_context(patch('aobench.memory_native.assert_empty_memory'))
            stack.enter_context(patch('aobench.memory_native.initialize_storage'))
            stack.enter_context(patch('aobench.memory_native.build', return_value={'coverage':{}, 'mapping':[]}))
            stack.enter_context(patch('aobench.memory_native.coverage', return_value={}))
            stack.enter_context(patch('aobench.memory_native.answer', return_value={'answer':'synthetic'}))
            stack.enter_context(patch('aobench.runtime.install', return_value={'local_profile':PROFILE.metadata()}))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            common = ['--cohort',str(cohort),'--embedding-digest',EMBED_DIGEST,
                      '--database-image','synthetic','--local-profile','unused']
            self.assertEqual(memory.main(['build','--output',str(root/'build'), *common]), 0)
            self.assertEqual(read_json(root/'build'/'accepted.json')['local_profile'], PROFILE.metadata())
            # Import without models in this process; the connector's native contracts may have installed cloud already.
            fake_llm = NS(get_llm_client=Mock(return_value=object()))
            with patch.dict(sys.modules, {'auto_ontology.utils.llm_invoke':fake_llm}):
                self.assertEqual(memory.main(['answer','--build-run',str(root/'build'),'--arm','ontology',
                                              '--output',str(root/'answer'),*common]), 0)
            self.assertEqual(fake_llm.get_llm_client.call_args.kwargs['model'], PROFILE.model)
            self.assertEqual(read_json(root/'answer'/'manifest.json')['reader_model'], PROFILE.model)
            marker = root/'build'/'accepted.json'
            accepted = read_json(marker)
            corruptions = [
                {**accepted, 'manifest_sha256':'0'*64},
                {**accepted, 'physical_catalog':{'database':'foreign'}},
                {**accepted, 'local_profile':{}},
                {**accepted, 'runtime':{'local_profile':{}}},
            ]
            for index, corrupted in enumerate(corruptions):
                marker.write_text(json.dumps(corrupted))
                fake_llm.get_llm_client.reset_mock()
                with patch.dict(sys.modules, {'auto_ontology.utils.llm_invoke':fake_llm}), \
                     patch('sys.stderr', new_callable=io.StringIO):
                    self.assertEqual(memory.main(['answer','--build-run',str(root/'build'),'--arm','ontology',
                                                  '--output',str(root/f'tampered{index}'),*common]), 1)
                fake_llm.get_llm_client.assert_not_called()
            marker.write_text(json.dumps(accepted))
            with patch('aobench.memory.selected_profile', return_value=None), \
                 patch('aobench.runtime.install') as install:
                self.assertEqual(memory.main(['answer','--build-run',str(root/'build'),'--arm','raw',
                                              '--output',str(root/'conflict'),*common]), 1)
                install.assert_not_called()

    def test_ama_judge_entrypoint_records_separate_profile_and_blocks_beam(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            root = Path(d); cohort = root/'cohort'; cohort.mkdir(); write_new(cohort/'cohort.json', {})
            reference = root/'reference'; (reference/'utils').mkdir(parents=True)
            (reference/'utils'/'evaluation_metrics.py').write_text('# frozen reference')
            from aobench.artifacts import digest
            meta = {'dataset':'ama', 'ids':['q']}
            query = {'id':'q', 'scope':'history', 'question':'synthetic'}
            gold = {**query, 'reference':'reference', 'category':'fact'}
            answer_meta = {'operation':'answer', 'cohort_sha256':digest(cohort/'cohort.json'),
                           'ids':['q'], 'arm':'ontology',
                           'local_profile':{**PROFILE.metadata(), 'model':'reader:tag'}}
            stack.enter_context(patch('aobench.memory.selected_profile', return_value=PROFILE))
            stack.enter_context(patch('aobench.memory.prediction_snapshot', return_value=(
                answer_meta, {'q':{'status':'ok','answer':'candidate'}}, {})))
            projection = stack.enter_context(patch('aobench.memory.load_projection',
                side_effect=lambda _, kind:(meta, [query] if kind=='queries' else [gold])))
            stack.enter_context(patch('aobench.memory_judge.reference', return_value=reference))
            beam = stack.enter_context(patch('aobench.memory_judge.beam_reference'))
            factory = stack.enter_context(patch('aobench.memory_judge.make_ask', return_value=lambda prompt:'yes'))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            stack.enter_context(patch('sys.stderr', new_callable=io.StringIO))
            argv = ['judge','--cohort',str(cohort),'--run','unused', '--local-profile','unused',
                    '--ama-reference',str(reference),'--output',str(root/'judge')]
            self.assertEqual(memory.main(argv), 0)
            self.assertEqual(factory.call_args.kwargs['local_profile'], PROFILE)
            self.assertEqual(read_json(root/'judge'/'manifest.json')['judge_model'], PROFILE.model)
            summary = read_json(root/'judge'/'outcomes.json')['summary']
            self.assertEqual(summary['local_profile'], PROFILE.metadata())
            self.assertEqual(summary['assigned_mean_failures_zero'], 1)
            self.assertEqual(summary['metric'], 'AMA_binary_authors_criteria_local_alternative')
            meta['dataset'] = 'beam'
            self.assertEqual(memory.main([*argv[:-1], str(root/'beam')]), 1)
            beam.assert_not_called()

    def test_real_native_local_embedding_transport_in_fresh_process(self):
        script = r'''
import json, os, sys, tempfile
from pathlib import Path
import httpx
sys.path.insert(0, 'tests')
from test_local_inference import offline_http
from aobench.local_inference import LocalProfile, ENDPOINT
from aobench.runtime import install, Receipts, EMBED_MODEL, EMBED_DIGEST
profile = LocalProfile('aobench-gpt-oss:local-pilot', 'sha256:'+'a'*64)
rows = [{'name':profile.model, 'digest':'a'*64, 'details':{'family':'gpt-oss'}},
        {'name':EMBED_MODEL, 'digest':EMBED_DIGEST, 'details':{'family':'gemma3'}}]
seen = []
def handler(request):
    if request.url.path == '/api/tags':
        return httpx.Response(200, json={'models':rows})
    assert str(request.url) == ENDPOINT+'/embeddings'
    assert 'AMBIENT-SENTINEL' not in str(request.headers)
    body = json.loads(request.content)
    assert body['model'] == EMBED_MODEL
    seen.append(body)
    return httpx.Response(200, json={'model':EMBED_MODEL, 'object':'list', 'data':[
        {'index':0, 'object':'embedding', 'embedding':[0.0]*768}],
        'usage':{'prompt_tokens':1,'total_tokens':1}})
for name in ('OPENAI_PROXY','OPENAI_CUSTOM_HEADERS','OPENAI_ADMIN_KEY','OPENAI_WEBHOOK_SECRET',
             'OPENAI_ORG_ID','OPENAI_PROJECT_ID','OPENAI_API_KEY','https_proxy','netrc'):
    os.environ[name] = 'AMBIENT-SENTINEL'
with tempfile.TemporaryDirectory() as d, offline_http(handler):
    receipts = Receipts(Path(d)/'receipts.jsonl')
    config = install(os.environ['AO_UPSTREAM'], receipts, local_profile=profile)
    assert config['local_profile']['family'] == 'gpt-oss'
    assert config['local_embedding_profile']['digest'] == 'sha256:'+EMBED_DIGEST
    from auto_ontology.utils import embedding as embed
    params = embed.get_embed_params()
    assert len(embed.embed_texts(['inert'], params, 'query')[0]) == 768
    assert seen[0]['input'][0].startswith('task: search result | query: ')
    hostile = httpx.Client(transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(AssertionError('caller transport used'))))
    client = embed._new_client(params, http_client=hostile)
    assert len(client.embeddings.create(model=EMBED_MODEL, input=['inert']).data[0].embedding) == 768
    rows[1]['remote_model'] = 'cloud'
    try:
        embed.embed_texts(['inert'], params, 'passage')
    except ValueError as exc:
        assert str(exc) == 'local embedding request failed'
        assert exc.__suppress_context__
    else:
        raise AssertionError('remote inventory accepted')
    assert len(seen) == 2
    assert 'AMBIENT-SENTINEL' not in receipts.path.read_text()
    client.close(); hostile.close()
'''
        result = subprocess.run([sys.executable, '-B', '-c', textwrap.dedent(script)],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_real_native_runtime_in_fresh_process(self):
        # Runtime patches upstream once per process. Isolate this local installation
        # from the existing historical-cloud NativeContracts test class.
        script = r'''
import asyncio, json, os, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import httpx
from aobench.local_inference import LocalProfile, ENDPOINT
from aobench.runtime import install, Receipts
profile = LocalProfile('gpt-oss:20b', 'sha256:'+'a'*64, 'gpt-oss')
seen = []
def handler(request):
    assert str(request.url) == ENDPOINT+'/chat/completions'
    body = json.loads(request.content); seen.append(body)
    assert body['model'] == profile.model
    assert body['temperature'] == 0
    return httpx.Response(200, json={'id':'synthetic','object':'chat.completion','created':1,
        'model':profile.model,'choices':[{'index':0,'message':{'role':'assistant','content':'SELECT 1'},'finish_reason':'stop'}]})
with tempfile.TemporaryDirectory() as d:
    sync = httpx.Client(transport=httpx.MockTransport(handler), trust_env=False)
    asynchronous = httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
    with patch('aobench.local_inference.verify_profile', side_effect=lambda p:p), \
         patch('aobench.local_inference.transport_clients', return_value=(sync,asynchronous)), \
         patch('aobench.runtime._key', side_effect=AssertionError('credential read')):
        config = install(os.environ['AO_UPSTREAM'], Receipts(Path(d)/'receipts.jsonl'), local_profile=profile)
        assert config['local_profile'] == profile.metadata()
        assert config['model'] == config['routine_model'] == profile.model
        from auto_ontology.utils.llm_invoke import get_llm_client, get_non_reasoning_llm_client
        assert get_non_reasoning_llm_client(max_tokens=1024).invoke('synthetic').content == 'SELECT 1'
        try:
            get_llm_client(model='gpt-6.1-sol')
        except ValueError:
            pass
        else:
            raise AssertionError('cloud override accepted')
        from aobench.native import answer
        def episode(client, *args, **kwargs):
            assert client.invoke('synthetic').content == 'SELECT 1'
            return NS(submission=NS(sql='SELECT 1'), tool_calls=0)
        with patch('aobench.native.connector'), patch('aobench.native.schema_dump',return_value='CREATE TABLE x(a)'), \
             patch('aobench.native.install_budgets'), \
             patch('auto_ontology.retrieval.text_to_sql.react.loop.run_episode',side_effect=episode):
            for arm in ('raw','ontology','schema'):
                assert answer({'db_id':'synthetic','question':'synthetic','evidence':''}, {}, arm)['sql']=='SELECT 1'
        assert len(seen)==4
    sync.close(); asyncio.run(asynchronous.aclose())
'''
        result = subprocess.run([sys.executable, '-B', '-c', textwrap.dedent(script)],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
