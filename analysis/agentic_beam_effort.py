"""Registered offline effort counts. Inputs remain private; output is aggregates only."""
import argparse
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
import statistics
import sys

from aobench import agentic_beam as runner
from aobench import agentic_beam_evidence as evidence
from aobench import compare
from aobench.artifacts import encoded, write_new
from analysis.agentic_beam_stop_packets import source_page

require = runner.require
ARMS = ('vector', 'graph')
NATURAL = {'answered', 'insufficient'}
SEARCH = {'search', 'node_search'}
DETAIL = {'expand', 'nodes_for_passage', 'links'}
# Paths in the persisted adapter result, not in receipts or invented usage fields.
# Keep parallel metadata separate: never sum duplicate usage representations.
TOKEN_PATHS = (
    ('usage', 'input_tokens'), ('usage', 'output_tokens'), ('usage', 'total_tokens'),
    ('usage', 'cached_input_tokens'), ('usage', 'cache_write_input_tokens'),
    ('usage', 'reasoning_output_tokens'),
    ('usage', 'input_token_details', 'cache_read'),
    ('usage', 'input_token_details', 'cache_creation'),
    ('usage', 'output_token_details', 'reasoning'),
    ('metadata', 'token_usage', 'prompt_tokens'),
    ('metadata', 'token_usage', 'completion_tokens'),
    ('metadata', 'token_usage', 'total_tokens'),
    ('metadata', 'token_usage', 'prompt_tokens_details', 'cached_tokens'),
    ('metadata', 'token_usage', 'completion_tokens_details', 'reasoning_tokens'),
)


def numeric(value, integer=False):
    return (type(value) is int if integer else type(value) in (int, float)) and value >= 0 and math.isfinite(value)


def distribution(values, discrete=False):
    known = [v for v in values if v is not None]
    return {'denominator': len(values), 'observed': len(known),
            'missing': len(values) - len(known),
            **({'frequencies': {str(v): n for v, n in sorted(Counter(known).items())}}
               if discrete else {}),
            'total': sum(known) if known else None,
            'mean': statistics.mean(known) if known else None,
            'median': statistics.median(known) if known else None,
            'p95': compare.quantile(known, .95) if known else None}


def at_path(value, path):
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return None, False
        value = value[key]
    return value, value is not None


def measurements(groups):
    """Recorded wrapper durations and whitelisted token fields, with missingness."""
    samples = {'decision_wrapper_seconds': []}
    samples.update({'.'.join(p): [] for p in TOKEN_PATHS})
    invalid = Counter()
    for group in groups:
        out = group.get('outcome', {})
        seconds = out.get('seconds')
        key = 'decision_wrapper_seconds'
        valid = numeric(seconds)
        samples[key].append(seconds if valid else None)
        invalid[key] += seconds is not None and not valid
        result = out.get('result', {}) if out.get('kind') == 'model_output' else {}
        for path in TOKEN_PATHS:
            key = '.'.join(path)
            value, present = at_path(result, path)
            valid = numeric(value, integer=True)
            samples[key].append(value if valid else None)
            invalid[key] += present and not valid
    return samples, invalid


def paginated_success(event):
    """Recognize a recorded successful tool response without grading its content."""
    action, response = event['action'], event.get('response')
    require(isinstance(response, dict), 'invalid tool response')
    if response.get('status') == 'invalid_operation':
        return False
    require('status' not in response and set(response) == {'items', 'page', 'next_page'} and
            isinstance(response['items'], list) and len(response['items']) <= evidence.memory.PAGE_SIZE and
            type(response['page']) is int and response['page'] == action['page'] and
            (response['next_page'] is None or
             (type(response['next_page']) is int and response['next_page'] == action['page'] + 1)),
            'invalid paginated response')
    require(all(isinstance(item, dict) and isinstance(item.get('id'), str)
                for item in response['items']), 'invalid tool items')
    return True


