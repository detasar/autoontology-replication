"""Fictional offline streams; no model, network, graph inventory or private run."""
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis import agentic_beam_effort as effort
from aobench import agentic_beam as beam
from aobench import agentic_beam_evidence as evidence
from aobench.artifacts import encoded
import test_agentic_beam_evidence as fixtures


EPISODE = 'private-question:vector'
HISTORY = 'private-history'


def action(op='open', **fields):
    return {'history': HISTORY, 'op': op, **fields}


def event(value, response):
    return {'episode': EPISODE, 'history': HISTORY, 'arm': 'vector', 'index': 1,
            'kind': 'action', 'action': value, 'response': response}


def opened(page=0):
    text = 'private-source\u2028text' if page else 'x' * 1000
    return event(action(passage_id='private-passage', page=page), {
        'passage': {'id': 'private-passage', 'history': HISTORY, 'role': 'user',
                    'timestamp': 'private-time', 'text': text},
        'page': page, 'start': page * 1000, 'end': page * 1000 + len(text),
        'total_chars': 1000 + len('private-source\u2028text'),
        'next_page': 1 if page == 0 else None})


def group(context=(), outcome='model_output', result=None, seconds=1.5):
    request = {'episode': EPISODE, 'history': HISTORY,
               'actions': {op: ['history', 'op', *fields] for op, fields in
                           {**evidence.memory._COMMON, **evidence.memory._VECTOR}.items()},
               'context': ''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in context),
               'seen_passages': ['private-unopened'], 'opened_pages': {'private-unopened': [0]}}
    value = {'input': {'messages': [['system', 'private-prompt'], ['human', encoded(request).decode()]]}}
    if outcome is not None:
        value['outcome'] = {'kind': outcome, 'seconds': seconds,
                            'result': result if result is not None else {'usage': None}}
    return value


def measured(core=(), groups=(), status='answered'):
    return effort.assignment(EPISODE, core, groups, {'normalized_status': status, 'raw_status': status})


