"""Mocked official Codex exec events through the native controller; no inference."""
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from aobench import agentic_beam as beam
from aobench import agentic_beam_codex as codex
from aobench import agentic_beam_evidence as evidence
from aobench.artifacts import encoded


USAGE = {'input_tokens': 100, 'cached_input_tokens': 0, 'cache_write_input_tokens': 0,
         'output_tokens': 20, 'reasoning_output_tokens': 0}
NOTICE = {'type': 'item.completed', 'item': {'id': 'item_0', 'type': 'error',
          'message': 'Code Mode is unavailable because code-mode host is disabled. '
                     'Code mode will fail closed; enable `features.code_mode_host` '
                     'and install `codex-code-mode-host`.'}}


def canary_events(text, thread=None):
    # Installed CLI ceremony, with synthetic reply text and no reasoning item.
    rows = events(text, thread)
    return [rows[0], deepcopy(NOTICE), rows[1], rows[3], rows[4]]


def events(text, thread=None):
    return [{'type': 'thread.started', 'thread_id': thread or str(uuid.uuid4())},
            {'type': 'turn.started'},
            {'type': 'item.completed', 'item': {'id': 'item_0', 'type': 'reasoning', 'text': 'Think'}},
            {'type': 'item.completed', 'item': {'id': 'item_1', 'type': 'agent_message', 'text': text}},
            {'type': 'turn.completed', 'usage': USAGE}]


def stream(rows):
    return b''.join(encoded(row) for row in rows)


def reconnect_events(recovered=False, cause='failed'):
    rows = canary_events('fictional unsubmitted response')

    def retries(numbers, diagnostic='failed'):
        return [{'type': 'error', 'message':
                 f'Reconnecting... {n}/5 (workspace routing discovery {diagnostic})'}
                for n in numbers]

    if recovered:
        return rows[:3] + retries([2], 'timed out') + rows[3:]
    fallback = {'type': 'item.completed', 'item': {'id': 'item_2', 'type': 'error',
                'message': 'Falling back from WebSockets to HTTPS transport. '
                           'workspace routing discovery failed'}}
    return rows[:3] + retries(range(2, 6)) + [fallback] + retries(range(1, 6)) + [
        {'type': 'error', 'message': f'workspace routing discovery {cause}'},
        {'type': 'turn.failed', 'error': {'message': f'workspace routing discovery {cause}'}}]


class CodexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.output = self.root / 'run'
        self.cli = self.root / 'codex'
        self.cli.write_bytes(b'fictional executable, never executed')
        self.cli.chmod(0o700)
        self.calls = []
        self.thread = None
        self.behavior = 'ok'
        self.embedding = beam.local.LocalProfile(
            beam.EMBED_MODEL, 'sha256:' + beam.EMBED_DIGEST, family='gemma3')

    def process(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        self.assertNotIn('OPENAI_API_KEY', kwargs['env'])
        self.assertNotIn('CODEX_API_KEY', kwargs['env'])
        self.assertNotIn('OPENAI_BASE_URL', kwargs['env'])
        self.assertNotIn('CODEX_HOME', kwargs['env'])
        self.assertNotIn('ANTHROPIC_API_KEY', kwargs['env'])
        if argv[1] == '--version':
            return SimpleNamespace(returncode=0, stdout=('codex-cli ' + codex.VERSION + '\n').encode(), stderr=b'')
        if argv[1:] == ['login', 'status']:
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'Logged in using ChatGPT\n')
        cwd = Path(kwargs['cwd'])
        self.assertEqual(list(cwd.iterdir()), [])
        self.assertEqual(argv, codex.arguments(self.cli, cwd))
        request = beam.strict_json(kwargs['input'].split(b'\n\n', 1)[1])
        value = ('x' * 12001 if self.behavior == 'oversized' else
                 'é' * 12001 if self.behavior == 'oversized_unicode' else 'fictional')
        text = json.dumps({'history': request['history'], 'op': 'insufficient', 'text': value})
        if self.behavior == 'oversized_unopened_answer':
            self.assertIn('p0', request['seen_passages'])
            self.assertNotIn('p0', request['opened_passages'])
            text = json.dumps({'history': request['history'], 'op': 'answer',
                               'text': 'x' * 11720, 'citations': ['p0']})
        rows = events(text, self.thread)
        if self.behavior in ('reconnect_failure', 'reconnect_recovered',
                             'reconnect_failure_after_tool', 'reconnect_recovered_after_tool'):
            if self.behavior.endswith('_after_tool') and not request['opened_passages']:
                action = {'history': request['history'], 'op': 'open',
                          'passage_id': request['seed_candidates'][0]['id'], 'page': 0}
                rows = events(json.dumps(action))
            else:
                recovered = self.behavior.startswith('reconnect_recovered')
                kwargs['stdout'].write(stream(reconnect_events(recovered)))
                return SimpleNamespace(returncode=0 if recovered else 1)
        if self.behavior == 'startup_notice':
            rows = canary_events(text, self.thread)
        elif self.behavior == 'startup_notice_truncated':
            rows = canary_events(text, self.thread)
            raw = stream(rows[:1]) + json.dumps(rows[1], separators=(',', ':')).encode()[:-20]
            kwargs['stdout'].write(raw)
            return SimpleNamespace(returncode=1)
        if self.behavior == 'tool':
            rows[2]['item']['type'] = 'command_execution'
        elif self.behavior == 'cross_history':
            rows[3]['item']['text'] = text.replace('fictional', 'foreign', 1)
        if self.behavior in ('error', 'turn_failed', 'truncated'):
            raw = stream(rows[:2])
            if self.behavior == 'error':
                raw += stream([{'type': 'error', 'message': 'ordinary failure'}])
            elif self.behavior == 'turn_failed':
                raw += stream([{'type': 'error', 'message': 'ordinary failure'},
                               {'type': 'turn.failed', 'error': {'message': 'ordinary failure'}}])
            else:
                raw += b'{"type":"item.completed","item":{"id":"item_2","type":"agent_message","text":"partial'
            kwargs['stdout'].write(raw)
            return SimpleNamespace(returncode=1)
        if self.behavior in ('timeout', 'interrupt', 'exit'):
            kwargs['stdout'].write(stream(rows[:2]))
            kwargs['stderr'].write(b'fictional transport diagnostic')
            if self.behavior == 'timeout':
                raise subprocess.TimeoutExpired(argv, 300)
            if self.behavior == 'interrupt':
                raise KeyboardInterrupt()
            return SimpleNamespace(returncode=1)
        kwargs['stdout'].write(stream(rows))
        return SimpleNamespace(returncode=0)

    def transport(self, _path, *, profile, receipts):
        class Sync:
            def post(inner, url, json):
                started, cid = time.monotonic(), uuid.uuid4().hex
                receipts.emit('embedding', started, status='started', call_id=cid, **profile.metadata())
                receipts.emit('embedding', started, call_id=cid, request_status='succeeded', **profile.metadata())
                return SimpleNamespace(content=encoded({'model': beam.EMBED_MODEL,
                    'data': [{'index': 0, 'embedding': [1.] + [0.] * 767}]}),
                    raise_for_status=lambda: None)
            def close(inner):
                pass
        class Async:
            async def aclose(inner):
                pass
        return Sync(), Async()

    def execute(self):
        with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
             patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())), \
             patch.object(codex.subprocess, 'run', side_effect=self.process), \
             patch.object(beam.local, 'isolate_environment'), \
             patch.object(beam.local, 'verify_profile', return_value=self.embedding), \
             patch.object(beam.local, 'transport_clients', side_effect=self.transport), \
             patch.dict(os.environ, {'OPENAI_API_KEY': 'withheld', 'CODEX_API_KEY': 'withheld',
                                     'OPENAI_BASE_URL': 'withheld', 'CODEX_HOME': '/withheld',
                                     'ANTHROPIC_API_KEY': 'withheld'}), \
             patch('socket.create_connection', side_effect=AssertionError('no network')):
            try:
                report = beam.execute(*beam.synthetic(), self.output,
                                      lambda audit: codex.adapters(self.cli, audit),
                                      decision_binding=codex.BINDING)
            except KeyboardInterrupt:
                report = None
            verified = evidence.verify(self.output)
        return report, verified

    def reconcile(self):
        with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
             patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())):
            return evidence.verify(self.output)

    def change_events(self, transform):
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            for episode, idx, raw in db.execute('SELECT episode,idx,raw FROM events').fetchall():
                db.execute('UPDATE events SET raw=? WHERE episode=? AND idx=?',
                           (encoded(transform(beam.strict_json(raw))), episode, idx))

    def test_native_controller_and_read_only_verifier(self):
        report, verified = self.execute()
        self.assertEqual(report['insufficient'], 4)
        self.assertEqual(verified['statuses'], {'insufficient': 4})
        self.assertEqual(len([a for a, _ in self.calls if a[1] == 'exec']), 4)
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        self.reconcile()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.iterdir()})
        self.assertNotIn('fictional', json.dumps(verified))
        self.assertNotIn(str(self.cli), json.dumps(verified))

    def test_exact_subscription_startup_arguments(self):
        disabled = ('shell_tool unified_exec unified_exec_tty shell_snapshot apps plugins '
                    'remote_plugin recommended_plugins hooks browser_use browser_use_external '
                    'computer_use image_generation view_image multi_agent multi_agent_v2 '
                    'memories skill_search code_mode code_mode_host goals sleep_tool tool_suggest '
                    'daemon_auto_start api_key_model_discovery unbounded_connection_retries').split()
        config = ['model_reasoning_effort="low"', 'model_provider="openai"',
                  'forced_login_method="chatgpt"', 'web_search="disabled"',
                  'approval_policy="never"', 'project_doc_max_bytes=0', 'agents.enabled=false',
                  'mcp_servers={}', 'plugins={}', 'notify=[]', 'history.persistence="none"',
                  'features.skip_host_skill_discovery=true', 'suppress_unstable_features_warning=true']
        expected = [str(self.cli), 'exec', '--cd', str(self.root), '--ignore-user-config',
                    '--ignore-rules', '--ephemeral', '--sandbox', 'read-only',
                    '--skip-git-repo-check', '--json', '-m', 'gpt-6.1-terra']
        for flag, values in (('--disable', disabled), ('-c', config)):
            for value in values:
                expected += [flag, value]
        self.assertEqual(codex.arguments(self.cli, self.root), expected + ['-'])

    def test_installed_startup_notice_ceremony_and_archived_no_notice(self):
        rows = canary_events('fictional')
        raw = b''.join((json.dumps(row, separators=(',', ':')) + '\n').encode() for row in rows)
        parsed = codex.parse_stream(raw)
        self.assertTrue(parsed['completed'])
        self.assertFalse(parsed['failed'])
        self.assertEqual(parsed['text'], 'fictional')
        self.assertEqual(parsed['usage'], USAGE)
        self.assertEqual(parsed, codex.parse_stream(stream([rows[0], *rows[2:]])))
        self.behavior = 'startup_notice'
        report, verified = self.execute()
        self.assertEqual(report['insufficient'], 4)
        self.assertEqual(verified['statuses'], {'insufficient': 4})

    def test_startup_notice_partial_prefixes_and_raw_failure_preserved(self):
        rows = canary_events('fictional')
        base = stream(rows[:1])
        for notice in (stream([NOTICE]).rstrip(b'\n'),
                       json.dumps(NOTICE, separators=(',', ':')).encode()):
            for cut in range(1, len(notice)):
                with self.subTest(notice=notice, cut=cut):
                    parsed = codex.parse_stream(base + notice[:cut], complete=False)
                    self.assertFalse(parsed['completed'])
                    self.assertIsNone(parsed['text'])
                    self.assertIsNone(parsed['usage'])
        parsed = codex.parse_stream(stream(rows[:2]), complete=False)
        self.assertFalse(parsed['completed'])
        self.assertIsNone(parsed['text'])
        self.behavior = 'startup_notice_truncated'
        report, verified = self.execute()
        self.assertEqual(report['operational_failures'], 4)
        self.assertEqual(verified['statuses'], {'decision_error': 4})
        receipts = [beam.strict_json(line) for line in
                    (self.output / 'receipts.jsonl').read_bytes().splitlines()]
        failed = [r for r in receipts if r['kind'] == 'decision' and r['status'] == 'failed']
        self.assertEqual(len(failed), 4)
        for receipt in failed:
            raw = bytes.fromhex(receipt['raw_hex'])
            # Threads vary per mocked call; the interrupted notice bytes do not.
            self.assertIn(b'thread.started', raw.splitlines()[0])
            self.assertEqual(raw.splitlines()[1], json.dumps(NOTICE, separators=(',', ':')).encode()[:-20])
            self.assertEqual(receipt['raw_sha256'], beam.sha(raw))
            self.assertNotIn('text', receipt)
            self.assertNotIn('usage', receipt)

    def test_startup_notice_rejects_other_items_duplicates_and_wrong_phase(self):
        rows = canary_events('fictional')
        invalid = [rows[:2] + [deepcopy(NOTICE)] + rows[2:],
                   [deepcopy(NOTICE)] + rows,
                   [rows[0], rows[2], deepcopy(NOTICE), *rows[3:]],
                   rows + [deepcopy(NOTICE)],
                   rows[:2] + [rows[-1]]]
        another = deepcopy(NOTICE)
        another['item']['id'] = 'item_9'
        invalid.append(rows[:2] + [another] + rows[2:])
        reused = deepcopy(rows)
        reused[3]['item']['id'] = 'item_0'
        invalid.append(reused)
        mutations = [('message', 'ordinary failure'), ('message', NOTICE['item']['message'] + ' '),
                     ('type', 'command_execution'), ('type', 'mcp_tool_call'),
                     ('type', 'web_search'), ('type', 'agent_message'), ('id', 'wrong'),
                     ('extra', 'forbidden')]
        for key, value in mutations:
            changed = deepcopy(rows)
            changed[1]['item'][key] = value
            invalid.append(changed)
        for changed in invalid:
            for complete in (True, False):
                with self.subTest(rows=changed, complete=complete), self.assertRaises(ValueError):
                    codex.parse_stream(stream(changed), complete=complete)
        base = stream(rows[:1])
        bad_tails = [b'{"type":"item.started","item":',
                     b'{"type":"item.completed","item":{"type":"command_execution',
                     b'{"type":"item.completed","item":{"type":"error","message":"ordinary',
                     b'{"type":"item.completed","item":{"type":"error","message":"Code ModeX',
                     b'{"type":"item.completed","item":{"text":"',
                     b'{"type":"item.completed","item":{"type":"error","message":"\xc3']
        for tail in bad_tails:
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                codex.parse_stream(base + tail, complete=False)
        for prefix in (stream(rows[:2]), stream(rows[:3])):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                codex.parse_stream(prefix + b'{"type":"item.completed","item":{"type":"error',
                                   complete=False)
        with self.assertRaises(ValueError):
            codex.parse_stream(stream(rows[:3]) +
                               b'{"type":"item.completed","item":{"id":"item_0","text":"',
                               complete=False)

    def test_exact_saved_text_and_usage_bound_to_raw_stream(self):
        self.execute()
        for field in ('text', 'usage'):
            original = (self.output / 'audit.sqlite3').read_bytes()
            def forge(e):
                if e['kind'] == 'model_output':
                    e['result'][field] = 'forged'
                return e
            self.change_events(forge)
            with self.assertRaises(ValueError):
                self.reconcile()
            (self.output / 'audit.sqlite3').write_bytes(original)

    def test_duplicate_threads_rejected(self):
        self.thread = str(uuid.uuid4())
        with self.assertRaisesRegex(ValueError, 'duplicate returned thread'):
            self.execute()

    def test_tool_event_is_honest_failure_but_cannot_be_accepted_evidence(self):
        self.behavior = 'tool'
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(beam.inspect_output(self.output)['operational_failures'], 4)

    def test_timeout_and_exit_preserve_raw_failure(self):
        for behavior in ('timeout', 'exit'):
            self.output = self.root / behavior
            self.behavior = behavior
            report, verified = self.execute()
            self.assertEqual(report['operational_failures'], 4)
            self.assertEqual(verified['statuses'], {'decision_error': 4})
            raw = (self.output / 'receipts.jsonl').read_bytes()
            self.assertIn(b'raw_sha256', raw)
            self.assertNotIn(b'withheld', raw)

    def test_native_successful_oversized_action_is_context_failure_in_both_arms(self):
        for behavior in ('oversized', 'oversized_unicode', 'oversized_unopened_answer'):
            with self.subTest(behavior=behavior):
                self.output = self.root / behavior
                self.behavior = behavior
                report, verified = self.execute()
                self.assertEqual(report['operational_failures'], 4)
                self.assertEqual(verified['statuses'], {'context_error': 4})
                with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
                     patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())), \
                     evidence.sealed_source(self.output) as source:
                    rows, _ = evidence.reconcile(source[1], source[2], source[3])
                    self.assertTrue(all(r['reply'] is None and r['assigned_score'] == 0
                                        for r in rows))
                    failures = [e for e in source[2] if e['kind'] == 'failure']
                    self.assertEqual({e['arm'] for e in failures}, {'vector', 'graph'})
                    self.assertTrue(all(e['exception_type'] == 'ContextError' and
                                        not e.get('attempted_action') for e in failures))
                    self.assertTrue(all(r['status'] == 'ok' for r in
                        (beam.strict_json(line) for line in source[3].splitlines())
                        if r['kind'] == 'decision' and r['status'] != 'started'))

    def test_episode_failure_classification_cannot_be_forged(self):
        for behavior in ('timeout', 'exit', 'error', 'cross_history', 'ok', 'interrupt'):
            self.output = self.root / behavior
            self.behavior = behavior
            self.execute()
            original = (self.output / 'audit.sqlite3').read_bytes()
            for label, exception in (('context_error', 'ContextError'),
                                     ('malformed_decision', 'MalformedDecision'),
                                     ('decision_error', 'KeyboardInterrupt'),
                                     ('interrupted', 'KeyboardInterrupt')):
                with self.subTest(behavior=behavior, label=label):
                    def forge(e):
                        if e['kind'] in ('action', 'failure'):
                            e.pop('action', None)
                            e.pop('response', None)
                            e.update(kind='failure', status=label, exception_type=exception,
                                     message='event exceeds context capacity without a fitting page')
                        return e
                    self.change_events(forge)
                    with sqlite3.connect(self.output / 'audit.sqlite3') as db:
                        saved = db.execute("SELECT value FROM meta WHERE key='episodes'").fetchone()
                    if saved:
                        summaries = beam.strict_json(saved[0])
                        for row in summaries:
                            row['status'] = label
                            for diagnostic in row['operational_errors']:
                                diagnostic.update(status=label, exception_type=exception)
                        self.change_meta('episodes', summaries)
                    # A real interrupt remains an interrupt; malformed output
                    # remains malformed. All other relabels must be rejected.
                    if not ((behavior == 'interrupt' and label == 'interrupted') or
                            (behavior == 'cross_history' and label == 'malformed_decision')):
                        with self.assertRaises(ValueError):
                            self.reconcile()
                    (self.output / 'audit.sqlite3').write_bytes(original)

    def test_interrupt_retains_incomplete_assignments(self):
        self.behavior = 'interrupt'
        _, verified = self.execute()
        self.assertEqual(verified['recorded_status'], 'interrupted')
        self.assertEqual(verified['scheduled'], 4)
        self.assertNotIn('insufficient', verified['statuses'])

    def test_cross_history_becomes_malformed_without_repair(self):
        self.behavior = 'cross_history'
        report, verified = self.execute()
        self.assertEqual(report['operational_failures'], 4)
        self.assertEqual(verified['statuses'], {'malformed_decision': 4})

    def test_mutated_route_raw_digest_launch_and_magic_attestation_rejected(self):
        self.execute()
        path = self.output / 'receipts.jsonl'
        original = path.read_bytes()
        rows = [beam.strict_json(line) for line in original.splitlines()]
        index = next(i for i, row in enumerate(rows) if row['kind'] == 'decision')
        for key, value in [('endpoint', 'https://api.openai.com'), ('attestation', 'verified'),
                           ('input_sha256', '0' * 64), ('launch', {}), ('route', 'arbitrary')]:
            changed = deepcopy(rows)
            changed[index][key] = value
            path.write_bytes(stream(changed))
            with self.assertRaises((ValueError, KeyError)):
                self.reconcile()
        path.write_bytes(original)
        index += 1
        changed = deepcopy(rows)
        changed[index]['raw_sha256'] = '0' * 64
        path.write_bytes(stream(changed))
        with self.assertRaises(ValueError):
            self.reconcile()

    def change_meta(self, key, value=None, *, remove=False):
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            if remove:
                db.execute('DELETE FROM meta WHERE key=?', (key,))
            else:
                db.execute('UPDATE meta SET value=? WHERE key=?', (encoded(value), key))

    def test_preflight_required_and_launch_path_bound_offline(self):
        self.execute()
        original = (self.output / 'audit.sqlite3').read_bytes()
        self.change_meta('cli_preflight', remove=True)
        with self.assertRaisesRegex(ValueError, 'preflight'):
            self.reconcile()
        (self.output / 'audit.sqlite3').write_bytes(original)
        path = self.output / 'receipts.jsonl'
        rows = [beam.strict_json(line) for line in path.read_bytes().splitlines()]
        for row in rows:
            if row['kind'] == 'decision' and row['status'] == 'started':
                row['launch']['argv'][0] = '/different/codex'
        saved = path.read_bytes()
        path.write_bytes(stream(rows))
        with self.assertRaisesRegex(ValueError, 'launch options'):
            self.reconcile()
        path.write_bytes(saved)
        # Replay validates recorded identity without touching the old executable.
        self.cli.unlink()
        with patch.object(codex, 'CLI_SHA256', beam.sha(b'fictional executable, never executed')), \
             patch.dict(codex.PROFILE, cli_sha256=beam.sha(b'fictional executable, never executed')):
            self.assertEqual(evidence.verify(self.output)['statuses'], {'insufficient': 4})

    def test_preflight_attempt_and_independent_receipts_must_match(self):
        self.execute()
        path = self.output / 'audit.sqlite3'
        original = path.read_bytes()
        with sqlite3.connect(path) as db:
            meta = {key: beam.strict_json(value) for key, value in
                    db.execute('SELECT key,value FROM meta')}
        mutations = []
        for index in range(5):
            forged = deepcopy(meta['cli_preflight_attempt'])
            forged['identity'][index] = float(forged['identity'][index])
            mutations.append(('cli_preflight_attempt', forged))
        for value in (False, 0.0):
            for name in ('version', 'login'):
                forged = deepcopy(meta['cli_preflight_receipts'])
                forged[name]['exit'] = value
                mutations.append(('cli_preflight_receipts', forged))
        for field, value in (('command', 'version'), ('phase', 'validated'),
                             ('path', '/forged/codex'), ('identity', [0] * 6)):
            forged = deepcopy(meta['cli_preflight_attempt'])
            forged[field] = value
            mutations.append(('cli_preflight_attempt', forged))
        warning = ('WARNING: proceeding, even though we could not create PATH aliases: '
                   'Operation not permitted (os error 1)\n').encode().hex()
        for name in ('version', 'login'):
            for field, value in (('exit', 1), ('stderr_hex', warning),
                                 ('stdout_hex', b'forged'.hex())):
                forged = deepcopy(meta['cli_preflight_receipts'])
                forged[name][field] = value
                mutations.append(('cli_preflight_receipts', forged))
        mutations.append(('cli_preflight_status', {'command': 'login', 'status': 'rejected'}))
        for key, value in mutations:
            with self.subTest(key=key, value=value):
                # Status does not exist on a successful run.
                with sqlite3.connect(path) as db:
                    db.execute('INSERT OR REPLACE INTO meta(key,value) VALUES (?,?)',
                               (key, encoded(value)))
                with self.assertRaisesRegex(ValueError, 'preflight'):
                    self.reconcile()
                path.write_bytes(original)
        for key in ('cli_preflight_attempt', 'cli_preflight_receipts'):
            with self.subTest(missing=key):
                self.change_meta(key, remove=True)
                with self.assertRaisesRegex(ValueError, 'preflight'):
                    self.reconcile()
                path.write_bytes(original)

    def test_success_cannot_be_relabelled_or_deleted(self):
        self.execute()
        original = (self.output / 'audit.sqlite3').read_bytes()
        def forge(e):
            if e['kind'] == 'model_output':
                e.pop('result')
                e.update(kind='model_failure', exception_type='ValueError')
            return e
        self.change_events(forge)
        with self.assertRaisesRegex(ValueError, 'successful receipt'):
            self.reconcile()
        (self.output / 'audit.sqlite3').write_bytes(original)
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            for episode, idx, raw in db.execute('SELECT episode,idx,raw FROM events').fetchall():
                if beam.strict_json(raw)['kind'] == 'model_output':
                    db.execute('DELETE FROM events WHERE episode=? AND idx=?', (episode, idx))
        with self.assertRaises(ValueError):
            self.reconcile()

    def test_valid_raw_action_cannot_be_classified_as_decision_error(self):
        self.execute()
        def forge(e):
            if e['kind'] == 'action':
                e.pop('action')
                e.pop('response')
                e.update(kind='failure', status='decision_error', exception_type='ValueError')
            return e
        self.change_events(forge)
        with self.assertRaisesRegex(ValueError, 'unproven decision failure'):
            self.reconcile()

    def test_supported_interruption_after_successful_receipt(self):
        original = beam.persist
        interrupted = False
        def interrupt_output(audit, event):
            nonlocal interrupted
            if event['kind'] == 'model_output' and not interrupted:
                interrupted = True
                raise KeyboardInterrupt()
            return original(audit, event)
        with patch.object(beam, 'persist', side_effect=interrupt_output):
            _, verified = self.execute()
        self.assertEqual(verified['recorded_status'], 'interrupted')
        self.assertNotIn('insufficient', verified['statuses'])
        self.assertNotIn('decision_error', verified['statuses'])

    def test_ordinary_failure_and_truncated_streams_replay_without_answers(self):
        for behavior in ('error', 'turn_failed', 'truncated'):
            with self.subTest(behavior=behavior):
                self.output = self.root / behavior
                self.behavior = behavior
                report, verified = self.execute()
                self.assertEqual(report['operational_failures'], 4)
                self.assertEqual(verified['statuses'], {'decision_error': 4})
                rows = [beam.strict_json(line) for line in
                        (self.output / 'receipts.jsonl').read_bytes().splitlines()]
                failed = [r for r in rows if r['kind'] == 'decision' and r['status'] == 'failed']
                self.assertEqual(len(failed), 4)
                for receipt in failed:
                    self.assertNotIn('usage', receipt)
                    self.assertNotIn('text', receipt)
                    self.assertNotIn('finish_reason', receipt)

    def test_failed_stream_rejects_splices_tools_and_fake_success(self):
        base = stream(events('final')[:2])
        invalid = [base + b'{"type":"error","message":oops}\n',
                   base + b'{"type":"error","message":"x"}garbage',
                   base + b'{"type":"item.completed","item":{"type":"command_execution","text":"',
                   base + b'{"type":"item.started","item":',
                   base + b'{"type":"turn.completed","usage":{},"extra":',
                   base + b'{"type":"item.completed","item":{"id":"wrong","text":"',
                   base + b'{"type":"error","message":"x",',
                   base + b'{"type":"error","message":"bad\\q',
                   base + b'{"type":"error","message":"x"}\n' + b'{"type":"turn.started",']
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                codex.parse_stream(raw, complete=False)
        self.execute()
        path = self.output / 'receipts.jsonl'
        rows = [beam.strict_json(line) for line in path.read_bytes().splitlines()]
        for row in rows:
            if row['kind'] == 'decision' and row['status'] == 'ok':
                row['status'] = 'failed'
                row['exception_type'] = 'ValueError'
        path.write_bytes(stream(rows))
        with self.assertRaisesRegex(ValueError, 'successful stream marked failed'):
            self.reconcile()

    def test_sealed_reconnect_failures_and_recovery_remain_zero_without_submission(self):
        for behavior in ('reconnect_failure', 'reconnect_recovered'):
            with self.subTest(behavior=behavior):
                self.output = self.root / behavior
                self.behavior = behavior
                report, verified = self.execute()
                self.assertEqual(report['operational_failures'], 4)
                self.assertEqual(verified['statuses'], {'decision_error': 4})
                before = {p.name: p.read_bytes() for p in self.output.iterdir()}
                with evidence.sealed_source(self.output) as source:
                    with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
                         patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())):
                        rows, _ = evidence.reconcile(source[1], source[2], source[3])
                    self.assertTrue(all(r['reply'] is None and r['assigned_score'] == 0
                                        for r in rows))
                    self.assertFalse(any(e['kind'] == 'model_output' for e in source[2]))
                self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.iterdir()})
                self.assertNotIn('fictional unsubmitted response', json.dumps(verified))

    def test_sealed_reconnect_requires_original_published_terminal_failure(self):
        for behavior in ('reconnect_failure', 'reconnect_recovered'):
            with self.subTest(behavior=behavior):
                self.output = self.root / behavior
                self.behavior = behavior
                self.execute()
                with evidence.sealed_source(self.output) as source:
                    meta, events_, receipts = source[1:4]
                failure = next(e for e in events_ if e['kind'] == 'model_failure')
                episode = failure['episode'].removeprefix('@decision:')
                terminal = next(e for e in events_ if e['episode'] == episode
                                and e['kind'] == 'failure')

                def check(changed_meta, changed_events, changed_receipts=receipts):
                    with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
                         patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())):
                        evidence.reconcile(changed_meta, changed_events, changed_receipts)

                for status in ('running', 'interrupted'):
                    changed = deepcopy(meta)
                    changed['status'] = status
                    with self.subTest(status=status), self.assertRaises(ValueError):
                        check(changed, events_)
                for target, fields in (
                        (failure, {'exception_type': 'RuntimeError'}),
                        (failure, {'result': {'text': 'fake', 'finish_reason': 'stop',
                                              'usage': USAGE}}),
                        (failure, {'text': 'fake'}),
                        (failure, {'usage': USAGE}),
                        (failure, {'raw_hex': b'fake'.hex()}),
                        (failure, {'validation': {}}),
                        (failure, {'action': {'op': 'insufficient', 'text': 'fake'}}),
                        (failure, {'kind': 'model_output', 'result': {'text': 'fake'}}),
                        (terminal, {'attempted_action': {'op': 'open', 'passage_id': 'p0',
                                                         'page': 0}}),
                        (terminal, {'status': 'interrupted', 'exception_type': 'KeyboardInterrupt'}),
                        (terminal, {'status': 'malformed_decision'}),
                        (terminal, {'exception_type': 'RuntimeError'})):
                    changed = deepcopy(events_)
                    changed[events_.index(target)].update(fields)
                    with self.subTest(fields=fields), self.assertRaises(ValueError):
                        check(meta, changed)
                for target in (failure, terminal):
                    changed = [e for e in events_ if e is not target]
                    with self.subTest(missing=target['kind']), self.assertRaises(ValueError):
                        check(meta, changed)
                changed = deepcopy(events_)
                i, j = events_.index(failure), events_.index(terminal)
                changed[i], changed[j] = changed[j], changed[i]
                with self.assertRaises(ValueError):
                    check(meta, changed)
                changed = deepcopy(events_)
                inp = next(e for e in changed if e['episode'] == failure['episode']
                           and e['kind'] == 'model_input')
                inp['messages'][1][1] += ' '
                with self.assertRaisesRegex(ValueError, 'input digest mismatch'):
                    check(meta, changed)
                changed = deepcopy(meta)
                changed['episodes'][0]['published'] = False
                with self.assertRaises(ValueError):
                    check(changed, events_)
                receipt_rows = [beam.strict_json(line) for line in receipts.splitlines()]
                for row in receipt_rows:
                    if row['kind'] == 'decision' and row['status'] == 'failed':
                        row.update(status='ok', request_status='succeeded')
                with self.assertRaises(ValueError):
                    check(meta, events_, stream(receipt_rows))

    def test_sealed_reconnect_preserves_earlier_confirmed_tool_action(self):
        for behavior in ('reconnect_failure_after_tool', 'reconnect_recovered_after_tool'):
            with self.subTest(behavior=behavior):
                self.output = self.root / behavior
                self.behavior = behavior
                report, verified = self.execute()
                self.assertEqual(report['operational_failures'], 4)
                self.assertEqual(verified['recorded_status'], 'complete_with_operational_failures')
                self.assertEqual(verified['statuses'], {'decision_error': 4})
                with evidence.sealed_source(self.output) as source:
                    meta, events_, receipts = source[1:4]
                    self.assertEqual(meta['binding']['decision_route'], codex.ROUTE)
                    with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
                         patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())):
                        rows, _ = evidence.reconcile(meta, events_, receipts)
                    for row in rows:
                        self.assertEqual(row['raw_status'], 'decision_error')
                        self.assertEqual(row['normalized_status'], 'decision_error')
                        self.assertIsNone(row['reply'])
                        self.assertEqual(row['assigned_score'], 0)
                        core = [e for e in events_ if e['episode'] == row['episode']]
                        self.assertEqual([e['kind'] for e in core], ['seed', 'action', 'failure'])
                        action = core[1]['action']
                        self.assertEqual(action['op'], 'open')
                        self.assertIsNone(core[-1].get('attempted_action'))
                        attempts = [e for e in events_
                                    if e['episode'] == '@decision:' + row['episode']]
                        self.assertEqual([e['kind'] for e in attempts],
                                         ['model_input', 'model_output',
                                          'model_input', 'model_failure'])
                        self.assertEqual(beam.strict_json(attempts[1]['result']['text']), action)
                        request = beam.strict_json(attempts[2]['messages'][1][1])
                        self.assertIn(action['passage_id'], request['opened_passages'])
                        self.assertIn(json.dumps(action, sort_keys=True)[1:-1],
                                      request['context'])
                        self.assertLess(events_.index(attempts[-1]), events_.index(core[-1]))
                    decision_receipts = [beam.strict_json(line) for line in receipts.splitlines()
                                         if beam.strict_json(line)['kind'] == 'decision']
                    self.assertTrue(all(r['route'] == codex.ROUTE for r in decision_receipts))
                    self.assertEqual([r['status'] for r in decision_receipts],
                                     ['started', 'ok'] * 4 + ['started', 'failed'] * 4)

    def test_sealed_reconnect_adversarial_envelopes(self):
        self.behavior = 'reconnect_failure'
        self.execute()
        with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
             patch.dict(codex.PROFILE, cli_sha256=beam.sha(self.cli.read_bytes())):
            pairs, _ = evidence.receipt_stream((self.output / 'receipts.jsonl').read_bytes())
        template = next(p for p in pairs if p['kind'] == 'decision')
        start = template['started_receipt']
        preflight = {'path': str(self.cli), 'attestation': start['attestation']}

        def validate(rows, exit_code=1, **fields):
            pair = deepcopy(template)
            raw = stream(rows)
            pair['receipt'].update(raw_hex=raw.hex(), raw_sha256=beam.sha(raw),
                                   client_exit=exit_code, **fields)
            evidence.validate_codex_pair(pair, start, preflight, set(), set())
            return pair

        for cause in ('failed', 'timed out'):
            validate(reconnect_events(cause=cause))
        failure = reconnect_events()
        recovered = reconnect_events(True)
        reasoning = {'type': 'item.completed',
                     'item': {'id': 'item_9', 'type': 'reasoning', 'text': 'Think'}}
        invalid = [failure[:1] + failure[2:],
                   failure[:3] + [deepcopy(reasoning)] + failure[3:]]
        # Notice grammar, numbering, order, and envelope fields are all exact.
        for message in ('Reconnecting... 1/5 (workspace routing discovery failed)',
                        'Reconnecting... 0/5 (workspace routing discovery failed)',
                        'Reconnecting... 01/5 (workspace routing discovery failed)',
                        'Reconnecting... 6/5 (workspace routing discovery failed)',
                        'Reconnecting... 1/5 (unknown diagnostic)',
                        'Reconnecting... 1/5 (workspace routing discovery failed) '):
            rows = deepcopy(failure)
            rows[3]['message'] = message
            invalid.append(rows)
        for position in (0, 1, 2, 4, len(failure)):
            rows = deepcopy(failure)
            rows.insert(position, deepcopy(failure[3]))
            invalid.append(rows)
        for position in (0, 2, 4, len(failure)):
            for event in ({'type': 'unknown'},
                          {'type': 'item.started', 'item': {'type': 'command_execution'}},
                          {'type': 'thread.started', 'thread_id': str(uuid.uuid4())}):
                rows = deepcopy(failure)
                rows.insert(position, event)
                invalid.append(rows)
        for mutate in (
                lambda r: r[3].update(extra=True),
                lambda r: r[8].update(message='Reconnecting... 2/5 '
                                    '(workspace routing discovery failed)'),
                lambda r: r[12].update(message='Reconnecting... 5/5 '
                                     '(workspace routing discovery timed out)'),
                lambda r: r[7]['item'].update(extra=True),
                lambda r: r[7]['item'].update(id='item_0'),
                lambda r: r[7]['item'].update(message='unknown fallback'),
                lambda r: r[-1]['error'].update(message='different terminal')):
            rows = deepcopy(failure)
            mutate(rows)
            invalid.append(rows)
        # Without the fallback, the original parser already accepts this failure.
        # Preserve that ordinary path, but do not grant the sealed exception.
        ordinary = failure[:7] + failure[8:]
        self.assertNotIn('sealed_reconnect', validate(ordinary))
        with self.assertRaises(ValueError):
            evidence.sealed_reconnect_stream(stream(ordinary), 1)
        invalid.extend([failure[:-1],
                        failure[:7] + failure[8:9] + failure[7:8] + failure[9:],
                        failure[:7] + failure[7:8] + failure[7:],
                        failure[:3] + failure[7:8] + failure[3:7] + failure[8:],
                        failure[:3] + events('extra')[3:4] + failure[3:],
                        recovered + events('extra')[3:4],
                        recovered[:4] + [deepcopy(recovered[4])] + recovered[4:]])
        for index, rows in enumerate(invalid):
            with self.subTest(case=index), self.assertRaises(ValueError):
                validate(rows)
        for rows, code in ((failure, 0), (recovered, 1), (failure, 2),
                           (events('ordinary completion'), 0)):
            with self.subTest(exit=code), self.assertRaises(ValueError):
                validate(rows, code)
        recovery_invalid = []
        for mutate in (
                lambda r: r[4]['item'].update(id='item_0'),
                lambda r: r[4]['item'].update(type='command_execution'),
                lambda r: r[3].update(message='Reconnecting... 2/5 '
                                     '(workspace routing discovery failed)')):
            rows = deepcopy(recovered)
            mutate(rows)
            recovery_invalid.append(rows)
        recovery_invalid.extend([
            recovered[:1] + recovered[2:],
            recovered[:3] + [deepcopy(reasoning)] + recovered[3:],
            recovered[:4] + [deepcopy(reasoning)] + recovered[4:],
            recovered[:-1], recovered + events('extra')[3:4],
            recovered[:4] + [deepcopy(recovered[4])] + recovered[4:],
            recovered[:4] + [deepcopy(failure[7])] + recovered[4:],
            recovered[:4] + [{'type': 'error', 'message':
                'Reconnecting... 2/5 (workspace routing discovery failed)'}] + recovered[4:]])
        for index, rows in enumerate(recovery_invalid):
            with self.subTest(recovery=index), self.assertRaises(ValueError):
                validate(rows, 0)
        for fields in ({'exception_type': 'RuntimeError'}, {'usage': USAGE},
                       {'text': 'fake'}, {'result': {}}, {'client_thread': str(uuid.uuid4())},
                       {'finish_reason': 'stop'}, {'request_status': 'succeeded'}):
            with self.subTest(fields=tuple(fields)), self.assertRaises(ValueError):
                validate(failure, **fields)
        pair = deepcopy(template)
        pair['receipt']['raw_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            evidence.validate_codex_pair(pair, start, preflight, set(), set())
        # Use the actual sealed thread for the cross-receipt uniqueness check.
        thread = beam.strict_json(bytes.fromhex(template['receipt']['raw_hex']).splitlines()[0])['thread_id']
        with self.assertRaisesRegex(ValueError, 'duplicate returned thread'):
            evidence.validate_codex_pair(template, start, preflight, {thread}, set())

    def test_partial_tail_must_extend_current_state_and_never_attributes_text(self):
        rows = events('final')
        for raw in (stream(rows[:2]) + b'{"type":"turn.completed","usage":',
                    stream(rows[:4]) + b'{"type":"item.completed","item":',
                    stream(rows[:3]) + b'{"type":"item.completed","item":{"id":"item_0","text":"'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                codex.parse_stream(raw, complete=False)
        failed = stream(rows[:4]) + stream([{'type': 'turn.failed', 'error': {'message': 'failed'}}])
        parsed = codex.parse_stream(failed, complete=False)
        self.assertTrue(parsed['failed'])
        self.assertIsNone(parsed['text'])
        self.assertIsNone(parsed['usage'])

    def test_partial_utf8_bytes_are_checked_in_their_grammar_position(self):
        base = stream(events('final')[:2])
        for prefix in (b'{', b'{"type":"err', b'{"typ',
                       b'{"type":"item.completed","item":{"id":"item_',
                       b'{"type":"error","message":',
                       b'{"type":"error","message":"bad\\',
                       b'{"type":"error","message":"bad\\u12'):
            for partial in (b'\xc3', b'\xe2\x82', b'\xf0\x9f\x98'):
                with self.subTest(prefix=prefix, partial=partial), self.assertRaises(ValueError):
                    codex.parse_stream(base + prefix + partial, complete=False)
        for prefix in (b'{"type":"error","message":"',
                       b'{"type":"turn.failed","error":{"message":"',
                       b'{"type":"item.completed","item":{"id":"item_2",'
                       b'"type":"agent_message","text":"'):
            for partial in (b'\xc3', b'\xe2\x82', b'\xf0\x9f\x98'):
                with self.subTest(prefix=prefix, partial=partial):
                    raw = base + prefix + partial
                    parsed = codex.parse_stream(raw, complete=False)
                    self.assertIsNone(parsed['text'])
                    self.assertIsNone(parsed['usage'])
                    with self.assertRaises((ValueError, UnicodeError)):
                        codex.parse_stream(raw + b'\n', complete=False)
        with self.assertRaises(UnicodeError):
            codex.parse_stream(base + b'{"type":"error","message":"\xc3x', complete=False)

    def test_impossible_utf8_intervals_in_open_free_text(self):
        base = stream(events('final')[:2])
        prefixes = (b'{"type":"error","message":"',
                    b'{"type":"turn.failed","error":{"message":"',
                    b'{"type":"item.completed","item":{"id":"item_2",'
                    b'"type":"agent_message","text":"')
        for prefix in prefixes:
            for second in range(0xa0, 0xc0):
                with self.subTest(prefix=prefix, second=second), self.assertRaises(ValueError):
                    codex.parse_stream(base + prefix + bytes((0xed, second)), complete=False)
            for pending in (b'\xe0\x9f', b'\xf0\x8f', b'\xf4\x90'):
                with self.subTest(pending=pending), self.assertRaises(ValueError):
                    codex.parse_stream(base + prefix + pending, complete=False)
            for pending in (b'\xed', b'\xed\x9f', b'\xe0', b'\xe0\xa0',
                            b'\xf0\x90', b'\xf4\x8f\xbf'):
                with self.subTest(prefix=prefix, pending=pending):
                    parsed = codex.parse_stream(base + prefix + pending, complete=False)
                    self.assertIsNone(parsed['text'])
                    self.assertIsNone(parsed['usage'])

    def test_hosted_limit_is_null_and_legacy_limit_not_claimed(self):
        self.execute()
        with sqlite3.connect(self.output / 'audit.sqlite3') as db:
            binding = beam.strict_json(db.execute("SELECT value FROM meta WHERE key='binding'").fetchone()[0])
        self.assertIsNone(binding['output_tokens'])
        binding['output_tokens'] = beam.OUTPUT_TOKENS
        self.change_meta('binding', binding)
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            self.reconcile()

    def test_preflight_diagnostics_rejected_before_persistence(self):
        process = self.process
        for command in ('--version', 'login'):
            output = self.root / ('rejected-' + command)
            audit = beam.Audit(output, {})
            def unexpected(argv, **kwargs):
                if argv[1] == command:
                    result = process(argv, **kwargs)
                    result.stderr += b'sk-private-auth-diagnostic'
                    return result
                return process(argv, **kwargs)
            try:
                with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
                     patch.object(codex.subprocess, 'run', side_effect=unexpected):
                    with self.assertRaisesRegex(ValueError, 'preflight rejected'):
                        codex.Client(self.cli, audit)
            finally:
                audit.close()
            for saved in output.iterdir():
                self.assertNotIn(b'sk-private-auth-diagnostic', saved.read_bytes())
                self.assertNotIn(b'sk-private-auth-diagnostic'.hex().encode(), saved.read_bytes())

    def test_invalid_envelopes_and_boolean_fields(self):
        text = '{"history":"h","op":"insufficient","text":"x"}'
        base = events(text)
        bad = [base[:-1], base + [base[-1]], base[1:], base + [base[3]],
               [base[0], base[1], {'type': 'error', 'message': 'failed'}]]
        for item_type in ('command_execution', 'mcp_tool_call', 'web_search', 'user_message', 'unknown'):
            rows = deepcopy(base)
            rows[2]['item']['type'] = item_type
            bad.append(rows)
        for rows in bad:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                codex.parse_stream(stream(rows))
        rows = deepcopy(base)
        rows[-1]['usage']['input_tokens'] = True
        with self.assertRaises(ValueError):
            codex.parse_stream(stream(rows))
        with self.assertRaises(ValueError):
            beam.parse_action('{"history":"h","op":"open","passage_id":"p","page":true}',
                              {'history': 'h', 'actions': {'open': ['history', 'op', 'passage_id', 'page']}})

    def test_identity_change_prevents_data_launch(self):
        with patch.object(codex, 'CLI_SHA256', beam.sha(self.cli.read_bytes())), \
             patch.object(codex.subprocess, 'run', side_effect=self.process):
            audit = beam.Audit(self.output, {})
            self.addCleanup(audit.close)
            client = codex.Client(self.cli, audit)
            self.cli.write_bytes(b'replaced')
            with self.assertRaises(ValueError):
                client([('system', beam.PROMPT), ('human', '{}')])
        self.assertEqual(len(self.calls), 2)

    def test_preflight_invalid_version_login_and_hash(self):
        identity = [0, 0, 0, 0, 0, codex.CLI_SHA256]
        valid = {'identity': identity,
                 'version': {'exit': 0, 'stdout_hex': ('codex-cli ' + codex.VERSION).encode().hex(), 'stderr_hex': ''},
                 'login': {'exit': 0, 'stdout_hex': b'Logged in using ChatGPT'.hex(), 'stderr_hex': ''}}
        codex.verify_attestation(valid)
        for name, text in [('version', 'codex-cli wrong'), ('login', 'Logged in using API key')]:
            bad = deepcopy(valid)
            bad[name]['stdout_hex'] = text.encode().hex()
            with self.assertRaises(ValueError):
                codex.verify_attestation(bad)
        with self.assertRaises(ValueError):
            codex.fingerprint(self.cli)


if __name__ == '__main__':
    unittest.main()