def assignment(episode, core, groups, row):
    """Private helper: groups/core must have passed reconcile on the same seal."""
    counts = dict.fromkeys(('attempted_decisions', 'confirmed_model_responses',
                           'outstanding_responses', 'failed_responses', 'no_successful_response',
                           'recorded_tool_attempts', 'successful_search_ops',
                           'successful_detail_ops', 'successful_read_ops',
                           'successful_typed_link_calls', 'invalid_operations',
                           'repeated_action_signatures', 'repeated_query_signatures'), 0)
    counts['attempted_decisions'] = len(groups)
    actions, queries, pages = set(), set(), set()
    consumed = 0
    for event in core:
        kind = event.get('kind')
        if kind == 'action':
            consumed += 1
            action = event['action']
        elif kind == 'failure' and event.get('status') == 'tool_error':
            consumed += 1
            action = event['attempted_action']
        elif (kind == 'failure' and event.get('status') == 'context_error'
              and consumed < len(groups)):
            # step can execute an action whose response exceeds context capacity.
            # Reconcile has bound this remaining group to this failure; recover
            # only its legal saved action, never an unpublished outcome/body.
            group = groups[consumed]
            out = group.get('outcome', {})
            result = out.get('result', {})
            if out.get('kind') != 'model_output' or result.get('finish_reason') != 'stop':
                continue
            try:
                request = runner.strict_json(group['input']['messages'][1][1])
                action = runner.parse_action(result.get('text'), request)
            except (ValueError, RecursionError):
                continue
            consumed += 1
        else:
            if kind == 'failure' and event.get('status') in ('malformed_decision', 'decision_error'):
                consumed += 1
            continue
        op = action['op']
        if op in ('answer', 'insufficient'):
            continue
        counts['recorded_tool_attempts'] += 1
        signature = encoded(action)
        counts['repeated_action_signatures'] += signature in actions
        actions.add(signature)
        if op in SEARCH:
            signature = (op, action['query'])  # Exact query, independent of pagination.
            counts['repeated_query_signatures'] += signature in queries
            queries.add(signature)
        if kind != 'action':
            continue  # An operational failure is an attempt, never a success.
        response = event.get('response', {})
        if response.get('status') == 'invalid_operation':
            counts['invalid_operations'] += 1
        elif op == 'open':
            require(source_page(event) is not None, 'missing source page')
            counts['successful_read_ops'] += 1
        elif op in SEARCH | DETAIL and paginated_success(event):
            counts['successful_search_ops' if op in SEARCH else 'successful_detail_ops'] += 1
            counts['successful_typed_link_calls'] += op == 'links' and action['relation'] is not None
        else:
            raise ValueError('unrecognized tool outcome')
    for group in groups:
        out = group.get('outcome', {})
        confirmed = out.get('kind') == 'model_output'
        counts['confirmed_model_responses'] += confirmed
        counts['outstanding_responses'] += not out
        counts['failed_responses'] += out.get('kind') == 'model_failure'
        if not confirmed:
            continue
        request = runner.strict_json(group['input']['messages'][1][1])
        require(request['episode'] == episode, 'request scope mismatch')
        for line in request['context'].split('\n'):
            if not line:
                continue
            event = runner.strict_json(line)
            require(event['episode'] == episode, 'context scope mismatch')
            item = source_page(event)
            if item is not None:
                key, _ = item
                require(key[0] == request['history'], 'source scope mismatch')
                pages.add(key)
    counts['no_successful_response'] = len(groups) - counts['confirmed_model_responses']
    counts['distinct_model_read_source_pages'] = len(pages)
    counts['distinct_model_read_source_passages'] = len({key[:2] for key in pages})
    # Context/writer/interruption can leave execution unpublished. Never turn that
    # ambiguity into an exact zero. The durable attempt lower bound stays visible.
    counts['tool_attempts'] = counts['recorded_tool_attempts'] if consumed == len(groups) else None
    samples, invalid = measurements(groups)
    return {'counts': counts, 'samples': samples, 'invalid_metadata': invalid,
            'status': row['normalized_status'], 'raw_status': row['raw_status']}