class EffortTests(unittest.TestCase):
    def test_only_confirmed_successful_source_inputs_count(self):
        first, second = opened(), opened(1)
        graph = event(action('node_search', query='private-query', page=0),
                      {'items': [{'id': 'private-node', 'text': 'private-label'}], 'page': 0, 'next_page': None})
        seed = {'episode': EPISODE, 'kind': 'seed', 'passages': [{'id': 'private-candidate'}]}
        failed = event(action(passage_id='private-other', page=0), {'status': 'invalid_operation'})
        result = measured(groups=[group([seed, graph, failed]), group([first]),
                                  group([first, second]), group([second]),
                                  group([opened()], outcome='model_failure'), group([opened()], outcome=None)])
        self.assertEqual(result['counts']['distinct_model_read_source_pages'], 2)
        self.assertEqual(result['counts']['distinct_model_read_source_passages'], 1)
        self.assertEqual(result['counts']['confirmed_model_responses'], 4)
        self.assertEqual(result['counts']['no_successful_response'], 2)
        self.assertEqual(result['counts']['failed_responses'], 1)
        self.assertEqual(result['counts']['outstanding_responses'], 1)
        self.assertNotIn('private-', encoded(result).decode())

    def test_open_without_later_successful_response_is_not_read(self):
        for groups in ([], [group([opened()], outcome=None)], [group([opened()], outcome='model_failure')]):
            result = measured(core=[opened()], groups=groups)
            self.assertEqual(result['counts']['successful_read_ops'], 1)
            self.assertEqual(result['counts']['distinct_model_read_source_pages'], 0)

    def test_confirmed_malformed_completion_still_read(self):
        result = measured(groups=[group([opened()], result={'text': 'malformed private answer'})], status='malformed_decision')
        self.assertEqual(result['counts']['distinct_model_read_source_pages'], 1)

    def test_malformed_page_and_foreign_context_rejected(self):
        bad = opened()
        bad['response']['end'] = 99
        foreign = opened()
        foreign['episode'] = 'foreign-private'
        for value in (bad, foreign):
            with self.assertRaises(ValueError):
                measured(groups=[group([value])])

    def test_tool_attempts_repeats_invalid_and_terminal_exclusion(self):
        search = event(action('search', query='exact private query', page=0),
                       {'items': [], 'page': 0, 'next_page': None})
        next_page = event(action('search', query='exact private query', page=1),
                          {'items': [], 'page': 1, 'next_page': None})
        invalid = event(action(passage_id='unseen', page=0), {'status': 'invalid_operation'})
        stop = event(action('insufficient', text='private stop'), {'status': 'insufficient'})
        core = [search, deepcopy(search), next_page, opened(), invalid, stop]
        result = measured(core, [group()] * 6, status='insufficient')['counts']
        self.assertEqual(result['attempted_decisions'], 6)
        self.assertEqual(result['tool_attempts'], 5)
        self.assertEqual(result['successful_search_ops'], 3)
        self.assertEqual(result['repeated_action_signatures'], 1)
        self.assertEqual(result['repeated_query_signatures'], 2)
        self.assertEqual(result['invalid_operations'], 1)

    def test_tool_operational_failure_is_not_success(self):
        failure = {'kind': 'failure', 'status': 'tool_error',
                   'attempted_action': action('search', query='private', page=0)}
        result = measured([failure], [group()], status='tool_error')
        self.assertEqual(result['counts']['tool_attempts'], 1)
        self.assertEqual(result['counts']['successful_search_ops'], 0)
        self.assertEqual(result['status'], 'tool_error')
        unknown = measured([{'kind': 'failure', 'status': 'context_error'}], [group()], status='context_error')
        self.assertIsNone(unknown['counts']['tool_attempts'])
        self.assertEqual(unknown['counts']['recorded_tool_attempts'], 0)

    def test_detail_and_typed_link_calls_count_calls_even_if_empty(self):
        core = []
        for relation in (None, 'private-relation'):
            core.append(event(action('links', node_id='private-node', direction='out', relation=relation, page=0),
                              {'items': [], 'page': 0, 'next_page': None}))
        core.append(event(action('nodes_for_passage', passage_id='private-passage', page=0),
                          {'items': [], 'page': 0, 'next_page': None}))
        value = measured(core, [group()] * 3)['counts']
        self.assertEqual(value['successful_detail_ops'], 3)
        self.assertEqual(value['successful_typed_link_calls'], 1)
        bad = deepcopy(core[0])
        bad['response'] = {'merely_logged': True}
        with self.assertRaises(ValueError):
            measured([bad], [group()])

    def test_context_failure_after_parsed_nonterminal_counts_attempt_and_repeats(self):
        search = event(action('search', query='private exact query', page=0),
                       {'items': [], 'page': 0, 'next_page': None})
        saved = group([opened()], result={'text': encoded(search['action']).decode(),
                                         'finish_reason': 'stop'})
        request = beam.strict_json(saved['input']['messages'][1][1])
        self.assertEqual(beam.parse_action(saved['outcome']['result']['text'], request), search['action'])
        counts = measured([search, {'kind': 'failure', 'status': 'context_error'}],
                          [group(), saved], status='context_error')['counts']
        self.assertEqual(counts['tool_attempts'], 2)
        self.assertEqual(counts['recorded_tool_attempts'], 2)
        self.assertEqual(counts['repeated_action_signatures'], 1)
        self.assertEqual(counts['repeated_query_signatures'], 1)
        self.assertEqual(counts['successful_search_ops'], 1)
        self.assertEqual(counts['successful_read_ops'], 0)
        self.assertEqual(counts['distinct_model_read_source_pages'], 1)
        # A parsed open with no durable response is an attempt, never a source read.
        saved = group(result={'text': encoded(action(passage_id='private-passage', page=0)).decode(),
                              'finish_reason': 'stop'})
        counts = measured([{'kind': 'failure', 'status': 'context_error'}], [saved],
                          status='context_error')['counts']
        self.assertEqual((counts['tool_attempts'], counts['successful_read_ops'],
                          counts['distinct_model_read_source_pages']), (1, 0, 0))

    def test_context_failure_preserves_unknown_and_excludes_terminal_or_seed(self):
        failure = {'kind': 'failure', 'status': 'context_error'}
        for saved in (group(outcome=None), group(outcome='model_failure'),
                      group(result={'finish_reason': 'stop', 'text': 'malformed'}),
                      group(result={'finish_reason': 'length', 'text': encoded(action('search', query='q', page=0)).decode()}),
                      group(result={'finish_reason': 'stop', 'text': encoded(action('search', query='q')).decode()})):
            with self.subTest(saved=saved):
                counts = measured([failure], [saved], status='context_error')['counts']
                self.assertIsNone(counts['tool_attempts'])
                self.assertEqual(counts['recorded_tool_attempts'], 0)
        for terminal in (action('insufficient', text='private stop'),
                         action('answer', text='private answer', citations=[])):
            saved = group(result={'finish_reason': 'stop', 'text': encoded(terminal).decode()})
            counts = measured([failure], [saved], status='context_error')['counts']
            self.assertEqual((counts['tool_attempts'], counts['recorded_tool_attempts']), (0, 0))
        counts = measured([failure], [], status='context_error')['counts']
        self.assertEqual((counts['tool_attempts'], counts['attempted_decisions']), (0, 0))

    def test_latent_token_metadata_and_missingness_without_inference(self):
        result = {'usage': {'input_tokens': 10, 'output_tokens': None, 'total_tokens': True,
                            'input_token_details': {'cache_read': 3},
                            'output_token_details': {'reasoning': 4}},
                  'metadata': {'token_usage': {'prompt_tokens': 10, 'completion_tokens': 5,
                                               'completion_tokens_details': {'reasoning_tokens': 4}},
                               'private-label': 'never public'}}
        samples, invalid = effort.measurements([group(result=result), group(outcome='model_failure', seconds=None),
                                               group(outcome=None), group(seconds=-1)])
        self.assertEqual(samples['usage.input_tokens'], [10, None, None, None])
        self.assertEqual(samples['usage.output_tokens'], [None] * 4)
        self.assertEqual(samples['usage.total_tokens'], [None] * 4)
        self.assertEqual(samples['metadata.token_usage.completion_tokens'], [5, None, None, None])
        self.assertEqual(invalid['usage.total_tokens'], 1)
        self.assertEqual(invalid['decision_wrapper_seconds'], 1)
        stats = effort.distribution(samples['usage.input_tokens'])
        self.assertEqual((stats['denominator'], stats['observed'], stats['missing'], stats['total']), (4, 1, 3, 10))
        self.assertIsNone(effort.distribution([None])['total'])

    def test_codex_flat_usage_is_separate_and_missing_is_unknown(self):
        result = {'usage': {'input_tokens': 100, 'cached_input_tokens': 30,
                            'cache_write_input_tokens': 5, 'output_tokens': 20,
                            'reasoning_output_tokens': 7}}
        samples, invalid = effort.measurements([group(result=result), group(),
                                               group(outcome='model_failure')])
        for field, value in result['usage'].items():
            self.assertEqual(samples['usage.' + field], [value, None, None])
            self.assertEqual(effort.distribution(samples['usage.' + field])['total'], value)
        self.assertEqual(samples['usage.total_tokens'], [None] * 3)
        self.assertEqual(samples['usage.input_token_details.cache_read'], [None] * 3)
        self.assertFalse(any(invalid.values()))

    def test_discrete_frequencies_preserve_observed_and_missing_denominators(self):
        stats = effort.distribution([0, 2, None, 2, 7], discrete=True)
        self.assertEqual(stats['frequencies'], {'0': 1, '2': 2, '7': 1})
        self.assertEqual((stats['denominator'], stats['observed'], stats['missing']), (5, 4, 1))
        self.assertEqual(effort.distribution([None], discrete=True)['frequencies'], {})
        self.assertIsNone(effort.distribution([None], discrete=True)['mean'])

    def test_shared_seed_prefix_not_duplicated_and_later_embeddings_unattributed(self):
        events = []
        for index, outcome in ((0, 'embedding_output'), (3, 'embedding_failure')):
            events.extend([{'episode': '@embedding', 'index': index, 'kind': 'embedding_input'},
                           {'episode': '@embedding', 'index': index + 1, 'kind': outcome}])
        events.append({'episode': '@decision:private', 'index': 0, 'kind': 'model_input'})
        events.extend([{'episode': '@embedding', 'index': 6, 'kind': 'embedding_input'},
                       {'episode': '@embedding', 'index': 7, 'kind': 'embedding_output'},
                       {'episode': '@embedding', 'index': 8, 'kind': 'embedding_parse_failure'},
                       {'episode': '@embedding', 'index': 9, 'kind': 'embedding_input'}])
        result = effort.embedding_counts(events)
        self.assertEqual(result['shared_seed'], {'attempts': 2, 'successful': 1, 'failed': 1, 'outstanding': 0})
        self.assertEqual(result['subsequent_unattributed'], {'attempts': 2, 'successful': 0, 'failed': 1, 'outstanding': 1})

    def test_aggregate_keeps_blind_status_coverage_and_natural_pairs(self):
        questions = [{'id': 'private-q0', 'history': HISTORY}, {'id': 'private-q1', 'history': HISTORY}]
        rows = [{'episode': q['id'] + ':' + arm, 'normalized_status': status, 'raw_status': status}
                for q, statuses in zip(questions, [('answered', 'insufficient'), ('tool_error', 'never_attempted')])
                for arm, status in zip(effort.ARMS, statuses)]
        report = effort.aggregate({'status': 'complete_with_operational_failures'}, [], rows, questions)
        assigned, natural = (report['cohorts'][k] for k in ('assigned', 'both_naturally_stopped'))
        self.assertEqual((assigned['pairs'], natural['pairs']), (2, 1))
        self.assertEqual(assigned['by_arm']['vector']['normalized_statuses'], {'answered': 1, 'tool_error': 1})
        interval = assigned['paired_graph_minus_vector']['attempted_decisions']
        self.assertEqual(interval, {**effort.compare.paired([(HISTORY, 0, 0)] * 2), 'eligible_pairs': 2, 'missing_pairs': 0})
        self.assertNotIn('private-', encoded(report).decode())
        for cohort, n in ((assigned, 2), (natural, 1)):
            for arm in effort.ARMS:
                for metric in ('recorded_tool_attempts', 'attempted_decisions'):
                    stats = cohort['by_arm'][arm]['counts'][metric]
                    self.assertEqual(stats['frequencies'], {'0': n})
                    self.assertEqual((stats['denominator'], stats['observed'], stats['missing']), (n, n, 0))


class SealedEffortTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.EvidenceTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.output = self.fixture.root / 'public-effort.json'

    def test_real_verifier_and_ledger_pin_gate(self):
        self.fixture.fixture(search=True)
        evidence.verify(self.fixture.output, self.fixture.ledger)
        ledger_raw = self.fixture.ledger.read_bytes()
        before = {p.name: p.read_bytes() for p in self.fixture.output.iterdir()}
        with self.assertRaisesRegex(ValueError, 'ledger digest mismatch'):
            effort.measure(self.fixture.output, self.fixture.ledger, '0' * 64, self.output)
        with self.assertRaisesRegex(ValueError, 'complete benchmark required'):
            effort.measure(self.fixture.output, self.fixture.ledger, beam.sha(ledger_raw), self.output)
        self.assertFalse(self.output.exists())
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.fixture.output.iterdir()})
        self.assertEqual(ledger_raw, self.fixture.ledger.read_bytes())

    def qualify(self):
        """Full fictional journal, actual reconcile; only registration is fictional."""
        self.fixture.fixture(embedding_modes=('ok',) * 200)
        evidence.verify(self.fixture.output, self.fixture.ledger)
        questions = [{'id': f'q{i}', 'history': 'h'} for i in range(200)]
        selection = encoded({'questions': questions})
        original_read, original_reconcile = beam.read_regular, evidence.reconcile

        def read(path):
            return selection if Path(path).name == 'agentic-beam-cohort.json' else original_read(path)

        def reconcile(meta, *args):
            result = original_reconcile(meta, *args)
            meta['binding']['mode'] = 'benchmark'
            return result

        self.enterContext(patch.object(beam, 'read_regular', side_effect=read))
        self.enterContext(patch.object(beam, 'SELECTION_SHA', beam.sha(selection)))
        self.enterContext(patch.object(evidence, 'reconcile', side_effect=reconcile))
        return beam.sha(self.fixture.ledger.read_bytes())

    def test_fictional_complete_report_preserves_sources_and_immutable_destination(self):
        ledger_sha = self.qualify()
        before = {p.name: p.read_bytes() for p in self.fixture.output.iterdir()}
        with patch('socket.socket', side_effect=AssertionError('offline')):
            result = effort.measure(self.fixture.output, self.fixture.ledger, ledger_sha, self.output)
        raw = self.output.read_bytes()
        self.assertEqual(result['output_sha256'], beam.sha(raw))
        report = beam.strict_json(raw)
        self.assertEqual((report['selected_pairs'], report['assignments']), (200, 400))
        self.assertEqual(report['embeddings_run_level']['shared_seed']['attempts'], 200)
        self.assertEqual(report['cohorts']['assigned']['by_arm']['vector']['counts']['tool_attempts']['total'], 0)
        self.assertNotIn('fictional', raw.decode())
        for secret in ('submitted answer', 'abstention', '"q0', '"h"', 'messages', 'citations'):
            self.assertNotIn(secret, raw.decode())
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.fixture.output.iterdir()})
        with self.assertRaises(ValueError):
            effort.measure(self.fixture.output, self.fixture.ledger, ledger_sha, self.output)
        self.assertEqual(raw, self.output.read_bytes())

    def test_exact_ledger_content_and_external_evidence_pins(self):
        ledger_sha = self.qualify()
        original = self.fixture.ledger.read_bytes()
        ledger = beam.strict_json(original)
        for key, value in (('rows', []), ('evidence_sha256', '0' * 64), ('files_sha256', {})):
            changed = {**ledger, key: value}
            self.fixture.ledger.write_bytes(encoded(changed))
            with self.assertRaisesRegex(ValueError, 'verified handoff mismatch'):
                effort.measure(self.fixture.output, self.fixture.ledger,
                               beam.sha(self.fixture.ledger.read_bytes()), self.output)
            self.assertFalse(self.output.exists())
        # Even semantically equal JSON is not the exact verifier-produced ledger.
        self.fixture.ledger.write_bytes(original + b'\n')
        with self.assertRaisesRegex(ValueError, 'verified handoff mismatch'):
            effort.measure(self.fixture.output, self.fixture.ledger,
                           beam.sha(self.fixture.ledger.read_bytes()), self.output)
        self.fixture.ledger.write_bytes(original)
        self.assertEqual(beam.sha(original), ledger_sha)

    def test_source_mutation_prevents_publication_and_errors_are_private(self):
        ledger_sha = self.qualify()
        original = effort.aggregate
        def mutate(*args):
            result = original(*args)
            with (self.fixture.output / 'receipts.jsonl').open('ab') as stream:
                stream.write(b'\n')
            return result
        with patch.object(effort, 'aggregate', side_effect=mutate), redirect_stdout(io.StringIO()) as out:
            code = effort.main(['--run', str(self.fixture.output), '--verified-ledger', str(self.fixture.ledger),
                                '--ledger-sha', ledger_sha, '--output', str(self.output)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()), {'status': 'rejected', 'error': 'ValueError'})
        self.assertFalse(self.output.exists())

    def test_source_change_at_final_seal_exit_leaves_no_destination(self):
        ledger_sha = self.qualify()
        original = evidence.sealed_source

        @contextmanager
        def changed_at_exit(run):
            with original(run) as snapshot:
                yield snapshot
                # All explicit unchanged() calls have passed. The real context
                # exit must still reject this change before publication.
                self.assertFalse(self.output.exists())
                with (self.fixture.output / 'receipts.jsonl').open('ab') as stream:
                    stream.write(b'\n')

        with patch.object(evidence, 'sealed_source', changed_at_exit):
            with self.assertRaisesRegex(ValueError, 'source changed'):
                effort.measure(self.fixture.output, self.fixture.ledger, ledger_sha, self.output)
        self.assertFalse(self.output.exists())

    def test_disjoint_output_and_python_pin(self):
        with patch.object(effort.sys, 'version_info', (3, 13)):
            with self.assertRaises(ValueError):
                effort.measure('unused', 'unused', '0' * 64, self.output)
        self.fixture.fixture()
        evidence.verify(self.fixture.output, self.fixture.ledger)
        digest = beam.sha(self.fixture.ledger.read_bytes())
        for target in (self.fixture.output / 'effort.json', self.fixture.ledger):
            with self.assertRaises(ValueError):
                effort.measure(self.fixture.output, self.fixture.ledger, digest, target)


if __name__ == '__main__':
    unittest.main()
