"""Synthetic recovery artifacts and fake judge transport only."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from analysis import beam_recovery as recovery
from aobench.artifacts import digest, encoded, read_json, write_new
from aobench.memory_data import REVISIONS, ABILITIES
from aobench.scoring import prediction_snapshot


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def sleep(self, delay):
        self.now += delay


class Beam:
    """Synthetic reference interface; exercises real grade_atom and guarded ask."""
    def score_question(self, **kwargs):
        return NS(score=json.loads(kwargs['ask']('SYNTHETIC_BLINDED_PROMPT'))['score'])


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cohort, self.phase = self.root/'cohort', self.root/'phase'
        self.cohort.mkdir(); self.phase.mkdir()
        ids = [f'beam-0000:q{i:02d}' for i in range(3)]
        queries = [{'id': key, 'scope': 'beam-0000', 'question': 'Synthetic question?'} for key in ids]
        gold = [{'id': key, 'scope': 'beam-0000', 'category': ABILITIES[0],
                 'reference': 'Synthetic gold', 'rubric': ['first', 'second'] if i < 2 else ['only']}
                for i, key in enumerate(ids)]
        hashes = {}
        for kind, rows in (('queries', queries), ('gold', gold)):
            path = self.cohort/(kind+'.jsonl')
            path.write_bytes(b''.join(encoded(row) for row in rows))
            hashes[kind] = digest(path)
        write_new(self.cohort/'cohort.json', {'dataset': 'beam', 'revision': REVISIONS['beam'],
                  'scopes': ['beam-0000'], 'ids': ids, 'hashes': hashes})
        common = {'version': 1, 'dataset': 'beam', 'cohort_sha256': digest(self.cohort/'cohort.json'),
                  'instrument_sha256': recovery.code_hash(), 'workers': 4}
        for arm in recovery.ARMS:
            answers = [{'id': key, 'status': 'ok', 'seconds': 1,
                        'answer': 'Synthetic answer' if i < 2 else ''} for i, key in enumerate(ids)]
            ah = self.journal('a-'+arm, {**common, 'operation': 'answer', 'arm': arm, 'ids': ids}, answers)
            atoms = []
            for i, key in enumerate(ids):
                for n in range(2 if i < 2 else 1):
                    row = {'id': f'{key}:n{n:03d}', 'seconds': 1}
                    if i == 2:
                        row.update(status='ok', grade=None, generation_status='ok')
                    elif i == 0 and n == 0:
                        row.update(status='ok', grade=.5)
                    else:
                        row.update(status='transport_error', error='PRIVATE_ERROR_SENTINEL')
                    atoms.append(row)
            self.journal('j-'+arm, {**common, 'operation': 'judge', 'ids': [a['id'] for a in atoms],
                         'answer_snapshot': ah, 'judge_model': recovery.judge.BEAM_MODEL,
                         'reference_revision': recovery.judge.EVAL_REV, 'reference_sha256': None}, atoms)
        self.plan, _, _ = recovery.frozen(self.cohort, self.phase)
        self.plan_path = self.root/'plan.json'
        write_new(self.plan_path, self.plan)
        self.expected = digest(self.plan_path)
        self.child = self.root/'child'
        self.clock = Clock()
        self.sends = []
        self.factories = 0

    def journal(self, name, manifest, rows):
        root = self.phase/name
        root.mkdir()
        write_new(root/'manifest.json', manifest)
        events = []
        for row in rows:
            events.extend([{'id': row['id'], 'status': 'started'}, row])
        (root/'events.jsonl').write_bytes(b''.join(encoded(row) for row in events))
        return prediction_snapshot(root)[2]

    def fake_factory(self, effect=None):
        def factory(dataset, receipts, *, workers):
            self.factories += 1
            self.assertEqual((dataset, workers), ('beam', 1))
            def ask(prompt, *, system=None):
                self.sends.append(self.clock())
                cid = f'synthetic-{len(self.sends)}'
                receipts.emit('judge', 0, status='started', call_id=cid, model=recovery.judge.BEAM_MODEL)
                parse_error = None
                try:
                    if effect:
                        effect()
                except recovery.judge.ParseError as exc:
                    # Pinned native transport records success before parsing.
                    parse_error = exc
                except Exception:
                    receipts.emit('judge', 0, status='unknown_cost', call_id=cid,
                                  model=recovery.judge.BEAM_MODEL)
                    raise
                receipts.emit('judge', 0, status='ok', call_id=cid,
                              model=recovery.judge.BEAM_MODEL, provider_id=f'PRIVATE_ID_{cid}',
                              tokens={'input_tokens': 12, 'output_tokens': 4, 'total_tokens': 16})
                if parse_error is not None:
                    raise parse_error
                return '{"score":1,"reason":"synthetic"}'
            return ask
        return factory

    def run_live(self, *, effect=None, expected=None, **kwargs):
        with patch.object(recovery.judge, 'beam_reference', return_value=Beam()), \
             patch.object(recovery.judge, 'make_ask', side_effect=self.fake_factory(effect)):
            return recovery.live(self.cohort, self.phase, self.plan_path, expected or self.expected,
                                 self.child, max_calls=kwargs.pop('max_calls', 20), interval=2,
                                 stop_file=self.root/'STOP', clock=self.clock,
                                 sleep=self.clock.sleep, **kwargs)

    def original_bytes(self):
        return {str(p.relative_to(self.phase)): p.read_bytes() for p in self.phase.rglob('*') if p.is_file()}

    def test_full_assembly_prefix_grades_missing_and_native_no_paid_resume(self):
        before = self.original_bytes()
        self.assertEqual([e['arm'] for e in self.plan['queue']], ['raw', 'ontology']*3)
        result = self.run_live()
        self.assertEqual((result['status'], result['calls'], result['accepted']), ('RECOVERY_COMPLETE', 6, 6))
        self.assertEqual(self.factories, 1)
        self.assertEqual(self.sends, [2, 4, 6, 8, 10, 12])
        output = self.root/'effective'
        result = recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected, self.child, output)
        self.assertEqual(result['recovered'], 6)
        self.assertFalse(read_json(output/'provenance.json')['fully_rated'])
        for arm in recovery.ARMS:
            original, effective = self.phase/('j-'+arm), output/('j-'+arm)
            self.assertEqual((original/'manifest.json').read_bytes(), (effective/'manifest.json').read_bytes())
            self.assertTrue((effective/'events.jsonl').read_bytes().startswith((original/'events.jsonl').read_bytes()))
            manifest, latest, _ = prediction_snapshot(effective)
            self.assertEqual(latest[manifest['ids'][0]]['grade'], .5)
            self.assertIsNone(latest[manifest['ids'][-1]]['grade'])
            self.assertTrue(all(row['status'] == 'ok' for row in latest.values()))
            # Existing runner must export outcomes with no pending provider work,
            # preserving the original manifest's workers setting and code hash.
            from aobench.memory import judge as native_judge
            args = NS(cohort=self.cohort, run=self.phase/('a-'+arm), output=effective,
                      operation='judge', workers=4, resume=True, retry_failed=False, eval_root=None)
            with patch.object(recovery.judge, 'beam_reference', return_value=Beam()), \
                 patch.object(recovery.judge, 'make_ask', side_effect=AssertionError('no paid calls')):
                native = native_judge(args)
                self.assertEqual(native, {'status': 'PARTIAL', 'planned': 3, 'generated': 2, 'judged': 2})
        self.assertEqual(self.original_bytes(), before)
        receipts = (self.child/'receipts.jsonl').read_text()
        self.assertIn('"atom":', receipts)
        self.assertIn('"arm":', receipts)
        with self.assertRaises(FileExistsError):
            recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected, self.child, output)

    def test_bounded_resume_and_incomplete_assembly_refusal(self):
        self.assertEqual(self.run_live(max_calls=1)['status'], 'PARTIAL')
        with self.assertRaises(ValueError):
            recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                              self.child, self.root/'effective')
        self.assertFalse((self.root/'effective').exists())
        self.assertEqual(self.run_live(resume=True)['calls'], 5)
        self.assertEqual(self.run_live(resume=True)['calls'], 0)
        self.assertEqual(len(self.sends), 6)

    def test_digest_mismatch_and_tampered_original_refuse_before_client(self):
        with self.assertRaises(ValueError):
            self.run_live(expected='0'*64)
        self.assertFalse(self.child.exists())
        path = self.phase/'a-raw'/'events.jsonl'
        path.write_bytes(path.read_bytes().replace(b'Synthetic answer', b'Changed answer'))
        with self.assertRaises(ValueError):
            self.run_live()
        self.assertFalse(self.sends)

    def test_interrupted_start_never_replayed(self):
        def interrupt():
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.run_live(effect=interrupt)
        self.assertEqual(len(self.sends), 1)
        latest, _ = recovery.child_snapshot(self.child, self.plan)
        self.assertEqual(next(iter(latest.values()))['status'], 'started')
        resumed = self.run_live(resume=True)
        self.assertEqual((resumed['held'], resumed['accepted'], resumed['untouched']), (1, 5, 0))
        self.assertEqual(len(self.sends), 6)

    def test_quota_and_429_stop_before_next_request_and_never_replay(self):
        for status, code in ((429, 'rate_limit_exceeded'), (400, 'credit_balance_exhausted'),
                             (403, 'insufficient_quota')):
            with self.subTest(status=status, code=code):
                self.child = self.root/f'child-{status}'
                self.sends.clear()
                def fail():
                    exc = RuntimeError('PRIVATE_PROVIDER_ID_KEY_SENTINEL')
                    exc.status_code, exc.code = status, code
                    raise recovery.judge.JudgeTransport('PRIVATE_ERROR_SENTINEL') from exc
                result = self.run_live(effect=fail)
                self.assertEqual((result['status'], result['calls'], result['http_status'],
                                  result['provider_code']), ('STOPPED', 1, status, code))
                resumed = self.run_live(resume=True)
                self.assertEqual((resumed['held'], resumed['calls']), (1, 5))
                if status == 429:
                    self.assertEqual(self.run_live(resume=True, retry_refused=True)['calls'], 1)
                    recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                                      self.child, self.root/f'effective-{status}')
                else:
                    self.assertEqual(self.run_live(resume=True, retry_refused=True)['calls'], 0)
                self.assertNotIn('PRIVATE', (self.child/'events.jsonl').read_text())

    def test_parse_timeout_and_transport_preserve_prior_success_stop(self):
        for i, error in enumerate((recovery.judge.ParseError, recovery.judge.DeadlineError,
                                   recovery.judge.JudgeTransport)):
            with self.subTest(error=error):
                self.child = self.root/f'failure-{i}'
                self.sends.clear()
                def fail_second():
                    if len(self.sends) == 2:
                        raise error('PRIVATE_ERROR_SENTINEL')
                result = self.run_live(effect=fail_second)
                self.assertEqual((result['status'], result['calls']), ('STOPPED', 2))
                latest, _ = recovery.child_snapshot(self.child, self.plan)
                self.assertEqual([r['status'] for r in latest.values()][0], 'ok')
                self.assertEqual(len(latest), 2)
                resumed = self.run_live(resume=True)
                self.assertEqual((resumed['held'], resumed['accepted']), (1, 5))
                self.assertEqual(len(self.sends), 6)
                self.assertEqual(self.run_live(resume=True, retry_refused=True)['calls'], 0)

    def test_stop_file_checked_again_after_pacing(self):
        def sleep(delay):
            self.clock.sleep(delay)
            (self.root/'STOP').touch()
        with patch.object(recovery.judge, 'beam_reference', return_value=Beam()), \
             patch.object(recovery.judge, 'make_ask', side_effect=self.fake_factory()):
            result = recovery.live(self.cohort, self.phase, self.plan_path, self.expected,
                                   self.child, max_calls=2, interval=2, stop_file=self.root/'STOP',
                                   clock=self.clock, sleep=sleep)
        self.assertEqual(result['calls'], 0)
        self.assertFalse(self.sends)
        self.assertEqual(recovery.child_snapshot(self.child, self.plan)[0], {})
        (self.root/'STOP').unlink()
        self.assertEqual(self.run_live(resume=True)['accepted'], 6)

    def test_plan_is_deterministic_create_only_and_stdout_is_aggregate(self):
        stream = io.StringIO()
        args = ['plan', '--cohort', str(self.cohort), '--phase-run', str(self.phase),
                '--output', str(self.root/'export.json')]
        with contextlib.redirect_stdout(stream):
            self.assertEqual(recovery.main(args), 0)
            self.assertEqual(recovery.main(args), 1)
        self.assertEqual(digest(self.root/'export.json'), self.expected)
        for forbidden in ('PRIVATE', 'beam-0000', str(self.root), 'Synthetic'):
            self.assertNotIn(forbidden, stream.getvalue())

    def test_unresolved_answers_and_noneligible_failures_stay_untouched(self):
        for arm in recovery.ARMS:
            answer_path = self.phase/('a-'+arm)/'events.jsonl'
            events = [json.loads(line) for line in answer_path.read_bytes().splitlines()]
            events = [r for r in events if not (r['id'].endswith('q01') and r['status'] == 'ok')]
            answer_path.write_bytes(b''.join(encoded(r) for r in events))
            judge_root = self.phase/('j-'+arm)
            manifest = read_json(judge_root/'manifest.json')
            manifest['answer_snapshot'] = prediction_snapshot(answer_path.parent)[2]
            (judge_root/'manifest.json').write_bytes(encoded(manifest))
            events = [json.loads(line) for line in (judge_root/'events.jsonl').read_bytes().splitlines()]
            for row in events:
                if row['id'].endswith('q01:n000') and row['status'] == 'transport_error':
                    row['status'] = 'parse_error'
            (judge_root/'events.jsonl').write_bytes(b''.join(encoded(r) for r in events))
        self.plan, _, _ = recovery.frozen(self.cohort, self.phase)
        self.plan_path = self.root/'unresolved-plan.json'
        write_new(self.plan_path, self.plan)
        self.expected = digest(self.plan_path)
        self.assertEqual(len(self.plan['queue']), 2)
        before = self.original_bytes()
        self.assertEqual(self.run_live()['calls'], 2)
        output = self.root/'effective'
        recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected, self.child, output)
        for arm in recovery.ARMS:
            _, original, _ = prediction_snapshot(self.phase/('j-'+arm))
            _, effective, _ = prediction_snapshot(output/('j-'+arm))
            for key, row in original.items():
                if ':q01:' in key:
                    self.assertEqual(effective[key], row)
        self.assertEqual(self.original_bytes(), before)
        self.assertFalse(read_json(output/'provenance.json')['fully_rated'])

    def test_refusal_after_success_preserves_grade_and_attempt_receipts(self):
        def fail_second():
            if len(self.sends) == 2:
                exc = RuntimeError('PRIVATE')
                exc.status_code, exc.code = 429, 'insufficient_quota'
                raise recovery.judge.JudgeTransport('PRIVATE') from exc
        first = self.run_live(effect=fail_second)
        self.assertEqual((first['accepted'], first['held'], first['calls']), (1, 1, 2))
        before, _ = recovery.child_snapshot(self.child, self.plan)
        success = next(r for r in before.values() if r['status'] == 'ok')
        resumed = self.run_live(resume=True, retry_refused=True)
        self.assertEqual((resumed['accepted'], resumed['held'], resumed['calls']), (6, 0, 5))
        after, _ = recovery.child_snapshot(self.child, self.plan)
        self.assertEqual(after[success['id']], success)
        output = self.root/'effective'
        recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected, self.child, output)
        counts = read_json(output/'provenance.json')['recovery_receipt_counts']
        self.assertEqual(counts, {'accepted': 6, 'definite_refusal_with_unknown_cost_receipt': 1})

    def test_native_refusal_missing_call_count_refuses_resume(self):
        def refuse():
            exc = RuntimeError('PRIVATE')
            exc.status_code, exc.code = 429, 'insufficient_quota'
            raise recovery.judge.JudgeTransport('PRIVATE') from exc
        self.run_live(effect=refuse)
        path = self.child/'events.jsonl'
        events = [json.loads(r) for r in path.read_bytes().splitlines()]
        events[-1].pop('call_count')
        path.write_bytes(b''.join(encoded(r) for r in events))
        self.assert_resume_refuses_before_factory()

    def test_initialization_failure_creates_no_claim(self):
        with patch.object(recovery.judge, 'beam_reference', return_value=Beam()), \
             patch.object(recovery.judge, 'make_ask', side_effect=ValueError('no synthetic key')):
            with self.assertRaises(ValueError):
                recovery.live(self.cohort, self.phase, self.plan_path, self.expected,
                              self.child, max_calls=2, interval=2, stop_file=self.root/'STOP')
        self.assertEqual(recovery.child_snapshot(self.child, self.plan)[0], {})
        self.assertEqual(self.run_live(resume=True)['calls'], 6)

    def test_stop_race_is_known_unsent_and_explicitly_continued(self):
        from aobench.artifacts import Journal
        claim = Journal.claim
        def stop_after_claim(journal, key):
            result = claim(journal, key)
            (self.root/'STOP').touch()
            return result
        with patch.object(Journal, 'claim', stop_after_claim):
            result = self.run_live()
        self.assertEqual((result['calls'], result['known_unsent'], result['held']), (0, 1, 0))
        (self.root/'STOP').unlink()
        self.assertEqual(self.run_live(resume=True)['accepted'], 6)
        events = [json.loads(r) for r in (self.child/'events.jsonl').read_bytes().splitlines()]
        self.assertTrue(events[2]['explicit_retry'])
        recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                          self.child, self.root/'effective')

    def test_receipts_are_required_complete_and_strictly_correlated(self):
        self.run_live()
        path = self.child/'receipts.jsonl'
        original = path.read_bytes()
        rows = [json.loads(r) for r in original.splitlines()]
        variants = [None, original[:-1], b'', b''.join(encoded(r) for r in rows[:-1]),
                    original + encoded(rows[-1]),
                    b''.join(encoded({**r, 'model': 'foreign'}) for r in rows),
                    b''.join(encoded({**r, 'arm': 'ontology'}) if i == 1 else encoded(r)
                             for i, r in enumerate(rows)),
                    b''.join(encoded({k: v for k, v in r.items() if k != 'provider_id'})
                             for r in rows)]
        for variant in variants:
            if variant is None:
                path.unlink()
            else:
                path.write_bytes(variant)
            with self.subTest(variant=variants.index(variant)), self.assertRaises((ValueError, FileNotFoundError)):
                recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                                  self.child, self.root/'effective')
            self.assertFalse((self.root/'effective').exists())
            path.write_bytes(original)
        recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                          self.child, self.root/'effective')
        public = (self.root/'effective'/'provenance.json').read_text()
        self.assertNotIn('PRIVATE_ID', public)
        self.assertNotIn('synthetic-', public)

    def assert_resume_refuses_before_factory(self):
        before = (self.factories, list(self.sends))
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.run_live(resume=True, retry_refused=True)
        self.assertEqual((self.factories, self.sends), before)
        self.assertFalse((self.child/'.writer.lock').exists())

    def test_resume_reconciles_missing_and_whole_line_truncated_events(self):
        self.run_live(max_calls=2)
        path = self.child/'events.jsonl'
        original = path.read_bytes()
        rows = original.splitlines(keepends=True)
        # Include a ledger cut back to a complete earlier attempt, and one
        # retaining only an outcome without its corresponding claim.
        for variant in (None, b'', b''.join(rows[:2]), b''.join(rows[1:])):
            with self.subTest(variant=variant):
                if variant is None:
                    path.unlink()
                else:
                    path.write_bytes(variant)
                self.assert_resume_refuses_before_factory()
                path.write_bytes(original)

    def test_resume_reconciles_lost_success_receipts_before_next_item(self):
        self.run_live(max_calls=2)
        path = self.child/'receipts.jsonl'
        original = path.read_bytes()
        rows = original.splitlines(keepends=True)
        for variant in (None, b'', original[:-1], b''.join(rows[:-1]),
                        b''.join(rows[:-2])):
            with self.subTest(variant=variant):
                if variant is None:
                    path.unlink()
                else:
                    path.write_bytes(variant)
                self.assert_resume_refuses_before_factory()
                path.write_bytes(original)

    def test_resume_refusal_requires_its_complete_pair(self):
        def refuse():
            exc = RuntimeError('PRIVATE')
            exc.status_code, exc.code = 429, 'rate_limit_exceeded'
            raise recovery.judge.JudgeTransport('PRIVATE') from exc
        self.run_live(effect=refuse)
        path = self.child/'receipts.jsonl'
        original = path.read_bytes()
        for variant in (b'', original.splitlines(keepends=True)[0]):
            path.write_bytes(variant)
            self.assert_resume_refuses_before_factory()
        path.write_bytes(original)
        self.assertEqual(self.run_live(resume=True, retry_refused=True)['accepted'], 6)

    def test_terminal_transport_and_deadline_require_native_unknown_cost_pair(self):
        for error in (recovery.judge.JudgeTransport, recovery.judge.DeadlineError):
            with self.subTest(error=error):
                self.child = self.root/error.__name__
                def fail():
                    cause = RuntimeError('PRIVATE')
                    cause.status_code = 503 if error is recovery.judge.JudgeTransport else 408
                    raise error('PRIVATE') from cause
                first = self.run_live(effect=fail)
                self.assertEqual((first['calls'], first['held']), (1, 1))
                path = self.child/'receipts.jsonl'
                original = path.read_bytes()
                rows = [json.loads(line) for line in original.splitlines()]
                self.assertEqual([row['status'] for row in rows], ['started', 'unknown_cost'])
                self.assertEqual(recovery.receipt_evidence(self.child, self.plan)[1],
                                 {'held_uncertain': 1})
                success = {**rows[1], 'status': 'ok', 'provider_id': 'PRIVATE_CONFLICT',
                           'tokens': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}
                # Whole-line truncation remains valid JSONL but loses the native
                # terminal. A structurally valid success contradicts the event.
                for variant in (b'', encoded(rows[0]), encoded(rows[0])+encoded(success)):
                    with self.subTest(receipts=variant):
                        path.write_bytes(variant)
                        self.assert_resume_refuses_before_factory()
                path.write_bytes(original)
                events_path = self.child/'events.jsonl'
                events = [json.loads(line) for line in events_path.read_bytes().splitlines()]
                for field in ('receipt_call_id', 'call_count'):
                    changed = [dict(event) for event in events]
                    changed[-1].pop(field)
                    events_path.write_bytes(b''.join(encoded(event) for event in changed))
                    self.assert_resume_refuses_before_factory()
                for count in (0, 2, True):
                    changed = [dict(event) for event in events]
                    changed[-1]['call_count'] = count
                    events_path.write_bytes(b''.join(encoded(event) for event in changed))
                    self.assert_resume_refuses_before_factory()
                events_path.write_bytes(b''.join(encoded(event) for event in events))
                resumed = self.run_live(resume=True, retry_refused=True)
                self.assertEqual((resumed['calls'], resumed['held'], resumed['accepted']), (5, 1, 5))

    def test_resume_and_assembly_require_native_usage_and_unique_response_ids(self):
        self.run_live()
        path = self.child/'receipts.jsonl'
        original = path.read_bytes()
        rows = [json.loads(line) for line in original.splitlines()]
        mutations = [
            lambda rs: rs[3].update(provider_id=rs[1]['provider_id']),
            lambda rs: rs[1].update(provider_id=''),
            lambda rs: rs[1].update(tokens={}),
            lambda rs: rs[1]['tokens'].pop('total_tokens'),
            lambda rs: rs[1]['tokens'].update(input_tokens=-1),
            lambda rs: rs[1]['tokens'].update(output_tokens=True),
            lambda rs: rs[1]['tokens'].update(total_tokens=1.5),
            lambda rs: rs[0].update(atom=rs[2]['atom'], arm=rs[2]['arm']),
        ]
        for mutate in mutations:
            changed = json.loads(json.dumps(rows))
            mutate(changed)
            path.write_bytes(b''.join(encoded(row) for row in changed))
            self.assert_resume_refuses_before_factory()
            with self.assertRaises(ValueError):
                recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                                  self.child, self.root/'effective')
            self.assertFalse((self.root/'effective').exists())
        # Pinned native emitter can report all token values as null.
        for row in rows:
            if row['status'] == 'ok':
                row['tokens'] = dict.fromkeys(('input_tokens', 'output_tokens', 'total_tokens'))
        path.write_bytes(b''.join(encoded(row) for row in rows))
        self.assertEqual(self.run_live(resume=True)['calls'], 0)
        recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected,
                          self.child, self.root/'effective')

    def test_crash_claim_with_zero_one_or_two_receipts_stays_held(self):
        def interrupt():
            raise KeyboardInterrupt()
        for count in (0, 1, 2):
            with self.subTest(receipt_count=count):
                self.child = self.root/f'crash-{count}'
                with self.assertRaises(KeyboardInterrupt):
                    self.run_live(effect=interrupt)
                path = self.child/'receipts.jsonl'
                rows = [json.loads(line) for line in path.read_bytes().splitlines()]
                if count == 0:
                    path.unlink()
                elif count == 2:
                    rows.append({**rows[0], 'status': 'ok',
                                 'provider_id': f'PRIVATE_CRASH_{count}',
                                 'tokens': dict.fromkeys(('input_tokens', 'output_tokens', 'total_tokens'))})
                    path.write_bytes(b''.join(encoded(row) for row in rows))
                start = len(self.sends)
                result = self.run_live(resume=True, retry_refused=True)
                self.assertEqual((result['held'], result['accepted'], result['calls']), (1, 5, 5))
                self.assertEqual(len(self.sends)-start, 5)
                self.assertEqual(self.run_live(resume=True, retry_refused=True)['calls'], 0)

    def test_parse_after_provider_success_is_consistent_held_evidence(self):
        def parse_response(**kwargs):
            kwargs['ask']('SYNTHETIC_BLINDED_PROMPT')
            raise recovery.judge.ParseError('PRIVATE')
        beam = Beam()
        beam.score_question = parse_response
        with patch.object(recovery.judge, 'beam_reference', return_value=beam), \
             patch.object(recovery.judge, 'make_ask', side_effect=self.fake_factory()):
            result = recovery.live(self.cohort, self.phase, self.plan_path, self.expected,
                                   self.child, max_calls=2, interval=2, stop_file=self.root/'STOP',
                                   clock=self.clock, sleep=self.clock.sleep)
        self.assertEqual((result['calls'], result['held']), (1, 1))
        path = self.child/'receipts.jsonl'
        original = path.read_bytes()
        rows = [json.loads(line) for line in original.splitlines()]
        for variant in (encoded(rows[0]),
                        encoded(rows[0])+encoded({**rows[1], 'status': 'unknown_cost'})):
            path.write_bytes(variant)
            self.assert_resume_refuses_before_factory()
        path.write_bytes(original)
        self.assertEqual(self.run_live(resume=True, retry_refused=True)['calls'], 5)
        self.assertEqual(self.run_live(resume=True, retry_refused=True)['calls'], 0)

    def test_pre_send_parse_without_receipt_stays_held(self):
        def pre_send_parse(**kwargs):
            raise recovery.judge.ParseError('PRIVATE')
        beam = Beam()
        beam.score_question = pre_send_parse
        with patch.object(recovery.judge, 'beam_reference', return_value=beam), \
             patch.object(recovery.judge, 'make_ask', side_effect=self.fake_factory()):
            result = recovery.live(self.cohort, self.phase, self.plan_path, self.expected,
                                   self.child, max_calls=2, interval=2, stop_file=self.root/'STOP',
                                   clock=self.clock, sleep=self.clock.sleep)
        self.assertEqual((result['calls'], result['held']), (0, 1))
        self.assertFalse((self.child/'receipts.jsonl').exists())
        self.assertEqual(self.run_live(resume=True)['calls'], 5)

    def test_output_paths_protect_inputs_including_missing_receipt(self):
        before = self.original_bytes()
        for path in (self.phase/'new', self.cohort/'new', self.phase/'j-raw'/'receipts.jsonl',
                     self.root, self.plan_path/'descendant'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                recovery.live(self.cohort, self.phase, self.plan_path, self.expected, path,
                              max_calls=1, interval=2, stop_file=self.root/'STOP')
        for path in (self.phase/'new-plan', self.cohort/'new-plan',
                     self.phase/'j-raw'/'receipts.jsonl'):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(recovery.main(['plan', '--cohort', str(self.cohort),
                    '--phase-run', str(self.phase), '--output', str(path)]), 1)
            self.assertFalse(path.exists())
        self.run_live()
        for path in (self.phase/'new', self.cohort/'new', self.child/'new',
                     self.phase/'j-raw'/'receipts.jsonl', self.plan_path/'new', self.root):
            with self.subTest(path=path), self.assertRaises(ValueError):
                recovery.assemble(self.cohort, self.phase, self.plan_path, self.expected, self.child, path)
        self.assertEqual(before, self.original_bytes())
        link = self.root/'phase-link'
        link.symlink_to(self.phase, target_is_directory=True)
        with self.assertRaises(ValueError):
            recovery.disjoint(link/'new', self.phase)

    def test_stale_foreign_instrument_and_cross_arm_lineage(self):
        manifests = [self.phase/name/'manifest.json' for name in ('a-raw', 'a-ontology', 'j-raw', 'j-ontology')]
        original = {p: p.read_bytes() for p in manifests}
        for p in manifests:
            meta = read_json(p)
            meta['instrument_sha256'] = 'f'*64
            p.write_bytes(encoded(meta))
        with self.assertRaises(ValueError):
            recovery.frozen(self.cohort, self.phase)
        for p, blob in original.items():
            p.write_bytes(blob)
        for field in ('build_snapshot', 'reader_model', 'scope_names', 'window_chars', 'catalog'):
            p = manifests[1]
            meta = read_json(p)
            meta[field] = 'foreign'
            p.write_bytes(encoded(meta))
            # Refresh the linked answer snapshot so cross-arm identity is the failing invariant.
            jp = manifests[3]
            jm = read_json(jp)
            jm['answer_snapshot'] = prediction_snapshot(p.parent)[2]
            jp.write_bytes(encoded(jm))
            with self.subTest(field=field), self.assertRaises(ValueError):
                recovery.frozen(self.cohort, self.phase)
            p.write_bytes(original[p])
            jp.write_bytes(original[jp])

    def test_fixed_identity_and_usable_original_grades_are_required(self):
        path = self.phase/'j-raw'/'manifest.json'
        original = path.read_bytes()
        for field, value in (('judge_model', 'other'), ('reference_revision', 'other'),
                             ('ids', []), ('answer_snapshot', {}), ('arm', 'ontology')):
            meta = json.loads(original)
            meta[field] = value
            path.write_bytes(encoded(meta))
            with self.subTest(field=field), self.assertRaises(ValueError):
                recovery.frozen(self.cohort, self.phase)
        path.write_bytes(original)
        event_path = self.phase/'j-raw'/'events.jsonl'
        event_path.write_bytes(event_path.read_bytes().replace(b'"grade":0.5', b'"grade":0.4'))
        with self.assertRaises(ValueError):
            recovery.frozen(self.cohort, self.phase)


if __name__ == '__main__':
    unittest.main()