def embedding_counts(events):
    stream = [e for e in events if e['episode'] == '@embedding']
    groups = evidence.attempts(stream, '@embedding', 'embedding_input', 'embedding_output',
                               'embedding_failure', {'embedding_parse_failure'})
    seed_indexes = set()
    for event in events:
        if event.get('kind') == 'model_input':
            break
        if event.get('kind') == 'embedding_input':
            seed_indexes.add(event['index'])
    result = {}
    for name, is_seed in (('shared_seed', True), ('subsequent_unattributed', False)):
        chosen = [g for g in groups if (g['input']['index'] in seed_indexes) == is_seed]
        result[name] = {'attempts': len(chosen),
                        'successful': sum(g.get('outcome', {}).get('kind') == 'embedding_output'
                                          and 'validation' not in g for g in chosen),
                        'failed': sum(g.get('outcome', {}).get('kind') == 'embedding_failure'
                                     or 'validation' in g for g in chosen),
                        'outstanding': sum('outcome' not in g for g in chosen)}
    return result


def aggregate(meta, events, rows, questions):
    streams = defaultdict(list)
    for event in events:
        streams[event['episode']].append(event)
    records = {}
    for row in rows:
        episode = row['episode']
        key = '@decision:' + episode
        groups = evidence.attempts(streams[key], key, 'model_input', 'model_output',
                                   'model_failure', {'model_parse_failure', 'completion_rejected'})
        records[episode] = assignment(episode, streams[episode], groups, row)
    natural = [q for q in questions if all(records[q['id'] + ':' + arm]['status'] in NATURAL for arm in ARMS)]
    cohorts = {}
    for name, selected in (('assigned', questions), ('both_naturally_stopped', natural)):
        arms = {}
        for arm in ARMS:
            chosen = [records[q['id'] + ':' + arm] for q in selected]
            metrics = next(iter(records.values()))['counts']
            samples = next(iter(records.values()))['samples']
            arms[arm] = {
                'assignments': len(chosen),
                'normalized_statuses': dict(Counter(r['status'] for r in chosen)),
                'raw_statuses': dict(Counter(r['raw_status'] or 'unpublished' for r in chosen)),
                'counts': {k: distribution([r['counts'][k] for r in chosen],
                                           discrete=k in ('recorded_tool_attempts', 'attempted_decisions'))
                           for k in metrics},
                'attempt_metadata': {
                    k: {**distribution([v for r in chosen for v in r['samples'][k]]),
                        'invalid': sum(r['invalid_metadata'][k] for r in chosen)} for k in samples},
                'complete_assignment_metadata': {
                    k: distribution([sum(r['samples'][k]) if all(v is not None for v in r['samples'][k])
                                     else None for r in chosen]) for k in samples},
            }
        intervals = {}
        for metric in ('tool_attempts', 'attempted_decisions'):
            paired = [(q['history'], records[q['id'] + ':vector']['counts'][metric],
                       records[q['id'] + ':graph']['counts'][metric]) for q in selected]
            observed = [r for r in paired if r[1] is not None and r[2] is not None]
            intervals[metric] = {**compare.paired(observed), 'eligible_pairs': len(paired),
                                 'missing_pairs': len(paired) - len(observed)}
        cohorts[name] = {'pairs': len(selected), 'by_arm': arms, 'paired_graph_minus_vector': intervals}
    return {'version': 'agentic-beam-effort-v1', 'selected_pairs': len(questions),
            'assignments': len(rows), 'recorded_run_status': meta['status'],
            'cohorts': cohorts, 'embeddings_run_level': embedding_counts(events),
            'definitions': {
                'counts': 'Durable observed counts; incomplete and operational dispositions remain visible.',
                'attempted_decisions': 'Persisted model_input records; context failures before an input are not model invocation attempts.',
                'tool_attempts': 'Published nonterminal actions plus proven tool_error and parsed context_error attempts; null when execution remains unknown. Unpublished outcomes are never successes.',
                'source_reads': 'Distinct successful open pages in verified inputs with confirmed model_output, including malformed completions.',
                'typed_links': 'Successful links calls with non-null relation; not number of returned links.',
                'repeats': 'Extra exact nonterminal action occurrences; query repeats compare op and literal query ignoring page.',
                'seconds': 'Measured decision-wrapper time through invocation, including input persistence; not end-to-end time or physical energy.',
                'tokens': 'Whitelisted saved result fields; parallel representations are separate, not added or inferred.',
                'metadata_denominators': 'Attempt metadata includes every recorded decision input; assignment totals require all attempt values observed. Zero-attempt assignments have an empty-sum total.',
                'paired': 'Question-weighted graph minus vector, whole-history bootstrap via aobench.compare.paired with its fixed seed and weights.',
                'embeddings': 'Shared pre-decision seed prefix counted once; later attempts not attributed to episodes.',
                'scope': 'Effort only; no grading, source adjudication, attribution or efficiency claim.'}}


