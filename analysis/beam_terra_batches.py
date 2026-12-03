"""Offline sealed BEAM batches; independently supplied returns, no model execution.

Invoke with ``python -m analysis.beam_terra_batches {prepare,check,report} --help``.
The public status's artifact_digests must contain the exact prediction_snapshot
hash objects for a-raw, a-ontology, j-raw and j-ontology. Returns are strictly
lists of {id, marks:[...]}, named returns/batch-XX.json. Route/model declarations
record the approved operator route, not independently verified execution proof.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import stat

from aobench.artifacts import digest, encoded, write_new
from aobench.compare import paired
from analysis import beam_recovery as recovery
from analysis.beam_verified_condition_judge import decode, grade, payload, sync_directory

MODEL = 'gpt-6.1-terra'
ROUTE = {'provider': 'subscription-agent', 'model': MODEL, 'reasoning': 'high'}
SALT = 'beam-terra-sealed-v1'
SOURCE = Path(__file__).resolve()
ARMS = recovery.ARMS


def require(ok):
    if not ok:
        raise ValueError('invalid offline batch evidence')


def sha(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def read(path):
    path = Path(path)
    require(stat.S_ISREG(path.lstat().st_mode))
    return decode(path.read_bytes())


def text(value):
    return isinstance(value, str) and bool(value.strip())


def private_dir(path):
    path = Path(path)
    require(not path.is_symlink() and path.is_dir())
    require(stat.S_IMODE(path.stat().st_mode) == 0o700)


def checked_job(job):
    payload(job)  # Pure schema builder only: no transport or client construction.
    require(all(text(job[k]) for k in ('question', 'answer', 'rubric')))
    if job['mode'] == 'conjunction':
        normalized = [' '.join(c.split()) for c in job['conditions']]
        require(len(set(normalized)) == len(normalized))


def marks_grade(marks, job):
    require(type(marks) is list and len(marks) == len(job['conditions']))
    return grade({f'c{i}': v for i, v in enumerate(marks, 1)}, job)


def inputs(args):
    """Revalidate exact bytes and original lineage on every read-only operation."""
    paths = {k: Path(getattr(args, k)) for k in
             ('cohort', 'phase', 'public_status', 'source_map', 'controls', 'protocol')}
    recovery.disjoint(args.run_root, *paths.values())
    hashes = {}
    values = {}
    for key in ('public_status', 'source_map', 'controls', 'protocol'):
        path = paths[key]
        # Hash and parse the same byte buffer; recheck before returning.
        raw = path.read_bytes()
        require(stat.S_ISREG(path.lstat().st_mode))
        hashes[key] = hashlib.sha256(raw).hexdigest()
        if key != 'public_status':
            require(hashes[key] == getattr(args, {'source_map': 'source',
                    'controls': 'controls', 'protocol': 'protocol'}[key] + '_sha256'))
        values[key] = decode(raw)
    plan, originals, atoms = recovery.frozen(paths['cohort'], paths['phase'])
    require(type(values['public_status']) is dict)
    published = values['public_status']['artifact_digests']
    require(type(published) is dict)
    for arm in ARMS:
        for prefix, kind in (('a-', 'answer'), ('j-', 'judge')):
            require(published[prefix + arm] == plan['sources'][arm][kind])
    source = values['source_map']
    require(type(source) is dict and set(source) ==
            {'version', 'cohort_sha256', 'provenance', 'entries'})
    require(type(source['version']) is int and source['version'] == 1)
    require(source['cohort_sha256'] == plan['cohort_sha256'])
    require(type(source['provenance']) is dict and type(source['entries']) is list)
    mapping = {}
    for entry in source['entries']:
        require(type(entry) is dict and set(entry) ==
                {'atom', 'rubric', 'mode', 'conditions', 'spans'})
        atom = entry['atom']
        require(isinstance(atom, str) and atom in atoms and atom not in mapping)
        rubric = atoms[atom][2]
        require(entry['rubric'] == rubric and text(rubric))
        job = {'id': '0'*64, 'question': 'validation', 'answer': 'validation',
               **{k: entry[k] for k in ('rubric', 'mode', 'conditions')}}
        checked_job(job)
        spans = entry['spans']
        require(type(spans) is list and len(spans) == len(entry['conditions']))
        for group in spans:
            require(type(group) is list and bool(group))
            require(all(text(s) and s in rubric for s in group))
        mapping[atom] = entry
    require(set(mapping) == set(atoms))
    controls = values['controls']
    original_questions = {q['question'] for q, _, _ in atoms.values()}
    require(type(controls) is list and len(controls) >= 2)
    control_inputs = set()
    for control in controls:
        require(type(control) is dict and set(control) ==
                {'question', 'answer', 'rubric', 'mode', 'conditions', 'expected'})
        job = {k: v for k, v in control.items() if k != 'expected'}
        job['id'] = '0'*64
        checked_job(job)
        fingerprint = sha(job)
        require(fingerprint not in control_inputs)
        control_inputs.add(fingerprint)
        require(control['question'] not in original_questions)
        marks_grade(control['expected'], job)
    require(type(values['protocol']) is dict)
    for key in hashes:
        require(digest(paths[key]) == hashes[key])
    hashes['cohort'] = plan['cohort_sha256']
    hashes['frozen'] = sha(plan)
    programs = {p.name: digest(p) for p in (SOURCE, Path(recovery.__file__),
                SOURCE.with_name('beam_verified_condition_judge.py'),
                SOURCE.parent.parent/'aobench'/'artifacts.py',
                SOURCE.parent.parent/'aobench'/'compare.py')}
    binding = {'version': 1, 'salt': SALT, 'route': ROUTE, 'input_sha256': hashes,
               'sources': plan['sources'], 'program_sha256': programs,
               'run_root': str(Path(args.run_root).resolve())}
    return binding, values, mapping, atoms, originals


def build(args):
    binding, values, mapping, atoms, originals = inputs(args)
    identity = sha(binding)

    def opaque(*parts):
        return sha([SALT, identity, *parts])

    rows, groups = [], defaultdict(list)
    for atom, (question, gold, rubric) in atoms.items():
        for arm in ARMS:
            answer = originals[arm][2].get(question['id'], {})
            generated = answer.get('status') == 'ok' and text(answer.get('answer'))
            row = {'id': opaque('real', arm, atom), 'atom': atom, 'arm': arm,
                   'question': question['id'], 'history': question['scope'],
                   'ability': gold['category'], 'generated': generated}
            rows.append(row)
            if generated:
                entry = mapping[atom]
                job = {'id': row['id'], 'question': question['question'],
                       'answer': answer['answer'], 'rubric': rubric,
                       'mode': entry['mode'], 'conditions': entry['conditions']}
                checked_job(job)
                groups[question['id']].append(job)
    count = sum(map(len, groups.values()))
    n = (count + 61)//62
    buckets = [[] for _ in range(n)]
    targets = [count//n + (i < count % n) for i in range(n)] if n else []
    # Rotate each question across shards. Choose an unused shard first, then
    # remaining capacity; exact target sizes keep the real batches balanced.
    cursor = 0
    for qid in sorted(groups, key=lambda q: opaque('question', q)):
        seen = Counter()
        for job in sorted(groups[qid], key=lambda j: opaque('order', j['id'])):
            available = [i for i in range(n) if len(buckets[i]) < targets[i]]
            chosen = min(available, key=lambda i: (seen[i], len(buckets[i]), (i-cursor) % n))
            buckets[chosen].append(job)
            seen[chosen] += 1
            cursor = (chosen+1) % n
    batches, controls_private = {}, {}
    for index, bucket in enumerate(buckets, 1):
        name = f'batch-{index:02d}.json'
        pool = sorted(enumerate(values['controls']), key=lambda c: opaque('control-order', index, c[0]))
        controls_private[name] = []
        for cindex, control in pool[:2]:
            key = opaque('control', index, cindex)
            bucket.append({'id': key, **{k: v for k, v in control.items() if k != 'expected'}})
            controls_private[name].append({'id': key, 'expected': control['expected']})
        bucket.sort(key=lambda j: opaque('shuffle', index, j['id']))
        batches[name] = {'jobs': bucket}
    hidden = {'rows': rows, 'controls': controls_private, 'source_map': values['source_map'],
              'controls_source': values['controls'], 'protocol': values['protocol'],
              'public_status': values['public_status']}
    manifest = {**binding, 'model': MODEL, 'run_identity_sha256': identity,
                'plan_sha256': sha(batches), 'unblinding_sha256': sha(hidden),
                'batches': {name: sha(bundle) for name, bundle in batches.items()},
                'real_jobs': count, 'atom_slots': len(rows),
                'question_slots': 2*len({row['question'] for row in rows})}
    return manifest, hidden, batches


def prepare(args):
    manifest, hidden, batches = build(args)
    root = Path(args.run_root)
    root.mkdir(mode=0o700, exist_ok=False)
    sync_directory(root.parent)
    private_dir(root)
    (root/'inputs').mkdir(mode=0o700)
    (root/'returns').mkdir(mode=0o700)
    for name, bundle in batches.items():
        write_new(root/'inputs'/name, bundle)
    write_new(root/'unblinding-private.json', hidden)
    write_new(root/'manifest.json', manifest)  # Seal last, after every leaf.
    return {'status': 'PREPARED', 'expected_batches': len(batches),
            'expected_real_jobs': manifest['real_jobs'], 'manifest_sha256': sha(manifest)}


def sealed(args):
    manifest, hidden, batches = build(args)
    root = Path(args.run_root)
    for directory in (root, root/'inputs', root/'returns'):
        private_dir(directory)
    require({p.name for p in root.iterdir()} ==
            {'inputs', 'returns', 'manifest.json', 'unblinding-private.json'})
    require(read(root/'manifest.json') == manifest and digest(root/'manifest.json') == sha(manifest))
    require(read(root/'unblinding-private.json') == hidden and
            digest(root/'unblinding-private.json') == sha(hidden))
    require({p.name for p in (root/'inputs').iterdir()} == set(batches))
    for name, bundle in batches.items():
        require(read(root/'inputs'/name) == bundle and digest(root/'inputs'/name) == sha(bundle))
    return manifest, hidden, batches


def inspect_returns(args):
    manifest, hidden, batches = sealed(args)
    folder = Path(args.run_root)/'returns'
    extra = set(p.name for p in folder.iterdir()) - set(batches)
    accepted, missing, invalid, hashes, grades, control_marks = [], [], [], {}, {}, {}
    control_expected, control_observed = Counter(), Counter()
    control_matches = control_mismatches = 0
    for number, (name, bundle) in enumerate(batches.items(), 1):
        path = folder/name
        if not path.exists() and not path.is_symlink():
            missing.append(number)
            continue
        try:
            # Capture once so the recorded hash describes exactly the accepted bytes.
            require(stat.S_ISREG(path.lstat().st_mode))
            raw = path.read_bytes()
            result = decode(raw)
            require(type(result) is list)
            jobs = {j['id']: j for j in bundle['jobs']}
            observed, local = {}, {}
            for row in result:
                require(type(row) is dict and set(row) == {'id', 'marks'})
                key = row['id']
                require(isinstance(key, str) and key in jobs and key not in observed)
                local[key] = marks_grade(row['marks'], jobs[key])
                observed[key] = row['marks']
            require(set(observed) == set(jobs))
            for control in hidden['controls'][name]:
                control_expected.update(control['expected'])
                control_observed.update(observed[control['id']])
                matched = observed[control['id']] == control['expected']
                control_matches += int(matched)
                control_mismatches += int(not matched)
            accepted.append(number)
            hashes[name] = hashlib.sha256(raw).hexdigest()
            grades.update(local)
            control_marks[name] = observed
        except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError):
            invalid.append(number)
    real_ids = {r['id'] for r in hidden['rows'] if r['generated']}
    summary = {'status': 'COMPLETE' if not (missing or invalid or extra) else 'PARTIAL',
               'accepted_real_jobs': len(real_ids & grades.keys()),
               'expected_real_jobs': manifest['real_jobs'], 'accepted_batches': len(accepted),
               'expected_batches': len(batches), 'missing_batches': missing,
               'invalid_batches': invalid, 'extra_return_files': len(extra), 'readonly': True,
               'controls': {'expected_checks': 2*len(batches),
                   'observed_checks': control_matches + control_mismatches,
                   'matches': control_matches, 'mismatches': control_mismatches,
                   'expected_marks_for_observed_checks': dict(control_expected),
                   'observed_marks': dict(control_observed)}}
    return summary, manifest, hidden, grades, hashes, control_marks


def check(args):
    return inspect_returns(args)[0]


def revalidate_returns(folder, hashes):
    """Require the current return files to match exactly the accepted evidence."""
    require({p.name for p in folder.iterdir()} == set(hashes))
    for name, expected in hashes.items():
        path = folder/name
        require(stat.S_ISREG(path.lstat().st_mode))
        require(digest(path) == expected)
    require({p.name for p in folder.iterdir()} == set(hashes))


def aggregate(rows, grades, replacement=None):
    """Equal original atom weights within questions; equal assigned questions."""
    questions = {}
    for row in rows:
        q = questions.setdefault(row['question'], {'history': row['history'],
                'ability': row['ability'], 'scores': {a: [] for a in ARMS},
                'generated': {}})
        value = grades[row['id']] if row['generated'] else 0.0
        if replacement is not None and value == .5:
            value = replacement
        q['scores'][row['arm']].append(value)
        q['generated'][row['arm']] = row['generated']
    result = []
    for key, q in questions.items():
        scores = [sum(q['scores'][a])/len(q['scores'][a]) for a in ARMS]
        generated = q['generated']
        pattern = ('both' if all(generated.values()) else
                   'raw only' if generated['raw'] else
                   'graph only' if generated['ontology'] else 'neither')
        result.append({'question': key, 'history': q['history'], 'ability': q['ability'],
                       'pattern': pattern, 'raw': scores[0], 'ontology': scores[1]})
    return result


def contrasts(rows):
    values = [(r['history'], r['raw'], r['ontology']) for r in rows]
    return {**paired(values), 'better': sum(b > a for _, a, b in values),
            'worse': sum(b < a for _, a, b in values),
            'ties': sum(b == a for _, a, b in values)}


def report(args):
    summary, manifest, hidden, grades, hashes, observed = inspect_returns(args)
    require(summary['status'] == 'COMPLETE')
    require(args.result_dir is not None)
    output = Path(args.result_dir)
    recovery.disjoint(output, args.run_root, args.cohort, args.phase,
                      args.public_status, args.source_map, args.controls, args.protocol)
    rows = hidden['rows']
    questions = aggregate(rows, grades)
    public = {'status': 'COMPLETE', 'all_assigned': contrasts(questions),
              'both_generated_only': contrasts([q for q in questions if q['pattern'] == 'both']),
              'atom_slots': len(rows), 'original_atoms': len(rows)//2,
              'question_slots': 2*len(questions), 'covered_question_slots': 2*len(questions),
              'generation': {a: {'accepted': sum(q['pattern'] in
                  (('both', 'raw only') if a == 'raw' else ('both', 'graph only')) for q in questions),
                  'failed': sum(q['pattern'] in
                      (('neither', 'graph only') if a == 'raw' else ('neither', 'raw only')) for q in questions),
                  'original_atoms': sum(r['arm'] == a for r in rows),
                  'accepted_atom_jobs': sum(r['arm'] == a and r['generated'] for r in rows),
                  'failed_atom_jobs': sum(r['arm'] == a and not r['generated'] for r in rows)} for a in ARMS},
              'by_ability': {}, 'by_history': {}, 'by_generation_pattern': {},
              'half_weight_replacement': {}, 'controls': {},
              'execution': {'model': MODEL, 'approved_route': ROUTE,
                  'route_evidence': 'operator supplied; execution not verified by offline instrument',
                  'fresh_metered_api_calls': 0, 'per_batch_runtime': 'external'},
              'evidence': {'manifest_sha256': sha(manifest), 'return_sha256': hashes,
                  'input_sha256': manifest['input_sha256'],
                  'program_sha256': manifest['program_sha256'],
                  'frozen_snapshots': manifest['sources'],
                  'plan_sha256': manifest['plan_sha256'],
                  'unblinding_sha256': manifest['unblinding_sha256']}}
    for field, target in (('ability', 'by_ability'), ('history', 'by_history'),
                          ('pattern', 'by_generation_pattern')):
        keys = sorted({q[field] for q in questions})
        if field == 'pattern':
            keys = ['both', 'raw only', 'graph only', 'neither']
        for key in keys:
            subset = [q for q in questions if q[field] == key]
            label = sha(['history', key]) if field == 'history' else key
            public[target][label] = contrasts(subset)
            if field == 'pattern':
                public[target][label]['contribution_to_overall_mean'] = {
                    a: sum(q[a] for q in subset)/len(questions) for a in ARMS}
                public[target][label]['contribution_to_overall_delta'] = sum(
                    q['ontology']-q['raw'] for q in subset)/len(questions)
    for replacement in (0, 1):
        public['half_weight_replacement'][str(replacement)] = contrasts(aggregate(rows, grades, replacement))
    expected_marks, actual_marks = Counter(), Counter()
    for name, controls in hidden['controls'].items():
        for control in controls:
            expected_marks.update(control['expected'])
            actual_marks.update(observed[name][control['id']])
    public['controls'] = {'expected_checks': 2*len(hashes), 'accepted_checks': 2*len(hashes),
                          'matches': summary['controls']['matches'],
                          'mismatches': summary['controls']['mismatches'],
                          'expected_marks': dict(expected_marks), 'observed_marks': dict(actual_marks),
                          'excluded_from_benchmark': True}
    atom_records = [{**r, 'grade': grades[r['id']] if r['generated'] else None,
                     'assigned_score': grades[r['id']] if r['generated'] else 0.0,
                     'grade_source': 'accepted_return' if r['generated'] else 'failed_generation_assigned_zero'}
                    for r in rows]
    output.mkdir(mode=0o700, exist_ok=False)
    sync_directory(output.parent)
    private_dir(output)
    write_new(output/'atoms-private.json', atom_records)
    write_new(output/'questions-private.json', questions)
    public['evidence']['private_leaf_sha256'] = {
        'atoms-private.json': digest(output/'atoms-private.json'),
        'questions-private.json': digest(output/'questions-private.json')}
    # The COMPLETE summary is the last publication. The run itself is read-only.
    revalidate_returns(Path(args.run_root)/'returns', hashes)
    write_new(output/'summary.json', public)
    return {'status': 'COMPLETE', 'assigned_pairs': len(questions),
            'summary_sha256': digest(output/'summary.json')}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('prepare', 'check', 'report'):
        p = sub.add_parser(command, help=command + ' offline sealed batches')
        for key, help_text in (
                ('cohort', 'Frozen private cohort directory'),
                ('phase', 'Frozen private phase directory'),
                ('public-status', 'Published status JSON containing artifact_digests'),
                ('source-map', 'Verified original atom/condition/span JSON'),
                ('controls', 'Invented control jobs and expected marks JSON'),
                ('protocol', 'Protocol JSON object; bound by exact file hash'),
                ('run-root', 'New private run for prepare; sealed run for check/report')):
            p.add_argument('--'+key, type=Path, required=True, help=help_text)
        for key in ('source', 'controls', 'protocol'):
            p.add_argument('--'+key+'-sha256', required=True, help='Exact input bytes SHA256')
        if command == 'report':
            p.add_argument('--result-dir', type=Path, help='Required new private directory outside original inputs/run')
    args = parser.parse_args(argv)
    try:
        result = {'prepare': prepare, 'check': check, 'report': report}[args.command](args)
        print(encoded(result).decode(), end='')
        return 2 if result['status'] == 'PARTIAL' else 0
    except Exception as exc:
        print(encoded({'status': 'error', 'error_type': type(exc).__name__}).decode(), end='')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
