"""Offline stage contracts; no PostgreSQL, Ollama, app-server or paid APIs."""
from contextlib import contextmanager
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from aobench import local_pilot as pilot
from aobench.artifacts import digest, encoded, read_json, write_new
from aobench.memory_data import REVISIONS


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.output = self.root / 'run'
        self.plan_path = self.root / 'plan.json'
        self.profile = {'model': 'local-test:pilot', 'digest': 'sha256:' + 'a' * 64,
                        'endpoint': pilot.ENDPOINT}
        self.plan = {
            'version': 1, 'upstream_revision': pilot.UPSTREAM_REV,
            'upstream_checkout': str(self.root), 'upstream_python': sys.executable,
            'postgres': {'host': '127.0.0.1', 'port': 55432, 'user': 'postgres',
                         'registry_db': 'postgres', 'prefix': 'aobench_test_',
                         'credential_file': str(self.root / 'pg.env'),
                         'image': 'pgvector/pgvector@sha256:' + 'b' * 64},
            'embedding': {'model': pilot.EMBED_MODEL, 'digest': 'sha256:' + pilot.EMBED_DIGEST},
            'generation': {k: self.profile[k] for k in ('model', 'digest')},
            'judge': {**{k: self.profile[k] for k in ('model', 'digest')},
                      'reference_root': str(self.root), 'reference_revision': pilot.AMA_REV},
            'limits': {'native_workers': 1, 'sql_timeout_seconds': 30, 'max_rows': 100000,
                       'require_receipts_match': True, 'incremental_metered_model_api_budget_usd': 0},
            'cohorts': {}}
        credentials = self.root / 'pg.env'
        credentials.write_text('OTHER=must-not-be-used\nPOSTGRES_PASSWORD=literal$(never-execute)\n')
        credentials.chmod(0o600)
        for key, count in (('es', 3), ('tr', 2)):
            src = self.root / key
            src.mkdir()
            db = src / 'source.sqlite'
            sqlite3.connect(db).close()
            ids = [key + str(n) for n in range(count + 1)]
            rows = [{'id': i, 'db_id': 'singer', 'question': 'Count rows.', 'evidence': ''} for i in ids]
            gold = [{'id': i, 'db_id': 'singer', 'sql': 'SELECT 1'} for i in ids]
            self.lines(src / 'inputs.jsonl', rows)
            self.lines(src / 'gold.jsonl', gold)
            write_new(src / 'cohort.json', {
                'version': 1, 'dataset': 'multispider' if key == 'es' else 'turspider',
                'ids': ids, 'inputs_sha256': digest(src / 'inputs.jsonl'),
                'gold_sha256': digest(src / 'gold.jsonl'),
                'databases': {'singer': {'path': str(db), 'sha256': digest(db), 'stem': 'singer'}}})
            self.plan['cohorts'][key] = {'root': str(src), 'sha256': digest(src / 'cohort.json'),
                                           'ids': ids[:count], 'database': 'singer'}
        src = self.root / 'ama'
        src.mkdir()
        ids = ['ama-0161:q%02d' % n for n in range(12)]
        transcript = {'id': 'ama-0161', 'turns': [
            {'source_turn': 0, 'source_message': 0, 'session': 0, 'role': 'user',
             'time_anchor': None, 'content': 'An inert recorded conversation.'}]}
        queries = [{'id': i, 'scope': 'ama-0161', 'question': 'What was recorded?'} for i in ids]
        gold = [{'id': i, 'scope': 'ama-0161', 'reference': 'A conversation.',
                 'category': 'information_extraction', 'rubric': []} for i in ids]
        for kind, rows in (('transcripts', [transcript]), ('queries', queries), ('gold', gold)):
            self.lines(src / (kind + '.jsonl'), rows)
        write_new(src / 'cohort.json', {'version': 1, 'dataset': 'ama', 'revision': REVISIONS['ama'],
            'ids': ids, 'scopes': ['ama-0161'],
            'hashes': {k: digest(src / (k + '.jsonl')) for k in ('transcripts', 'queries', 'gold')}})
        self.plan['cohorts']['ama'] = {'root': str(src), 'sha256': digest(src / 'cohort.json'),
                                      'ids': ids, 'scope': 'ama-0161'}
        write_new(self.plan_path, self.plan)

    @staticmethod
    def lines(path, rows):
        path.write_bytes(b''.join(encoded(row) for row in rows))

    def prepare(self):
        with (patch.object(pilot, 'git_source'), patch.object(pilot, 'connect') as db,
              patch('aobench.local_inference.verify_profile') as model):
            result = pilot.prepare(self.plan_path, self.output)
            db.assert_not_called()
            model.assert_not_called()
        return result

    def test_explicit_none_prepare_and_provenance(self):
        self.plan['generation']['reasoning_effort'] = 'none'
        self.plan_path.write_bytes(encoded(self.plan))
        self.prepare()
        self.assertEqual(read_json(self.output / 'profiles/generation.json'), self.plan['generation'])
        pilot.prepared_profiles(self.plan, self.output)
        expected = {**self.profile, 'family': 'qwen35', 'reasoning_effort': 'none', 'ollama_think': False}
        pilot.match_profile(expected, expected)
        with self.assertRaises(ValueError):
            pilot.match_profile({**expected, 'ollama_think': 0}, expected)
        for key in ('family', 'reasoning_effort', 'ollama_think'):
            bad = {k: v for k, v in expected.items() if k != key}
            with self.subTest(key=key), self.assertRaises(ValueError):
                pilot.match_profile(bad, expected)
        start = {'call_id': 'one', 'kind': 'model', 'status': 'started', **expected}
        ok = {**start, 'status': 'ok', 'inventory_verified_at': 'offline',
              'request_status': 'succeeded', 'request_reasoning_effort': 'none'}
        path = self.root / 'receipts.jsonl'
        for kind in ('model', 'judge'):
            start['kind'] = ok['kind'] = kind
            self.lines(path, [start, ok])
            self.assertEqual(pilot.receipts(path, expected, self.profile, minimum_model=1,
                                           judge=kind == 'judge'), 1)
            for key in ('request_reasoning_effort', 'reasoning_effort', 'family', 'ollama_think'):
                self.lines(path, [start, {k: v for k, v in ok.items() if k != key}])
                with self.subTest(kind=kind, key=key), self.assertRaises(ValueError):
                    pilot.receipts(path, expected, self.profile, minimum_model=1, judge=kind == 'judge')
        (self.output / 'profiles/generation.json').write_bytes(encoded(
            {k: v for k, v in self.plan['generation'].items() if k != 'reasoning_effort'}))
        with self.assertRaises(ValueError):
            pilot.prepared_profiles(self.plan, self.output)

    def test_prepare_private_slices_and_does_not_call_models_or_database(self):
        before = {str(p): digest(p) for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(self.prepare()['status'], 'PREPARED')
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        for key, spec in self.plan['cohorts'].items():
            cohort = read_json(self.output / 'cohorts' / key / 'cohort.json')
            self.assertEqual(cohort['ids'], spec['ids'])
            self.assertEqual(cohort['pilot_source_cohort_sha256'], spec['sha256'])
            if key != 'ama':
                self.assertEqual(list(cohort['databases']), ['singer'])
        self.assertTrue(all(digest(p) == h for p, h in before.items()))
        with self.assertRaises(FileExistsError), patch.object(pilot, 'git_source'):
            pilot.prepare(self.plan_path, self.output)
        plan, registration = pilot.registered(self.plan_path, self.output)
        self.assertEqual(plan, self.plan)
        self.assertEqual(len(set(registration['databases'].values())), 5)

    def test_default_profiles_reject_explicit_only_fields_and_family_effort_spoofing(self):
        path = self.root / 'receipts.jsonl'
        variants = ({'request_reasoning_effort': 'none'}, {'ollama_think': False},
                    {'request_reasoning_effort': 'none', 'ollama_think': False},
                    {'reasoning_effort': 'none'}, {'family': 'qwen35', 'reasoning_effort': 'low'},
                    {'family': 'gpt-oss', 'reasoning_effort': None})
        for kind in ('model', 'judge', 'embedding'):
            start = {'kind': kind, 'call_id': 'offline', 'status': 'started', **self.profile}
            ok = {**start, 'status': 'ok', 'inventory_verified_at': 'now', 'request_status': 'succeeded'}
            for extra in variants:
                for index in (0, 1):
                    rows = [start.copy(), ok.copy()]
                    rows[index].update(extra)
                    self.lines(path, rows)
                    with self.subTest(kind=kind, extra=extra, index=index), self.assertRaises(ValueError):
                        pilot.receipts(path, self.profile, self.profile, judge=kind == 'judge')
        for extra in ({}, {'reasoning_effort': None}, {'reasoning_effort': 'low'},
                      {'family': 'gpt-oss', 'reasoning_effort': 'low'},
                      {'family': 'gemma4_unified', 'reasoning_effort': None}):
            pilot.match_profile({**self.profile, **extra}, self.profile)

    def test_receipt_pairs_bind_resolved_family_and_effort(self):
        path = self.root / 'receipts.jsonl'
        for kind in ('model', 'judge', 'embedding'):
            start = {'kind': kind, 'call_id': 'same-pins', 'status': 'started', **self.profile}
            ok = {**start, 'status': 'ok', 'request_status': 'succeeded', 'inventory_verified_at': 'offline'}
            resolved = {'family': 'gpt-oss', 'reasoning_effort': 'low'}
            gemma = {'family': 'gemma4_unified', 'reasoning_effort': None}
            for metadata in ({}, resolved, gemma):
                self.lines(path, [{**start, **metadata}, {**ok, **metadata}])
                self.assertEqual(pilot.receipts(path, self.profile, self.profile, judge=kind == 'judge'),
                                 int(kind != 'embedding'))
            variants = [(resolved, gemma), (gemma, resolved), (resolved, {}), ({}, resolved)]
            for key in resolved:
                dropped = {k: v for k, v in resolved.items() if k != key}
                variants.extend(((resolved, dropped), (dropped, resolved)))
            for before, after in variants:
                self.lines(path, [{**start, **before}, {**ok, **after}])
                with self.subTest(kind=kind, before=before, after=after), self.assertRaises(ValueError):
                    pilot.receipts(path, self.profile, self.profile, judge=kind == 'judge')

    def test_verify_mixed_profiles_and_memory_command_binding(self):
        self.plan['generation']['reasoning_effort'] = 'none'
        self.profile.update(family='qwen35', reasoning_effort='none', ollama_think=False)
        self.memory_profile = {'model': 'aobench-gpt-oss:local-pilot', 'digest': 'sha256:' + 'd' * 64,
                               'endpoint': pilot.ENDPOINT, 'family': 'gpt-oss', 'reasoning_effort': 'low'}
        self.judge_profile = {'model': 'gemma:local-pilot', 'digest': 'sha256:' + 'e' * 64,
                              'endpoint': pilot.ENDPOINT, 'family': 'gemma4_unified', 'reasoning_effort': None}
        self.plan['memory_generation'] = {k: self.memory_profile[k] for k in ('model', 'digest')}
        self.plan['judge'].update({k: self.judge_profile[k] for k in ('model', 'digest')})
        self.plan_path.write_bytes(encoded(self.plan))
        manifest, physical = self.verification_fixture()
        self.assertIn('profiles/memory_generation.json', manifest['prepared'])
        with (patch.object(pilot, 'connect'), patch.object(pilot, 'identity',
              side_effect=lambda pg, plan, name: physical[name])):
            self.assertEqual(pilot.verify(self.plan, manifest, self.output)['status'], 'PASS')
            path = self.output / 'ama-build/manifest.json'
            original = path.read_bytes()
            for key in ('family', 'reasoning_effort'):
                record = json.loads(original)
                del record['local_profile'][key]
                path.write_bytes(encoded(record))
                with self.subTest(key=key), self.assertRaises(ValueError):
                    pilot.verify(self.plan, manifest, self.output)
            path.write_bytes(original)
            # Identical pins, but a different valid resolved family/effort must
            # fail even when both transport rows agree with one another.
            for name in ('ama-build', 'ama-raw-answer', 'ama-ontology-answer'):
                path = self.output / name / 'receipts.jsonl'
                original = path.read_bytes()
                for statuses in (('ok',), ('started', 'ok')):
                    rows = [json.loads(line) for line in original.splitlines()]
                    for row in rows:
                        if row['kind'] == 'model' and row['status'] in statuses:
                            row.update(family='gemma4_unified', reasoning_effort=None)
                    self.lines(path, rows)
                    with self.subTest(name=name, statuses=statuses), self.assertRaises(ValueError):
                        pilot.verify(self.plan, manifest, self.output)
                path.write_bytes(original)
            for relative in ('ama-build/accepted.json', 'ama-raw-answer/accepted.json',
                             'ama-ontology-answer/accepted.json'):
                path = self.output / relative
                original = path.read_bytes()
                for runtime in (False, True):
                    record = read_json(path)
                    target = record['runtime'] if runtime else record
                    target['local_profile'] = {**self.memory_profile, 'family': 'gemma4_unified',
                                               'reasoning_effort': None}
                    path.write_bytes(encoded(record))
                    with self.subTest(relative=relative, runtime=runtime), self.assertRaises(ValueError):
                        pilot.verify(self.plan, manifest, self.output)
                    path.write_bytes(original)
            for relative in ('ama-ontology-answer/manifest.json', 'ama-ontology-answer/accepted.json',
                             'ama-build/accepted.json'):
                path = self.output / relative
                original = path.read_bytes()
                record = read_json(path)
                record['local_profile'] = self.profile
                path.write_bytes(encoded(record))
                with self.subTest(relative=relative), self.assertRaises(ValueError):
                    pilot.verify(self.plan, manifest, self.output)
                path.write_bytes(original)
            path = self.output / 'ama-raw-answer/receipts.jsonl'
            original = path.read_bytes()
            rows = [json.loads(line) for line in original.splitlines()]
            for row in rows:
                if row['kind'] == 'model':
                    row.update(self.profile)
                    if row['status'] == 'ok':
                        row['request_reasoning_effort'] = 'none'
            self.lines(path, rows)
            with self.assertRaises(ValueError):
                pilot.verify(self.plan, manifest, self.output)
            path.write_bytes(original)
        specs = pilot.command_specs(self.plan, manifest, self.output)
        with (patch.object(pilot, 'database'), patch.object(pilot, 'controls'),
              patch.object(pilot, 'execute') as execute):
            pilot.memory(self.plan, manifest, self.output)
        for call in execute.call_args_list:
            name, argv = call.args[2:4]
            self.assertEqual(argv, specs[name]['argv'])
            if '--local-profile' in argv:
                role = 'judge' if name.endswith('-judge') else 'memory_generation'
                self.assertEqual(argv[argv.index('--local-profile') + 1],
                                 str(self.output / 'profiles' / (role + '.json')))
        for name, spec in specs.items():
            if name.startswith(('es-', 'tr-')) and '--local-profile' in spec['argv']:
                self.assertEqual(spec['argv'][spec['argv'].index('--local-profile') + 1],
                                 str(self.output / 'profiles/generation.json'))
        path = self.output / 'profiles/memory_generation.json'
        path.write_bytes(encoded(self.plan['generation']))
        with self.assertRaises(ValueError):
            pilot.registered(self.plan_path, self.output)

    def test_source_gold_scope_and_order_rejected(self):
        spec = copy.deepcopy(self.plan['cohorts']['es'])
        for change in ({'sha256': '0' * 64}, {'ids': list(reversed(spec['ids']))}, {'database': 'other'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                pilot.source_slice({**spec, **change}, 'es')
        (Path(spec['root']) / 'gold.jsonl').write_text('{}\n')
        with self.assertRaises(ValueError):
            pilot.source_slice(spec, 'es')
        self.assertFalse(self.output.exists())

    def test_registration_binds_profiles_plan_and_code(self):
        self.prepare()
        profile = self.output / 'profiles/generation.json'
        profile.write_text('{}')
        with self.assertRaises(ValueError):
            pilot.registered(self.plan_path, self.output)
        profile.write_bytes(encoded(self.plan['generation']))
        with patch.object(pilot, 'instrument_hash', return_value='changed'), self.assertRaises(ValueError):
            pilot.registered(self.plan_path, self.output)
        self.plan_path.write_text('{}')
        with self.assertRaises(ValueError):
            pilot.registered(self.plan_path, self.output)

    def test_loopback_and_limits_required_and_venv_symlink_allowed(self):
        for change in ({'host': 'remote.example'}, {'prefix': 'production_'}, {'port': 0}):
            plan = copy.deepcopy(self.plan)
            plan['postgres'].update(change)
            with self.assertRaises(ValueError):
                pilot.validate_plan(plan)
        interpreter = self.root / 'python'
        interpreter.symlink_to(sys.executable)
        self.plan['upstream_python'] = str(interpreter)
        pilot.validate_plan(self.plan)
        self.plan['limits']['incremental_metered_model_api_budget_usd'] = 1
        with self.assertRaises(ValueError):
            pilot.validate_plan(self.plan)

    def test_password_literal_only_and_private(self):
        self.assertEqual(pilot.password(self.plan), 'literal$(never-execute)')
        path = Path(self.plan['postgres']['credential_file'])
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            pilot.password(self.plan)
        path.chmod(0o600)
        path.write_text('POSTGRES_PASSWORD=a\nPOSTGRES_PASSWORD=b\n')
        with self.assertRaises(ValueError):
            pilot.password(self.plan)

    def terminal_fixture(self, rows):
        root = self.root / 'native'
        root.mkdir()
        write_new(root / 'manifest.json', {'operation': 'answer', 'arm': 'raw', 'ids': ['one'],
            'cohort_sha256': 'frozen', 'instrument_sha256': pilot.instrument_hash(),
            'local_profile': self.profile})
        self.lines(root / 'events.jsonl', rows)
        return root

    def test_terminal_ledger_and_frozen_bytes_read_only(self):
        root = self.terminal_fixture([{'id': 'one', 'status': 'started'},
                                      {'id': 'one', 'status': 'ok', 'sql': 'SELECT 1'}])
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
        _, rows, freeze = pilot.snapshot(root, ['one'], 'answer', 'frozen', self.profile, arm='raw')
        self.assertEqual(rows['one']['status'], 'ok')
        self.assertEqual(freeze['predictions_sha256'], digest(root / 'events.jsonl'))
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()})
        bad = ([{'id': 'one', 'status': 'started'}],
               [{'id': 'one', 'status': 'ok'}],
               [{'id': 'unknown', 'status': 'started'}],
               [{'id': 'one', 'status': 'started'}, {'id': 'one', 'status': 'transport_error'}],
               [{'id': 'one', 'status': 'started'}, {'id': 'one', 'status': 'ok'},
                {'id': 'one', 'status': 'started', 'explicit_retry': True}])
        for events in bad:
            self.lines(root / 'events.jsonl', events)
            with self.subTest(events=events), self.assertRaises(ValueError):
                pilot.snapshot(root, ['one'], 'answer', 'frozen', self.profile, arm='raw')

    def test_receipts_require_pairs_pinning_and_inventory(self):
        path = self.root / 'receipts.jsonl'
        start = {'call_id': 'one', 'kind': 'judge', 'status': 'started', **self.profile}
        end = {**start, 'status': 'ok', 'request_status': 'succeeded', 'inventory_verified_at': 'now'}
        self.lines(path, [start, end])
        self.assertEqual(pilot.receipts(path, self.profile, self.profile, minimum_model=1, judge=True), 1)
        for rows in ([start], [end], [start, {**end, 'status': 'failed'}],
                     [start, {**end, 'digest': 'sha256:' + 'b' * 64}],
                     [start, {**end, 'inventory_verified_at': None}], [start, end, end]):
            self.lines(path, rows)
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                pilot.receipts(path, self.profile, self.profile, minimum_model=1, judge=True)

    def test_controls_balanced_blind_and_reject_contradictions(self):
        cases = pilot.control_cases()
        self.assertEqual(cases, pilot.control_cases())
        self.assertEqual(sum(c[3] == 1 for c in cases), 6)
        self.assertEqual(sum(c[4] for c in cases), 3)
        self.assertTrue(all(set(c[0]) == {'question'} and set(c[1]) == {'reference'} for c in cases))
        result = {'strict_binary_parser': True, 'total': 12, 'positive': 6, 'negative': 6,
                  'seed': 20261128, 'positive_correct': 6, 'negative_correct': 5,
                  'contradictions_rejected': 3}
        pilot.validate_controls(result)
        for changes in ({'positive_correct': 5}, {'contradictions_rejected': 2},
                        {'strict_binary_parser': False}, {'negative_correct': 4}):
            with self.assertRaises(ValueError):
                pilot.validate_controls({**result, **changes})

    def test_fixed_sql_stage_argv_and_distinct_clone(self):
        self.prepare()
        manifest = read_json(self.output / 'pilot.json')
        with patch.object(pilot, 'database') as database, patch.object(pilot, 'execute') as execute:
            pilot.language(self.plan, manifest, self.output, 'es')
        self.assertEqual(database.call_count, 2)
        self.assertEqual(database.call_args.kwargs['template'], manifest['databases']['es_raw'])
        calls = execute.call_args_list
        self.assertEqual(len(calls), 7)
        argv = [c.args[3] for c in calls]
        self.assertEqual(argv[0], [self.plan['upstream_python'], '-B', '-m', 'alembic', 'upgrade', 'head'])
        self.assertTrue(all('--local-profile' in a for a in (argv[1], argv[2], argv[3], argv[5])))
        self.assertIn('--raw-run', argv[2])
        self.assertEqual([a[a.index('--arm') + 1] for a in argv if '--arm' in a], ['raw', 'ontology'])
        self.assertNotEqual(calls[3].args[4], calls[5].args[4])

    def test_command_failure_propagates_without_streams_or_retry(self):
        self.prepare()
        child = Mock()
        child.__enter__ = Mock(return_value=child)
        child.__exit__ = Mock(return_value=False)
        child.wait.return_value = 2
        with patch.object(pilot.subprocess, 'Popen', return_value=child) as popen:
            with self.assertRaises(ValueError):
                pilot.execute(self.plan, self.output, 'failing', ['python', '-m', 'aobench'], 'aobench_test')
            self.assertEqual(popen.call_args.kwargs['stdout'], pilot.subprocess.DEVNULL)
            self.assertTrue(popen.call_args.kwargs['start_new_session'])
            with self.assertRaises(ValueError):
                pilot.execute(self.plan, self.output, 'failing', ['python', '-m', 'aobench'], 'aobench_test')
            self.assertEqual(popen.call_count, 1)
        record = read_json(self.output / 'commands/failing/exit.json')
        self.assertEqual(record['exit_code'], 2)
        self.assertNotIn('literal', (self.output / 'commands/failing/command.json').read_text())

    def test_missing_evidence_never_passes_and_verify_never_spawns(self):
        self.prepare()
        manifest = read_json(self.output / 'pilot.json')
        before = {str(p): p.read_bytes() for p in self.output.rglob('*') if p.is_file()}
        with patch.object(pilot.subprocess, 'Popen') as popen, self.assertRaises(FileNotFoundError):
            pilot.verify(self.plan, manifest, self.output)
        popen.assert_not_called()
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.output.rglob('*') if p.is_file()})

    def test_hook_marker_ignores_stdin_and_creates_receipt_once(self):
        script = pilot.REPO / 'plugins/autoontology-replication/hooks/marker.py'
        spec = importlib.util.spec_from_file_location('pilot_hook', script)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        directory = self.root / 'private'
        directory.mkdir(mode=0o700)
        receipt = directory / 'hook.json'
        env = {'AOBENCH_PILOT_HOOK_RECEIPT': str(receipt), 'AOBENCH_PILOT_TURN_ID': 'turn-123'}
        with patch.dict(os.environ, env, clear=True), patch('sys.stdin') as stdin, patch('sys.stdout', new_callable=io.StringIO) as out:
            self.assertEqual(hook.main(), 0)
            stdin.read.assert_not_called()
            marker = json.loads(json.loads(out.getvalue())['systemMessage'])
            self.assertEqual(marker, read_json(receipt))
            self.assertEqual(marker['coordinator_turn_id'], 'turn-123')
            self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
            with self.assertRaises(FileExistsError):
                hook.main()
        with patch.dict(os.environ, {}, clear=True), patch('sys.stdout', new_callable=io.StringIO) as out:
            self.assertEqual(hook.main(), 0)
            self.assertEqual(json.loads(json.loads(out.getvalue())['systemMessage'])['status'], 'READY')

    def verification_fixture(self):
        """Minimal native-format stand-ins for two wrong but evaluable arms."""
        self.prepare()
        out = self.output
        manifest = read_json(out / 'pilot.json')
        gen = self.profile
        memory_gen = getattr(self, 'memory_profile', gen)
        judge = getattr(self, 'judge_profile', gen)
        embed = {'model': pilot.EMBED_MODEL, 'digest': 'sha256:' + pilot.EMBED_DIGEST,
                 'endpoint': pilot.ENDPOINT}
        physical = {name: {'database': name, 'oid': i, 'server_address': '127.0.0.1',
                           'server_port': self.plan['postgres']['port']}
                    for i, name in enumerate(manifest['databases'].values(), 1)}
        for key, name in manifest['databases'].items():
            template = manifest['databases'][key.replace('_ontology', '_raw')] if key.endswith('_ontology') else None
            write_new(out / 'databases' / (key + '.json'), {
                'registration': {'name': name, 'template': template, 'pilot_sha256': digest(out / 'pilot.json')},
                'physical_catalog': physical[name]})

        def calls(root, model_count, kind='model', embedding=False, profile=None):
            profile = profile if profile is not None else gen
            rows = []
            for n in range(model_count + int(embedding)):
                k = 'embedding' if n == model_count else kind
                start = {'call_id': root.name + ':' + str(n), 'kind': k, 'status': 'started',
                         **(embed if k == 'embedding' else profile)}
                rows += [start, {**start, 'status': 'ok', 'inventory_verified_at': 'now',
                                 'request_status': 'succeeded',
                                 **({'request_reasoning_effort': 'none'} if k != 'embedding'
                                    and profile.get('reasoning_effort') == 'none' else {})}]
            self.lines(root / 'receipts.jsonl', rows)

        def journal(name, ids, operation, dataset, db=None, arm=None, **fields):
            profile = judge if operation == 'judge' else memory_gen if dataset == 'ama' else gen
            root = out / name
            root.mkdir()
            meta = {'ids': ids, 'operation': operation, 'arm': arm,
                    'cohort_sha256': digest(out / 'cohorts' / dataset / 'cohort.json'),
                    'instrument_sha256': pilot.instrument_hash(), 'local_profile': profile,
                    'workers': 1, 'sql_timeout': 30, 'max_rows': 100000,
                    'embedding_digest_attested': pilot.EMBED_DIGEST,
                    'database_image_attested': self.plan['postgres']['image'], **fields}
            if dataset == 'ama' and operation != 'judge':
                from aobench.memory_native import scope_name
                meta['scope_names'] = {'ama-0161': scope_name(meta['cohort_sha256'], 'ama-0161')}
            if db:
                meta['catalog'] = {'host': 'loopback', 'port': self.plan['postgres']['port'],
                                   'database': manifest['databases'][db]}
            write_new(root / 'manifest.json', meta)
            events = []
            for i in ids:
                events += [{'id': i, 'status': 'started'},
                           {'id': i, 'status': 'ok', 'sql': 'SELECT 2', 'answer': 'A wrong answer.', 'grade': 0.0}]
            if dataset == 'ama':
                for event in events:
                    if event['status'] != 'ok':
                        continue
                    if operation == 'build':
                        event.update(coverage={'physical_turns': 1, 'nodes': 1, 'edges': 0,
                            'embeddings': {'conversation': 1, 'conversation_semantic': 1, '1hop_pathes': 0},
                            'sha256': 'c' * 64}, mapping=[{'index': 0, 'source_turn': 0,
                            'part': 0, 'role': 'user', 'session': 0}])
                    if operation == 'answer':
                        event['retrieval'] = {'context_chars': 10, 'budget_chars': 16000,
                            'original_turns': 1, 'graph_only_hits': 0, 'graph_selected': 0,
                            'raw_vector_hits': 1, 'graph_hits': 0, 'vector_fallback': True,
                            'selected_packets': [0]}
            self.lines(root / 'events.jsonl', events)
            calls(root, len(ids), 'judge' if operation == 'judge' else 'model',
                  embedding=operation != 'judge', profile=profile)
            return root, meta, {'run_manifest_sha256': digest(root / 'manifest.json'),
                                'predictions_sha256': digest(root / 'events.jsonl'),
                                'predictions_bytes': (root / 'events.jsonl').stat().st_size}

        def command(name, db, artifact=None):
            root = out / 'commands' / name
            root.mkdir()
            spec = pilot.command_specs(self.plan, manifest, out)[name]
            self.assertEqual(spec['db'], manifest['databases'][db])
            write_new(root / 'command.json', pilot.command_registration(out, spec))
            write_new(root / 'attempt-0.json', {'started_unix': manifest['started_unix'], 'resume': False})
            write_new(root / 'exit.json', {'exit_code': 0, 'seconds': 1.0, 'attempt': 0,
                'completed_unix': manifest['started_unix'] + 1,

                **({'artifact_sha256': digest(artifact)} if artifact else {})})

        from aobench.cli import raw_acceptance
        for key in ('es', 'tr'):
            roots = {}
            for arm, operation in (('raw', 'ingest'), ('ontology', 'compile')):
                root, meta, _ = journal(key + '-' + operation, ['singer'], operation, key,
                    key + '_' + arm, **({'build_manifest_sha256': digest(roots['raw'] / 'manifest.json')}
                                       if arm == 'ontology' else {}))
                roots[arm] = root
                write_new(root / 'catalog.json', {'sha256': 'e' * 64})
                coverage = {**{k: [] for k in ('missing_tables', 'missing_columns', 'missing_pk_columns',
                                               'missing_fk_columns', 'missing_fk_pairs')},
                            'semantic_tables': int(arm == 'ontology'),
                            'vectors': {'semantic_layer': int(arm == 'ontology')}}
                write_new(root / 'coverage.json', {'singer': coverage})
                if arm == 'raw':
                    write_new(root / 'raw.accepted.json', raw_acceptance(root, meta,
                        physical[manifest['databases'][key + '_raw']]))
                else:
                    raw = roots['raw']
                    write_new(root / 'clone.accepted.json', {
                        'version': 2, 'validated': True, 'local_profile': gen,
                        'raw_manifest_sha256': digest(raw / 'manifest.json'),
                        'raw_snapshot_sha256': digest(raw / 'catalog.json'), 'raw_catalog_sha256': 'e' * 64,
                        'raw_coverage_sha256': digest(raw / 'coverage.json'), 'target_catalog': meta['catalog'],
                        'physical_catalog': physical[manifest['databases'][key + '_ontology']],
                        'raw_acceptance_sha256': digest(raw / 'raw.accepted.json'),
                        'target_manifest_sha256': digest(root / 'manifest.json')})
                command(key + '-' + operation, key + '_' + arm)
            command('migrate-' + key + '_raw', key + '_raw')
            ids = self.plan['cohorts'][key]['ids']
            for arm in ('raw', 'ontology'):
                _, meta, freeze = journal(f'{key}-{arm}-answer', ids, 'answer', key,
                    key + '_' + arm, arm, build_manifest_sha256=digest(roots[arm] / 'manifest.json'))
                path = out / f'{key}-{arm}-score.json'
                write_new(path, {'summary': {'status': 'COMPLETE', 'ids': ids, 'arm': arm,
                    'cohort_sha256': meta['cohort_sha256'], 'valid_gold': len(ids), 'evaluator_invalid': 0,
                    'generated': len(ids), 'query_deadline_seconds': 30, 'row_bound': 100000, **freeze},
                    'items': [{'id': i, 'db_id': 'singer', 'arm': arm, 'correct': False,
                               'status': 'result_mismatch'} for i in ids]})
                command(f'{key}-{arm}-answer', key + '_' + arm)
                command(f'{key}-{arm}-score', key + '_' + arm, path)
        runtime = {'local_profile': memory_gen, 'local_embedding_profile': embed}
        build, bm, build_freeze = journal('ama-build', ['ama-0161'], 'build', 'ama', 'ama',
                                          embedding_digest=pilot.EMBED_DIGEST)
        write_new(build / 'accepted.json', {'manifest_sha256': digest(build / 'manifest.json'),
            'physical_catalog': physical[manifest['databases']['ama']], 'local_profile': memory_gen, 'runtime': runtime})
        command('ama-build', 'ama')
        command('migrate-ama', 'ama')
        ref = self.root / 'utils'
        ref.mkdir()
        (ref / 'evaluation_metrics.py').write_text('# unit test reference stand-in')
        ids = self.plan['cohorts']['ama']['ids']
        for arm in ('raw', 'ontology'):
            root, am, freeze = journal(f'ama-{arm}-answer', ids, 'answer', 'ama', 'ama', arm,
                                        build_snapshot=build_freeze)
            write_new(root / 'accepted.json', {'manifest_sha256': digest(root / 'manifest.json'),
                'physical_catalog': physical[manifest['databases']['ama']], 'local_profile': memory_gen, 'runtime': runtime})
            judged, _, _ = journal(f'ama-{arm}-judge', [i + ':n000' for i in ids], 'judge', 'ama',
                answer_snapshot=freeze, reference_revision=pilot.AMA_REV,
                reference_sha256=digest(ref / 'evaluation_metrics.py'))
            path = judged / 'outcomes.json'
            write_new(path, {'summary': {'status': 'COMPLETE', 'ids': ids, 'arm': arm,
                'cohort_sha256': am['cohort_sha256'], 'judged': 12, 'generated': 12,
                'local_profile': judge, **freeze}, 'items': [
                    {'id': i, 'status': 'graded', 'rubric_count': 1, 'score': 0.0} for i in ids]})
            command(f'ama-{arm}-answer', 'ama')
            command(f'ama-{arm}-judge', 'ama', path)
        (out / 'controls').mkdir()
        calls(out / 'controls', 12, kind='judge', profile=judge)
        write_new(out / 'controls.json', {'strict_binary_parser': True, 'total': 12, 'positive': 6,
            'negative': 6, 'seed': 20261128, 'positive_correct': 6, 'negative_correct': 6,
            'contradictions_rejected': 3, 'profile': judge,
            'receipts_sha256': digest(out / 'controls/receipts.jsonl')})
        return manifest, physical

    def test_verify_full_terminal_fixture_and_detects_changed_score(self):
        manifest, physical = self.verification_fixture()
        before = {str(p): (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in self.output.rglob('*') if p.is_file()}
        with (patch.object(pilot, 'connect'), patch.object(pilot, 'identity',
              side_effect=lambda pg, plan, name: physical[name]),
              patch.object(pilot.subprocess, 'Popen') as popen):
            result = pilot.verify(self.plan, manifest, self.output)
            self.assertEqual(result['status'], 'PASS')
            self.assertEqual(result['sql_rows'], 10)
            self.assertEqual(result['graded_memory_predictions'], 24)
            popen.assert_not_called()
            self.assertEqual(before, {str(p): (p.read_bytes(), p.stat().st_mtime_ns)
                                     for p in self.output.rglob('*') if p.is_file()})
            for relative in ('es-raw-answer/manifest.json', 'ama-ontology-judge/manifest.json'):
                path = self.output / relative
                original = path.read_bytes()
                for fields in ({'request_reasoning_effort': 'none'}, {'ollama_think': False},
                               {'reasoning_effort': 'none', 'request_reasoning_effort': 'none',
                                'ollama_think': False, 'family': 'qwen35'}):
                    record = read_json(path)
                    record['local_profile'].update(fields)
                    path.write_bytes(encoded(record))
                    with self.subTest(relative=relative, fields=fields), self.assertRaises(ValueError):
                        pilot.verify(self.plan, manifest, self.output)
                    path.write_bytes(original)
            score = self.output / 'es-raw-score.json'
            original = score.read_bytes()
            score.write_bytes(original + b' ')
            with self.assertRaises(ValueError):
                pilot.verify(self.plan, manifest, self.output)
            score.write_bytes(original)
            broken = read_json(score)
            broken['items'][0]['correct'] = None
            score.write_bytes(encoded(broken))
            with self.assertRaises(ValueError):
                pilot.verify(self.plan, manifest, self.output)

    def test_forwarded_postgres_identity_uses_client_endpoint_and_native_cidr(self):
        pg = Mock()
        pg.info.host = '127.0.0.1'
        pg.info.hostaddr = '127.0.0.1'
        pg.info.port = 64351
        plan = copy.deepcopy(self.plan)
        plan['postgres']['port'] = 64351
        # Exact SQL row observed from the registered dockerized Postgres.
        pg.execute.return_value.fetchone.return_value = ('postgres', 5, '172.17.0.2/32', 64351)
        self.assertEqual(pilot.identity(pg, plan, 'postgres')['server_address'], '172.17.0.2/32')
        pg.execute.return_value.fetchone.return_value = ('postgres', 5, '127.0.0.1/32', 64351)
        pilot.identity(pg, plan, 'postgres')
        for change in ('remote.example', '172.17.0.2'):
            pg.info.hostaddr = change
            with self.assertRaises(ValueError):
                pilot.identity(pg, plan, 'postgres')

    def test_git_probes_and_child_environment_isolate_global_config(self):
        with patch.object(pilot.subprocess, 'run', return_value=Mock(stdout='')) as run:
            pilot.git_source(self.root, '')
        for call in run.call_args_list:
            self.assertTrue(pilot.GIT_ENV.items() <= call.kwargs['env'].items())
            self.assertNotIn('OPENROUTER_API_KEY', call.kwargs['env'])
        with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'never-pass'}):
            env = pilot.environment(self.plan, 'aobench_test')
        self.assertTrue(pilot.GIT_ENV.items() <= env.items())
        self.assertNotIn('OPENROUTER_API_KEY', env)

    def test_verify_explicit_none_runtime_and_receipt_proof(self):
        for name in ('generation', 'judge'):
            self.plan[name]['reasoning_effort'] = 'none'
        self.profile.update(family='qwen35', reasoning_effort='none', ollama_think=False)
        self.plan_path.write_bytes(encoded(self.plan))
        manifest, physical = self.verification_fixture()
        with (patch.object(pilot, 'connect'), patch.object(pilot, 'identity',
              side_effect=lambda pg, plan, name: physical[name])):
            pilot.verify(self.plan, manifest, self.output)
            for relative in ('es-raw-answer/manifest.json', 'ama-ontology-answer/manifest.json',
                             'ama-ontology-judge/manifest.json', 'ama-build/accepted.json'):
                path = self.output / relative
                original = path.read_bytes()
                for value in (0, True):
                    record = read_json(path)
                    record['local_profile']['ollama_think'] = value
                    path.write_bytes(encoded(record))
                    with self.subTest(relative=relative, value=value), self.assertRaises(ValueError):
                        pilot.verify(self.plan, manifest, self.output)
                    path.write_bytes(original)
            path = self.output / 'ama-build/accepted.json'
            original = path.read_bytes()
            accepted = read_json(path)
            del accepted['runtime']['local_profile']['reasoning_effort']
            path.write_bytes(encoded(accepted))
            with self.assertRaises(ValueError):
                pilot.verify(self.plan, manifest, self.output)
            path.write_bytes(original)
            for name in ('es-raw-answer', 'ama-ontology-judge'):
                path = self.output / name / 'receipts.jsonl'
                original = path.read_bytes()
                rows = [json.loads(line) for line in original.splitlines()]
                for row in rows:
                    row.pop('request_reasoning_effort', None)
                self.lines(path, rows)
                with self.subTest(name=name), self.assertRaises(ValueError):
                    pilot.verify(self.plan, manifest, self.output)
                path.write_bytes(original)
                rows = [json.loads(line) for line in original.splitlines()]
                for row in rows:
                    if row['kind'] != 'embedding':
                        row['ollama_think'] = 0
                self.lines(path, rows)
                with self.subTest(name=name, numeric_false=True), self.assertRaises(ValueError):
                    pilot.verify(self.plan, manifest, self.output)
                path.write_bytes(original)

    def test_verify_rejects_command_tampering_replayed_calls_and_missing_treatment(self):
        manifest, physical = self.verification_fixture()
        with (patch.object(pilot, 'connect'), patch.object(pilot, 'identity',
              side_effect=lambda pg, plan, name: physical[name])):
            with patch.object(pilot.time, 'time', return_value=manifest['started_unix'] + 86400):
                self.assertEqual(pilot.verify(self.plan, manifest, self.output)['elapsed_seconds'], 1)
            for field, value in (('argv', []), ('cwd', '/tmp'),
                                 ('database', manifest['databases']['tr_raw'])):
                path = self.output / 'commands/es-ingest/command.json'
                original = path.read_bytes()
                record = read_json(path)
                record[field] = value
                path.write_bytes(encoded(record))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    pilot.verify(self.plan, manifest, self.output)
                path.write_bytes(original)
            attempt = self.output / 'commands/es-ingest/attempt-0.json'
            original = attempt.read_bytes()
            attempt.unlink()
            with self.assertRaises(ValueError):
                pilot.verify(self.plan, manifest, self.output)
            attempt.write_bytes(original)
            replay = self.output / 'ama-ontology-answer/receipts.jsonl'
            original = replay.read_bytes()
            replay.write_bytes((self.output / 'ama-raw-answer/receipts.jsonl').read_bytes())
            with self.assertRaises(ValueError):
                pilot.verify(self.plan, manifest, self.output)
            replay.write_bytes(original)
            # Direct validators keep the native frozen snapshot unchanged in these regressions.
            build = self.output / 'ama-build'
            meta = read_json(build / 'manifest.json')
            rows = [json.loads(line) for line in (build / 'events.jsonl').read_text().splitlines()]
            event = rows[-1]
            mapping = pilot.memory_treatment(self.plan, self.output, meta, {event['id']: event})
            for key in ('nodes', 'embeddings'):
                broken = copy.deepcopy(event)
                broken['coverage'][key] = 0 if key == 'nodes' else {'conversation': 1, 'conversation_semantic': 0, '1hop_pathes': 0}
                with self.assertRaises(ValueError):
                    pilot.memory_treatment(self.plan, self.output, meta, {event['id']: broken})
            trace = {'raw_vector_hits': 1, 'graph_hits': 0, 'selected_packets': [0]}
            with self.assertRaises(KeyError):
                pilot.memory_traces({'q': {}}, mapping, 'ontology')
            with self.assertRaises(KeyError):
                pilot.memory_traces({'q': {'retrieval': trace}}, mapping, 'ontology')

    def test_installed_cli_manifest_and_packaged_marketplace_payload(self):
        root = pilot.REPO / 'plugins/autoontology-replication'
        manifest = read_json(root / '.codex-plugin/plugin.json')
        self.assertFalse((root / 'plugin.json').exists())
        self.assertEqual(manifest['version'], '0.1.1')
        self.assertEqual(manifest['skills'], './skills/')
        self.assertEqual(manifest['hooks'], './hooks/hooks.json')
        market = read_json(root / 'marketplace.json')
        self.assertEqual(market['plugins'][0]['source']['path'], './plugins/autoontology-replication')
        hooks = read_json(root / 'hooks/hooks.json')
        self.assertEqual(set(hooks['hooks']), {'UserPromptSubmit'})
        self.assertIn('${PLUGIN_ROOT}', hooks['hooks']['UserPromptSubmit'][0]['hooks'][0]['command'])


if __name__ == '__main__':
    unittest.main()