def measure(run, verified_ledger, ledger_sha, output):
    require(sys.version_info[:2] == (3, 12) and sys.getrecursionlimit() == 1000,
            'Python 3.12 with default recursion limit required')
    target = Path(output).absolute()
    require(not os.path.lexists(target), 'destination exists')
    for source in (run, verified_ledger):
        a, b = target.resolve(), Path(source).resolve()
        require(not a.is_relative_to(b) and not b.is_relative_to(a), 'overlapping destination')
    ledger_raw = runner.read_regular(verified_ledger)
    require(runner.sha(ledger_raw) == runner.digest_value(ledger_sha), 'ledger digest mismatch')
    ledger = runner.strict_json(ledger_raw)
    with evidence.sealed_source(run) as (_, meta, events, receipts, seal, unchanged):
        rows, _ = evidence.reconcile(meta, events, receipts)
        require(meta['binding']['mode'] == 'benchmark' and meta['status'] in
                ('complete', 'complete_with_operational_failures'), 'complete benchmark required')
        content_sha = runner.sha(encoded(seal))
        expected = {'version': 'agentic-beam-grading-handoff-v1', 'files_sha256': seal,
                    'evidence_sha256': content_sha, 'rows': rows}
        require(ledger == expected and ledger_raw == encoded(expected), 'verified handoff mismatch')
        selection_path = Path(evidence.__file__).resolve().parents[1] / 'research/agentic-beam-cohort.json'
        selection_raw = runner.read_regular(selection_path)
        require(runner.sha(selection_raw) == runner.SELECTION_SHA, 'selection mismatch')
        questions = runner.strict_json(selection_raw)['questions']
        schedule = [q['id'] + ':' + arm for q in questions for arm in ARMS]
        require(len(questions) == 200 and len(rows) == 400 and
                [r['episode'] for r in rows] == meta['binding']['schedule'] == schedule,
                'registered cohort required')
        report = aggregate(meta, events, rows, questions)
        report.update(evidence_sha256=content_sha, files_sha256=seal,
                      ledger_sha256=ledger_sha, selection_sha256=runner.SELECTION_SHA)
        unchanged()
        require(runner.read_regular(verified_ledger) == ledger_raw and
                runner.read_regular(selection_path) == selection_raw, 'input changed')
    # The context exit performs the final source check. Publish only after it
    # succeeds, using this validated in-memory snapshot without reopening inputs.
    write_new(target, report)
    return {'status': 'complete', 'selected_pairs': 200, 'assignments': 400,
            'output_sha256': runner.sha(encoded(report)), 'evidence_sha256': content_sha}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run', 'verified-ledger', 'ledger-sha', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    try:
        result = measure(args.run, args.verified_ledger, args.ledger_sha, args.output)
    except Exception as exc:
        print(json.dumps({'status': 'rejected', 'error': type(exc).__name__}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
