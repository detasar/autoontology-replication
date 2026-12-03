"""Create-only, numeric public evidence from frozen native memory journals."""
import argparse
import hashlib
from collections import Counter
import math
from pathlib import Path
import re
from statistics import median

from aobench.artifacts import digest, read_json, unique, write_new
from aobench.compare import compare
from aobench.memory_data import ABILITIES
from aobench.memory_judge import AMA_REV, EVAL_REV
from aobench.scoring import prediction_snapshot

FAILURES = {'parse_error', 'deadline', 'transport_error', 'infrastructure_error'}
COLLECTIONS = ('conversation', 'conversation_semantic', '1hop_pathes')


def require(condition):
    if not condition:
        raise ValueError('invalid frozen evidence')


def integer(value):
    require(type(value) is int and value >= 0)
    return value


def number(value, upper=None):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0)
    require(upper is None or value <= upper)
    return value


def distribution(values):
    values = sorted(values)
    return {'n': len(values), 'p50': median(values) if values else None,
            'p95_nearest_rank': values[math.ceil(.95 * len(values))-1] if values else None}


def score_mean(rows):
    observed = [r['score'] for r in rows if r['score'] is not None]
    return {'assigned': len(rows), 'observed': len(observed),
            'assigned_mean_failures_zero': sum(observed)/len(rows) if rows else None,
            'observed_mean': sum(observed)/len(observed) if observed else None}


def snapshot(root, operation, cohort_hash, dataset, ids=None):
    meta, events, hashes = prediction_snapshot(root)
    require(meta.get('operation') == operation and meta.get('cohort_sha256') == cohort_hash
            and meta.get('dataset') == dataset)
    require(isinstance(meta.get('ids'), list) and len(set(meta['ids'])) == len(meta['ids']))
    if ids is not None:
        require(meta['ids'] == ids)
    allowed = FAILURES | {'ok'} | ({'started'} if operation == 'answer' else set())
    require(all(r['status'] in allowed for r in events.values()))
    # Only frozen answer attempts may remain unresolved. Builds and judges
    # must be terminal; the snapshot helper still enforces transitions/locks.
    for row in events.values():
        if row['status'] != 'started':
            number(row['seconds'])
    return meta, events, hashes


def retrieval(row, arm):
    raw = row['retrieval']
    fields = ('context_chars', 'budget_chars', 'original_turns', 'graph_only_hits',
              'graph_selected', 'raw_vector_hits', 'graph_hits')
    result = {k: integer(raw[k]) for k in fields}
    require(result['context_chars'] <= result['budget_chars'] == 16000)
    require(result['graph_only_hits'] <= result['graph_selected'] <= 6)
    require(result['graph_selected'] <= result['original_turns'] <= 12)
    require(result['raw_vector_hits'] > 0)
    require(result['graph_selected'] <= result['graph_hits'])
    require(type(raw['vector_fallback']) is bool and raw['vector_fallback'] == (result['graph_hits'] == 0))
    if arm == 'raw':
        require(result['graph_hits'] == result['graph_selected'] == result['graph_only_hits'] == 0)
    result['vector_fallback'] = raw['vector_fallback']
    return result


def privacy_exclusions(meta, proof, cohort_hash):
    scopes, ids = meta['scopes'], meta['ids']
    require(proof['manifest_sha256'] == cohort_hash)
    require(proof['assigned_questions'] == len(ids) and proof['history_count'] == len(scopes))
    excluded = proof['quarantined_fields_by_history']
    require(isinstance(excluded, dict) and set(excluded) <= set(scopes))
    require(all(integer(v) > 0 for v in excluded.values()))
    if meta['dataset'] == 'beam' and (len(scopes) == 20 or len(ids) == 400):
        require(len(scopes) == 20 and len(ids) == 400)
        require(set(excluded) == {'beam-0001', 'beam-0002', 'beam-0003', 'beam-0019'})
        require(Counter(k.rsplit(':q', 1)[0] for k in ids) == Counter({s: 20 for s in scopes}))
    if 'mask_counts' in meta:
        require(proof.get('mask_counts') == meta['mask_counts'])
        require(sum(excluded.values()) == integer(meta['mask_counts'].get('quarantined_fields', 0)))
    return excluded


