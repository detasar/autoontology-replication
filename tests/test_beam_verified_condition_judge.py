"""Fabricated conditions only; no daemon, dataset, or provider access."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis import beam_verified_condition_judge as judge
from aobench.artifacts import digest, encoded, write_new

QWEN_MODEL = 'hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q6_K'
QWEN_SHA256 = 'ba5d8d5d5c6f694b40c423e4affdc2e169b0c3b3e3a0dd93ecfda711f6640ca7'


def job(number=1, mode='conjunction'):
    rubric = '  Describe the fictional lantern colour and location.\n'
    return {'id': f'{number:064x}', 'question': 'Describe the fictional lantern.',
            'answer': 'It is blue.', 'rubric': rubric, 'mode': mode,
            'conditions': ['The lantern is blue.', 'The lantern is in the shed.']
            if mode == 'conjunction' else [rubric]}


class FakeTransport:
    def __init__(self, *results):
        self.results = iter(results)
        self.sent = []
        self.checks = 0

    def __call__(self, request):
        self.sent.append(request)
        result = next(self.results)
        if isinstance(result, BaseException):
            raise result
        return result

    def verify(self):
        self.checks += 1


class PayloadTests(unittest.TestCase):
    def test_qwen_exact_payload_and_shared_schema(self):
        for mode in ('conjunction', 'retained'):
            with self.subTest(mode=mode):
                original = judge.payload(job(mode=mode))
                expected = {**original, 'model': QWEN_MODEL,
                            'options': {'temperature': 0, 'seed': 20261128, 'num_ctx': 8192,
                                        'num_predict': 256, 'repeat_penalty': 1,
                                        'presence_penalty': 0, 'frequency_penalty': 0}}
                request = judge.payload(job(mode=mode), profile='qwen38-q6')
                self.assertEqual(encoded(request), encoded(expected))
                self.assertEqual(encoded(original), encoded(judge.payload(job(mode=mode), profile='gemma')))
                self.assertEqual([m['role'] for m in request['messages']], ['system', 'user'])
        for field in ('thinking', 'reasoning', 'context', 'messages'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                judge.payload({**job(), field: 'invented reasoning'}, profile='qwen38-q6')
        with self.assertRaises(ValueError):
            judge.parse('{"c1":"F","c2":"N","thinking":"invented"}', job())

    def test_only_fixed_profiles(self):
        for profile in ('unknown', QWEN_MODEL, '', None):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                judge.payload(job(), profile=profile)
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                judge.LocalTransport(profile=profile)

    def test_exact_data_boundary_and_settings(self):
        request = judge.payload(job())
        data = json.loads(request['messages'][1]['content'])
        self.assertEqual(set(data), {'question', 'answer', 'rubric', 'mode', 'conditions'})
        self.assertEqual(data['conditions'], {'c1': job()['conditions'][0], 'c2': job()['conditions'][1]})
        self.assertNotIn(job()['id'], encoded(request).decode())
        self.assertEqual(request['messages'][0], {'role': 'system', 'content': judge.SYSTEM})
        self.assertEqual(request['options'], {'temperature': 0, 'seed': 20261127, 'num_ctx': 12288,
                         'num_predict': 384, 'repeat_penalty': 1, 'presence_penalty': 0,
                         'frequency_penalty': 0})
        self.assertEqual((request['model'], request['stream'], request['think'], request['keep_alive']),
                         ('gemma4:12b', False, False, '30m'))
        for field in ('arm', 'reference', 'audit', 'cohort'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                judge.payload({**job(), field: 'PRIVATE_SENTINEL'})

    def test_mixed_and_no_remapping(self):
        for content, score in [('{"c1":"F","c2":"N"}', .5),
                               ('{"c2":"F","c1":"N"}', .5),
                               ('{"c1":"F","c2":"F"}', 1.),
                               ('{"c1":"N","c2":"N"}', 0.)]:
            with self.subTest(content=content):
                marks = judge.parse(content, job())
                self.assertEqual(marks, json.loads(content))
                self.assertEqual(judge.grade(marks, job()), score)
                self.assertIs(type(judge.grade(marks, job())), float)

    def test_retained_partial_exact_whitespace(self):
        retained = job(mode='retained')
        self.assertEqual(judge.grade(judge.parse('{"c1":"P"}', retained), retained), .5)
        for value, expected in [('F', 1.), ('N', 0.)]:
            self.assertEqual(judge.grade({'c1': value}, retained), expected)
        retained['conditions'] = [retained['rubric'].strip()]
        with self.assertRaises(ValueError):
            judge.payload(retained)

    def test_invalid_outputs(self):
        for content in ['{"c1":"F","c1":"N","c2":"N"}', '{"c1":"F"}',
                        '{"c1":"F","c2":"N","c3":"N"}', '{"c1":"P","c2":"N"}',
                        '{"c1":true,"c2":"N"}', '{"c1":["F"],"c2":"N"}',
                        '[]', 'null', '```json\n{}\n```', '{} trailing',
                        '{"c1":NaN,"c2":"N"}']:
            with self.subTest(content=content), self.assertRaises(ValueError):
                judge.parse(content, job())

    def test_invalid_jobs(self):
        for changes in [{'conditions': ['one']}, {'conditions': ['one', 'one']},
                        {'conditions': ['one', ' ']}, {'conditions': ['one', 4]},
                        {'mode': 'split'}, {'id': 'UPPER'}, {'answer': None}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                judge.payload({**job(), **changes})


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plan = self.root/'plan.json'
        self.output = self.root/'private'
        self.jobs = [job(1), job(2, 'retained')]
        self.write_plan()

    def write_plan(self, metadata=None):
        self.plan.write_bytes(encoded({'metadata': metadata or {'private': 'PRIVATE_SENTINEL'},
                                      'jobs': self.jobs}))
        self.expected = digest(self.plan)

    def run_judge(self, client, *, profile='gemma'):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = judge.run(self.plan, self.expected, self.output, transport=client, profile=profile)
        self.assertNotIn('PRIVATE_SENTINEL', output.getvalue())
        return result

    def test_cross_profile_resume_refused_before_send(self):
        for first, second in [('gemma', 'qwen38-q6'), ('qwen38-q6', 'gemma')]:
            for complete in (False, True):
                with self.subTest(first=first, complete=complete):
                    self.output = self.root/f'{first}-{complete}'
                    client = FakeTransport('{"c1":"F","c2":"N"}',
                                           '{"c1":"P"}' if complete else KeyboardInterrupt())
                    if complete:
                        self.run_judge(client, profile=first)
                    else:
                        with self.assertRaises(KeyboardInterrupt):
                            self.run_judge(client, profile=first)
                    before = {p: p.read_bytes() for p in self.output.rglob('*.json')}
                    other = FakeTransport()
                    with self.assertRaises(ValueError):
                        self.run_judge(other, profile=second)
                    self.assertEqual((other.sent, other.checks), ([], 0))
                    self.assertEqual({p: p.read_bytes() for p in before}, before)
                    self.run_judge(FakeTransport('{"c1":"P"}'), profile=first)

    def test_qwen_manifest_and_daemon_checks(self):
        self.jobs = [job()]
        self.write_plan()
        tag = {'name': QWEN_MODEL, 'model': QWEN_MODEL, 'digest': QWEN_SHA256}
        response = {'model': QWEN_MODEL, 'done': True, 'done_reason': 'stop',
                    'message': {'role': 'assistant', 'content': '{"c1":"F","c2":"N"}'}}
        for changed_digest in (False, True):
            with self.subTest(changed_digest=changed_digest):
                self.output = self.root/f'qwen-{changed_digest}'
                after = {**tag, 'digest': '0'*64} if changed_digest else tag
                replies = [{'version': '0.40.18'}, {'models': [tag]}, response,
                           {'version': '0.40.18'}, {'models': [after]}]
                with patch.object(judge.LocalTransport, 'request', side_effect=replies) as request:
                    if changed_digest:
                        with self.assertRaises(ValueError):
                            self.run_judge(None, profile='qwen38-q6')
                    else:
                        self.run_judge(None, profile='qwen38-q6')
                self.assertEqual([c.args[0] for c in request.call_args_list],
                                 ['/api/version', '/api/tags', '/api/chat', '/api/version', '/api/tags'])
                expected_payload = judge.payload(job(), profile='qwen38-q6')
                self.assertEqual(request.call_args_list[2].args[1], expected_payload)
                manifest = json.loads((self.output/'manifest.json').read_bytes())
                self.assertEqual(set(manifest), {'version', 'plan_sha256', 'source_sha256', 'model',
                                                'model_sha256', 'ollama_version', 'payload_sha256'})
                self.assertEqual((manifest['model'], manifest['model_sha256']), (QWEN_MODEL, QWEN_SHA256))
                self.assertEqual(manifest['source_sha256'], digest(judge.SOURCE))
                self.assertEqual(manifest['payload_sha256'], {job()['id']: judge.sha(encoded(expected_payload))})
                records = list((self.output/'decisions').glob('*.json'))
                self.assertEqual(len(records), 0 if changed_digest else 1)
                if records:
                    self.assertEqual(set(json.loads(records[0].read_bytes())),
                                     {'id', 'payload_sha256', 'manifest_sha256', 'marks', 'grade', 'seconds'})
                self.assertEqual((self.output/'report.json').exists(), not changed_digest)

    def test_cli_profile_selection(self):
        args = ['--plan', str(self.plan), '--sha256', self.expected, '--output', str(self.output)]
        for profile in ('gemma', 'qwen38-q6'):
            with patch.object(judge, 'run') as run:
                self.assertEqual(judge.main(args + ([] if profile == 'gemma' else ['--profile', profile])), 0)
            run.assert_called_once_with(self.plan, self.expected, self.output, profile=profile)

    def test_interruption_resume_and_completed_no_send(self):
        client = FakeTransport('{"c1":"F","c2":"N"}', KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.run_judge(client)
        first = self.output/'decisions'/f'{self.jobs[0]["id"]}.json'
        original = first.read_bytes()
        self.assertFalse((self.output/'report.json').exists())
        self.assertEqual(len(list((self.output/'decisions').glob('*.json'))), 1)
        client = FakeTransport('{"c1":"P"}')
        report = self.run_judge(client)
        self.assertEqual((report['status'], report['count'], len(client.sent), client.checks),
                         ('COMPLETE', 2, 1, 1))
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(os.stat(self.output).st_mode & 0o777, 0o700)
        self.assertNotIn('PRIVATE_SENTINEL', (self.output/'report.json').read_text())
        self.assertEqual(self.run_judge(FakeTransport()), report)

    def test_failed_parse_unscored_then_explicit_resume(self):
        with self.assertRaises(ValueError):
            self.run_judge(FakeTransport('{"c1":"F"}'))
        self.assertEqual(list((self.output/'decisions').iterdir()), [])
        self.run_judge(FakeTransport('{"c1":"N","c2":"F"}', '{"c1":"N"}'))

    def test_transport_failure_unscored(self):
        with self.assertRaises(OSError):
            self.run_judge(FakeTransport(OSError('PRIVATE_SENTINEL')))
        self.assertEqual(list((self.output/'decisions').iterdir()), [])

    def test_postcheck_failure_unscored(self):
        client = FakeTransport('{"c1":"F","c2":"N"}')
        with patch.object(client, 'verify', side_effect=ValueError('private')):
            with self.assertRaises(ValueError):
                self.run_judge(client)
        self.assertEqual(list((self.output/'decisions').iterdir()), [])

    def test_plan_hash_and_manifest_binding(self):
        self.expected = 'f'*64
        with self.assertRaises(ValueError):
            self.run_judge(FakeTransport())
        self.assertFalse(self.output.exists())
        self.expected = digest(self.plan)
        with self.assertRaises(KeyboardInterrupt):
            self.run_judge(FakeTransport(KeyboardInterrupt()))
        self.write_plan({'changed': True})
        with self.assertRaises(ValueError):
            self.run_judge(FakeTransport())

    def test_source_binding(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_judge(FakeTransport(KeyboardInterrupt()))
        alternate_source = self.root/'alternate.py'
        alternate_source.write_text('# different instrument\n')
        with patch.object(judge, 'SOURCE', alternate_source), self.assertRaises(ValueError):
            self.run_judge(FakeTransport())

    def test_transplanted_decision_from_different_plan_refused(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_judge(FakeTransport('{"c1":"F","c2":"N"}', KeyboardInterrupt()))
        name = self.jobs[0]['id'] + '.json'
        original = (self.output/'decisions'/name).read_bytes()
        first_manifest = json.loads((self.output/'manifest.json').read_bytes())
        self.output = self.root/'other-private'
        self.write_plan({'different_plan': True})
        with self.assertRaises(KeyboardInterrupt):
            self.run_judge(FakeTransport(KeyboardInterrupt()))
        other_manifest = json.loads((self.output/'manifest.json').read_bytes())
        self.assertEqual(first_manifest['payload_sha256'], other_manifest['payload_sha256'])
        self.assertNotEqual(first_manifest['plan_sha256'], other_manifest['plan_sha256'])
        row = json.loads(original)
        self.assertEqual(row['manifest_sha256'], judge.sha(encoded(first_manifest)))
        (self.output/'decisions'/name).write_bytes(original)
        client = FakeTransport()
        with self.assertRaises(ValueError):
            self.run_judge(client)
        self.assertEqual(client.sent, [])
        self.assertFalse((self.output/'report.json').exists())

    def test_validate_all_jobs_before_output(self):
        self.jobs[1]['conditions'] = ['wrong']
        self.write_plan()
        with self.assertRaises(ValueError):
            self.run_judge(FakeTransport())
        self.assertFalse(self.output.exists())

    def test_duplicate_plan_keys_or_ids(self):
        for raw in [b'{"metadata":{},"metadata":{},"jobs":[]}',
                    encoded({'metadata': {}, 'jobs': [job(), job()]})]:
            self.plan.write_bytes(raw)
            self.expected = digest(self.plan)
            with self.assertRaises(ValueError):
                self.run_judge(FakeTransport())
            self.assertFalse(self.output.exists())

    def test_corrupt_or_unexpected_decision_before_any_send(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_judge(FakeTransport('{"c1":"F","c2":"N"}', KeyboardInterrupt()))
        record = self.output/'decisions'/f'{job()["id"]}.json'
        original = record.read_bytes()
        for change in [{'payload_sha256': '0'*64}, {'manifest_sha256': '0'*64},
                       {'grade': 1}, {'seconds': -1},
                       {'seconds': True}, {'marks': {'c1': 'F'}}, {'extra': 'private'}]:
            row = json.loads(original)
            row.update(change)
            record.write_bytes(encoded(row))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_judge(FakeTransport())
        record.write_bytes(original)
        write_new(self.output/'decisions'/('f'*64 + '.json'), json.loads(original))
        with self.assertRaises(ValueError):
            self.run_judge(FakeTransport())

    def test_linked_write_survives_interruption(self):
        def publish_then_interrupt(path, value):
            write_new(path, value)
            if Path(path).parent.name == 'decisions':
                raise KeyboardInterrupt()
        with patch.object(judge, 'write_new', side_effect=publish_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run_judge(FakeTransport('{"c1":"N","c2":"F"}'))
        self.run_judge(FakeTransport('{"c1":"P"}'))

    def test_resume_syncs_after_link_before_directory_fsync(self):
        self.jobs = [job()]
        self.write_plan()
        real_fsync = os.fsync
        for artifact in ('decision', 'report'):
            with self.subTest(artifact=artifact):
                self.output = self.root/artifact
                record = self.output/'decisions'/(self.jobs[0]['id'] + '.json')
                target = record if artifact == 'decision' else self.output/'report.json'
                interrupted = False

                def interrupt_directory_sync(fd):
                    nonlocal interrupted
                    info = os.fstat(fd)
                    if target.exists():
                        directory = target.parent.stat()
                        if (info.st_dev, info.st_ino) == (directory.st_dev, directory.st_ino):
                            interrupted = True
                            raise KeyboardInterrupt()
                    return real_fsync(fd)

                with patch.object(judge.os, 'fsync', side_effect=interrupt_directory_sync):
                    with self.assertRaises(KeyboardInterrupt):
                        self.run_judge(FakeTransport('{"c1":"F","c2":"N"}'))
                self.assertTrue(interrupted)
                original = record.read_bytes()
                linked = target.read_bytes()
                events = []
                real_sync = judge.sync_directory

                def sync(path):
                    events.append(('sync', Path(path).resolve()))
                    return real_sync(path)

                def publish(path, value):
                    events.append(('write', Path(path).resolve()))
                    return write_new(path, value)

                client = FakeTransport()
                with patch.object(judge, 'sync_directory', side_effect=sync), \
                        patch.object(judge, 'write_new', side_effect=publish):
                    report = self.run_judge(client)
                self.assertEqual(report['status'], 'COMPLETE')
                self.assertEqual((client.sent, client.checks), ([], 0))
                self.assertEqual(record.read_bytes(), original)
                self.assertEqual(target.read_bytes(), linked)
                self.assertEqual(events[0], ('sync', (self.output/'decisions').resolve()))
                self.assertIn(('sync', self.output.resolve()) if artifact == 'report' else
                              ('write', (self.output/'report.json').resolve()), events[1:])

    def test_resume_sync_failure_prevents_completion(self):
        self.jobs = [job()]
        self.write_plan()
        def publish_then_interrupt(path, value):
            write_new(path, value)
            raise KeyboardInterrupt()
        with patch.object(judge, 'immutable', side_effect=publish_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run_judge(FakeTransport('{"c1":"F","c2":"N"}'))
        client = FakeTransport()
        with patch.object(judge, 'sync_directory', side_effect=OSError('private')):
            with self.assertRaises(OSError):
                self.run_judge(client)
        self.assertEqual(client.sent, [])
        self.assertFalse((self.output/'report.json').exists())

    def test_output_disjoint_and_symlink(self):
        with self.assertRaises(ValueError):
            judge.run(self.plan, self.expected, self.root, transport=FakeTransport())
        target = self.root/'elsewhere'
        target.mkdir()
        self.output.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.run_judge(FakeTransport())
        self.assertEqual(list(target.iterdir()), [])

    def test_lock_nonblocking(self):
        import fcntl
        self.output.mkdir(mode=0o700)
        with (self.output/'.writer.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.run_judge(FakeTransport())

    def test_private_cli_failure_and_interrupt(self):
        args = ['--plan', str(self.plan), '--sha256', self.expected, '--output', str(self.output)]
        for error, code in [(ValueError('PRIVATE_SENTINEL'), 1), (KeyboardInterrupt(), 130)]:
            with patch.object(judge, 'run', side_effect=error), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(judge.main(args), code)
            self.assertNotIn('PRIVATE_SENTINEL', out.getvalue())


class TransportTests(unittest.TestCase):
    def test_qwen_identity_and_reasoning_envelope(self):
        request = judge.payload(job(), profile='qwen38-q6')
        tag = {'name': QWEN_MODEL, 'model': QWEN_MODEL, 'digest': QWEN_SHA256}
        response = {'model': QWEN_MODEL, 'done': True, 'done_reason': 'stop',
                    'message': {'role': 'assistant', 'content': '{"c1":"F","c2":"N"}'}}

        def client_for(reply, models=None):
            client = judge.LocalTransport(profile='qwen38-q6')
            client.request = unittest.mock.Mock(side_effect=[
                {'version': '0.40.18'}, {'models': [tag] if models is None else models}, reply])
            return client

        for thinking in (None, ''):
            reply = {**response, 'message': {**response['message'], 'thinking': thinking}}
            self.assertEqual(client_for(reply)(request), response['message']['content'])
        bad_replies = [{**response, 'model': judge.MODEL},
                       {**response, 'thinking': 'invented reasoning'}]
        for field, value in [('thinking', 'invented reasoning'), ('thinking', ' '),
                             ('tool_calls', [{}]), ('function_call', {'name': 'invented'})]:
            bad_replies.append({**response, 'message': {**response['message'], field: value}})
        for reply in bad_replies:
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                client_for(reply)(request)
        for models in ([], [tag, tag], [{'name': judge.MODEL, 'digest': judge.MODEL_SHA256}],
                       [{**tag, 'digest': judge.MODEL_SHA256}], [{**tag, 'model': judge.MODEL}],
                       [{**tag, 'remote_model': 'invented'}]):
            client = client_for(response, models)
            with self.subTest(models=models), self.assertRaises(ValueError):
                client(request)
            self.assertEqual([c.args[0] for c in client.request.call_args_list], ['/api/version', '/api/tags'])
        client = client_for(response)
        with self.assertRaises(ValueError):
            client(judge.payload(job()))
        client.request.assert_not_called()

    def client(self, response=None):
        client = judge.LocalTransport()
        client.request = unittest.mock.Mock(side_effect=[
            {'version': judge.VERSION}, {'models': [{'name': judge.MODEL, 'digest': judge.MODEL_SHA256}]},
            response or {'model': judge.MODEL, 'done': True, 'done_reason': 'stop',
                         'message': {'role': 'assistant', 'content': '{"c1":"P"}'}}])
        return client

    def test_pinned_identity_before_send_and_envelope(self):
        client = self.client()
        self.assertEqual(client(judge.payload(job(mode='retained'))), '{"c1":"P"}')
        self.assertEqual([c.args[0] for c in client.request.call_args_list],
                         ['/api/version', '/api/tags', '/api/chat'])
        for change in [{'model': 'other'}, {'done': False}, {'done_reason': 'length'},
                       {'message': {'role': 'user', 'content': '{}'}},
                       {'message': {'role': 'assistant', 'content': '{}', 'tool_calls': [{}]}}]:
            response = {'model': judge.MODEL, 'done': True, 'done_reason': 'stop',
                        'message': {'role': 'assistant', 'content': '{}'}}
            response.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.client(response)(judge.payload(job()))

    def test_wrong_version_manifest_or_cloud_refused(self):
        cases = [[{'version': 'different'}]]
        for change in [{'digest': '0'*64}, {'remote_host': 'https://example.invalid'},
                       {'cloud': True}, {'model': 'other'}]:
            tag = {'name': judge.MODEL, 'digest': judge.MODEL_SHA256, **change}
            cases.append([{'version': judge.VERSION}, {'models': [tag]}])
        for responses in cases:
            client = judge.LocalTransport()
            with patch.object(client, 'request', side_effect=responses), self.assertRaises(ValueError):
                client(judge.payload(job()))

    def test_no_proxy_redirect_or_other_path(self):
        real_build = judge.urllib.request.build_opener
        with patch.object(judge.urllib.request, 'build_opener', wraps=real_build) as build:
            client = judge.LocalTransport()
        handlers = build.call_args.args
        self.assertEqual(handlers[0].proxies, {})
        self.assertIsInstance(handlers[1], judge.NoRedirect)
        with self.assertRaises(ValueError):
            handlers[1].redirect_request(None, None, 302, 'redirect', {}, 'https://example.invalid')
        for path, body in [('/api/pull', {}), ('http://example.invalid', None), ('/api/chat', None)]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                client.request(path, body)


if __name__ == '__main__':
    unittest.main()