def judge_reference(manifest, dataset):
    revision = manifest['reference_revision']
    sha = manifest['reference_sha256']
    require(revision == (EVAL_REV if dataset == 'beam' else AMA_REV))
    require(sha is None if dataset == 'beam' else
            isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{64}', sha) is not None)
    return revision, sha


def report(cohort, phase_run, privacy_proof):
    cohort, root, proof_path = Path(cohort), Path(phase_run), Path(privacy_proof)
    meta = read_json(cohort/'cohort.json')
    cohort_hash = digest(cohort/'cohort.json')
    dataset = meta['dataset']
    require(dataset in {'beam', 'ama'})
    scopes, ids = meta['scopes'], meta['ids']
    require(isinstance(scopes, list) and scopes and len(set(scopes)) == len(scopes))
    require(all(isinstance(s, str) and re.fullmatch(dataset+r'-\d{4}', s) for s in scopes))
    require(isinstance(ids, list) and ids and len(set(ids)) == len(ids))
    require(all(isinstance(k, str) and re.fullmatch(dataset+r'-\d{4}:q\d{2,}', k)
                and k.rsplit(':q', 1)[0] in scopes for k in ids))
    assignment = [{'id': k, 'cluster': k.rsplit(':q', 1)[0]} for k in ids]
    require({r['cluster'] for r in assignment} == set(scopes))
    proof_hash = digest(proof_path)
    proof = read_json(proof_path)[dataset]
    excluded = privacy_exclusions(meta, proof, cohort_hash)
    bm, builds, build_hash = snapshot(root/'build', 'build', cohort_hash, dataset, scopes)
    require(set(builds) == set(scopes) and all(r['status'] == 'ok' for r in builds.values()))
    require(bm.get('arm') is None)
    require(bm.get('scope_names') == {s: 'aobench_m_' + hashlib.sha256((cohort_hash+':'+s).encode()).hexdigest()[:24] for s in scopes})
    accepted = read_json(root/'build'/'accepted.json')
    require(accepted['manifest_sha256'] == build_hash['run_manifest_sha256'])
    build_rows = {}
    for scope in scopes:
        coverage = builds[scope]['coverage']
        build_rows[scope] = {k: integer(coverage[k]) for k in ('physical_turns', 'nodes', 'edges')}
        build_rows[scope]['embeddings'] = {k: integer(coverage['embeddings'][k]) for k in COLLECTIONS}
    totals = {k: sum(r[k] for r in build_rows.values()) for k in ('physical_turns', 'nodes', 'edges')}
    totals['embeddings'] = {k: sum(r['embeddings'][k] for r in build_rows.values()) for k in COLLECTIONS}
    arms, outcomes, snapshots, categories = {}, [], [], None
    file_hashes = {proof_path: proof_hash}
    atom_assignment = judge_model = reference_provenance = None
    for arm in ('raw', 'ontology'):
        am, answers, answer_hash = snapshot(root/('a-'+arm), 'answer', cohort_hash, dataset, ids)
        require(am.get('arm') == arm and am.get('build_snapshot') == build_hash)
        for field in ('instrument_sha256', 'catalog', 'scope_names', 'reader_model', 'embedding_digest', 'known_cap', 'window_chars'):
            require(field in am and am[field] == bm[field])
        answer_accepted = read_json(root/('a-'+arm)/'accepted.json')
        require(answer_accepted['physical_catalog'] == accepted['physical_catalog']
                and answer_accepted['manifest_sha256'] == answer_hash['run_manifest_sha256'])
        jm, atoms, judge_hash = snapshot(root/('j-'+arm), 'judge', cohort_hash, dataset)
        require(jm.get('answer_snapshot') == answer_hash and set(atoms) == set(jm['ids']))
        require(jm.get('instrument_sha256') == bm['instrument_sha256'])
        provenance = judge_reference(jm, dataset)
        if reference_provenance is None:
            reference_provenance = provenance
        require(provenance == reference_provenance)
        outcome_path = root/('j-'+arm)/'outcomes.json'
        file_hashes[outcome_path] = digest(outcome_path)
        scored = read_json(outcome_path)
        summary, items = scored['summary'], unique(scored['items'])
        require(list(items) == ids and summary['ids'] == ids and summary['planned'] == len(ids))
        require(summary['arm'] == arm and summary['dataset'] == dataset and summary['cohort_sha256'] == cohort_hash)
        require(all(summary.get(k) == v for k, v in answer_hash.items()))
        require(summary['judge_model'] == jm['judge_model'])
        require(summary['metric'] == ('BEAM_atomic_credit' if dataset == 'beam' else 'AMA_binary_authors_criteria_OpenAI_alternative'))
        expected_atoms, arm_categories = [], []
        atom_credit, atom_statuses = Counter(), Counter()
        for key in ids:
            item = items[key]
            require(item['cluster'] == key.rsplit(':q', 1)[0])
            require(type(item['category']) is str and
                    item['category'] in (ABILITIES if dataset == 'beam' else ('A', 'B', 'C', 'D')))
            arm_categories.append(item['category'])
            n = integer(item['rubric_count']); require(n > 0 and (dataset == 'beam' or n == 1))
            keys = [f'{key}:n{i:03d}' for i in range(n)]
            expected_atoms.extend(keys)
            require(all(k in atoms for k in keys))
            grades, statuses = [], Counter()
            for k in keys:
                atom = atoms[k]
                grade = atom.get('grade')
                if grade is not None:
                    number(grade, 1)
                    require(grade in ({0, .5, 1} if dataset == 'beam' else {0, 1}) and atom['status'] == 'ok')
                    require(key in answers and answers[key]['status'] == 'ok'
                            and isinstance(answers[key].get('answer'), str) and bool(answers[key]['answer'].strip()))
                    grades.append(grade); atom_credit[str(float(grade))] += 1
                statuses[atom['status'] if grade is not None or atom['status'] != 'ok' else 'missing_generation'] += 1
            atom_statuses.update(statuses)
            expected_score = sum(grades)/n if len(grades) == n else None
            require(item['score'] == expected_score)
            require(item['status'] == ('graded' if expected_score is not None else 'missing_grade'))
            require(item['atom_statuses'] == dict(statuses))
            if item.get('lexical_f1') is not None:
                number(item['lexical_f1'], 1); require(dataset == 'ama' and answers.get(key, {}).get('status') == 'ok')
        require(jm['ids'] == expected_atoms)
        if atom_assignment is None:
            atom_assignment, judge_model = expected_atoms, jm['judge_model']
        require(expected_atoms == atom_assignment and jm['judge_model'] == judge_model)
        if categories is None:
            categories = arm_categories
        require(categories == arm_categories)
        success = [r for r in answers.values() if r['status'] == 'ok']
        stats = [retrieval(r, arm) for r in success]
        counts = Counter(r['status'] for r in answers.values())
        judged = sum(r['score'] is not None for r in items.values())
        require(summary['judged'] == judged and summary['attempted'] == len(answers)
                and summary['missed'] == len(ids)-judged)
        # The runner's generated count also requires nonempty answer text; do not export it.
        generated = sum(isinstance(r.get('answer'), str) and bool(r['answer'].strip()) for r in success)
        require(summary['generated'] == generated)
        require(summary['status'] == ('COMPLETE' if judged == len(ids) else 'PARTIAL'))
        labels = sorted(set(categories))
        n = len(stats)
        arms[arm] = {
            'planned': len(ids), 'attempted': len(answers), 'generated': generated,
            'generation_failed': sum(counts[s] for s in FAILURES), 'empty_successful_answers': len(success)-generated,
            'generation_unknown_unresolved': counts['started'],
            'unattempted': len(ids)-len(answers),
            'judged': judged, 'missing_judgments': len(ids)-judged,
            'judging': {'assigned_atoms': len(expected_atoms), 'attempted_atoms': len(atoms),
                        'failed_atoms': sum(atom_statuses[s] for s in FAILURES),
                        'graded_atoms': atom_statuses['ok'],
                        'missing_generation_atoms': atom_statuses['missing_generation'],
                        'statuses': dict(sorted(atom_statuses.items()))},
            'scores': score_mean(list(items.values())),
            'per_history': {s: score_mean([r for r in items.values() if r['cluster'] == s]) for s in scopes},
            'per_ability': {c: score_mean([r for r in items.values() if r['category'] == c]) for c in labels},
            'successful_query_seconds': distribution([number(r['seconds']) for r in success]),
            'retrieval': {'successful_items': n, 'context_chars': distribution([r['context_chars'] for r in stats]),
                          'graph_selected_items': sum(r['graph_selected'] > 0 for r in stats),
                          'graph_only_items': sum(r['graph_only_hits'] > 0 for r in stats),
                          'graph_selected_item_rate': sum(r['graph_selected'] > 0 for r in stats)/n if n else None,
                          'graph_only_item_rate': sum(r['graph_only_hits'] > 0 for r in stats)/n if n else None,
                          'graph_empty_vector_fallback_items': sum(r['vector_fallback'] for r in stats) if arm == 'ontology' else None,
                          'graph_empty_vector_fallback_rate': sum(r['vector_fallback'] for r in stats)/n if n and arm == 'ontology' else None}}
        if dataset == 'beam':
            arms[arm]['atomic_credit_distribution'] = dict(sorted(atom_credit.items()))
        else:
            f1 = [r['lexical_f1'] for r in items.values() if r.get('lexical_f1') is not None]
            if f1:
                arms[arm]['supplementary_lexical_f1'] = {'n': len(f1), 'mean': sum(f1)/len(f1)}
        outcomes.append(scored)
        snapshots.append((root/('a-'+arm), answer_hash))
        snapshots.append((root/('j-'+arm), judge_hash))
    calculated = compare(*outcomes, assignment)
    file_hashes[root/'paired.json'] = digest(root/'paired.json')
    require(read_json(root/'paired.json') == calculated)
    result = {'version': 1, 'dataset': dataset, 'status': calculated['status'], 'cohort_sha256': cohort_hash,
              'privacy_proof_sha256': proof_hash, 'proof_manifest_sha256': proof['manifest_sha256'],
              'estimand': 'Assigned questions; graph retrieval added to a held-fixed reader. Available evidence may differ within the shared 16000-character budget.',
              'build': {'histories': len(scopes), 'total': totals, 'per_history': build_rows},
              'arms': arms, 'primary_paired': calculated['paired'],
              'frozen_artifacts': {'build': build_hash, **{path.name: hashes for path, hashes in snapshots},
                                   'outcomes_sha256': {arm: file_hashes[root/('j-'+arm)/'outcomes.json'] for arm in ('raw', 'ontology')},
                                   'paired_sha256': file_hashes[root/'paired.json']}}
    if dataset == 'beam' and excluded:
        keep = [r for r in assignment if r['cluster'] not in excluded]
        require(bool(keep))
        subset = []
        for source in outcomes:
            keys = {r['id'] for r in keep}
            summary = {**source['summary'], 'planned': len(keep), 'ids': [r['id'] for r in keep]}
            summary.pop('status', None)
            subset.append({'summary': summary,
                           'items': [r for r in source['items'] if r['id'] in keys]})
        secondary = compare(*subset, keep)
        result['secondary_no_whole_quarantine'] = {
            'estimand': 'Different sampled population: histories without whole-message quarantine; missing scores remain assigned zero.',
            'excluded_histories': len(excluded), 'excluded_questions': len(ids)-len(keep),
            'status': secondary['status'], 'paired': secondary['paired']}
    # Detect edits between independently frozen snapshots and export; never publish stale lineage.
    for path, expected in [(root/'build', build_hash), *snapshots]:
        require(prediction_snapshot(path)[2] == expected)
    require(digest(cohort/'cohort.json') == cohort_hash)
    require(all(digest(path) == expected for path, expected in file_hashes.items()))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('cohort', 'phase-run', 'privacy-proof', 'output'):
        parser.add_argument('--'+name, required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = report(args.cohort, args.phase_run, args.privacy_proof)
        write_new(args.output, result)
        print('{"status":"written"}')
        return 0
    except Exception:
        # Input exceptions can contain source text or private paths.
        print('{"status":"error","reason":"invalid_or_unavailable_evidence"}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
