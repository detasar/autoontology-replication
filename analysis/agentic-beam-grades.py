"""Offline-only blinded grading of the registered agentic BEAM extension.

Only prepare and report; supplied ledger SHA is the operator's reviewed handoff
attestation. This instrument neither verifies model execution nor performs it.
Returns use the original list of {id, marks:[...]} grammar, batch-XX.json.
"""
import argparse
from collections import Counter
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

# Support direct invocation as well as importlib loading of this hyphenated file.
if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aobench.artifacts import encoded, write_new
from aobench.compare import paired
from aobench.memory_data import load_projection, ABILITIES
from analysis.beam_recovery import disjoint
from analysis.beam_terra_batches import checked_job, marks_grade, ROUTE
from analysis.beam_verified_condition_judge import decode, sync_directory

SELECTION_SHA = '335c7d401648c357c80e5aefd118c2e1ed19cbefa82ea88578fd8be9b2224600'
SOURCE_SHA = '168341abdfcbb935fb099b621c6e438824acf20f13f30a9c83f743bc3a8b8a95'
CONTROLS_SHA = '403c3d9bbd6254a840fadd7815082accbe81d23304bc75fe8d76877c716ac3d6'
LIVE = {'selection': SELECTION_SHA, 'source-map': SOURCE_SHA,
        'controls': CONTROLS_SHA, 'questions': 200, 'atoms': 1051, 'controls_n': 12}
VERSION = 'agentic-beam-blind-grading-v1'
ARMS = ('vector', 'graph')
STOPS = {'seed_error', 'decision_error', 'tool_error', 'context_error',
         'malformed_decision', 'writer_error'}
FILES = ('ledger.json', 'selection.json', 'source-map.json', 'controls.json',
         'cohort.json', 'queries.jsonl', 'gold.jsonl')


def require(ok):
    if not ok:
        raise ValueError('invalid offline grading evidence')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def hash_value(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def program_digests():
    # Bind imported helper locations rather than assuming sibling copies were used.
    paths = {Path(__file__).resolve()}
    for helper in (encoded, write_new, paired, load_projection, disjoint,
                   checked_job, marks_grade, decode, sync_directory):
        paths.add(Path(inspect.getsourcefile(helper)).resolve())
    require(len({p.name for p in paths}) == len(paths))
    return {p.name: sha(read(p)) for p in sorted(paths)}


def read(path, private=False):
    path = Path(path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode))
    if private:
        require(stat.S_IMODE(info.st_mode) == 0o600)
    return path.read_bytes()


def directory(path):
    info = Path(path).lstat()
    require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700)


def put(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def validate_inputs(blobs, cohort, ledger_sha, policy):
    """Policy injection is for fictional offline unit fixtures only; CLI pins LIVE."""
    require(set(blobs) == set(FILES) and hash_value(ledger_sha))
    require(sha(blobs['ledger.json']) == ledger_sha)
    for key in ('selection', 'source-map', 'controls'):
        require(sha(blobs[key + '.json']) == policy[key])
    selection = decode(blobs['selection.json'])
    require(sha(blobs['cohort.json']) == selection['source_cohort_sha256'])
    for kind in ('queries', 'gold'):
        require(sha(blobs[kind + '.jsonl']) == selection['source_projection_sha256'][kind])
    # Established validator checks schemas, revision, IDs, scope and projection hashes.
    meta, queries = load_projection(cohort, 'queries')
    gold_meta, gold = load_projection(cohort, 'gold')
    require(meta == gold_meta and meta['dataset'] == 'beam')
    require([g['id'] for g in gold] == [q['id'] for q in queries])
    questions = {q['id']: q for q in queries}
    golds = {g['id']: g for g in gold}
    atoms = {}
    for q in queries:
        g = golds[q['id']]
        require(g['scope'] == q['scope'] and g['category'] in ABILITIES)
        require(type(g['rubric']) is list and bool(g['rubric']))
        for index, rubric in enumerate(g['rubric']):
            require(isinstance(rubric, str) and bool(rubric.strip()))
            atoms[f'{q["id"]}:n{index:03d}'] = rubric
    require(len(atoms) == policy['atoms'])
    source = decode(blobs['source-map.json'])
    require(type(source) is dict and set(source) ==
            {'version', 'cohort_sha256', 'provenance', 'entries'})
    require(type(source['version']) is int and source['version'] == 1)
    require(source['cohort_sha256'] == selection['source_cohort_sha256'])
    require(type(source['provenance']) is dict and type(source['entries']) is list)
    mapping = {}
    for entry in source['entries']:
        require(type(entry) is dict and set(entry) ==
                {'atom', 'rubric', 'mode', 'conditions', 'spans'})
        atom = entry['atom']
        require(isinstance(atom, str) and atom in atoms and atom not in mapping)
        require(entry['rubric'] == atoms[atom])
        checked_job({'id': '0'*64, 'question': 'validation', 'answer': 'validation',
                     **{k: entry[k] for k in ('rubric', 'mode', 'conditions')}})
        require(type(entry['spans']) is list and len(entry['spans']) == len(entry['conditions']))
        for group in entry['spans']:
            require(type(group) is list and bool(group))
            require(all(isinstance(s, str) and s.strip() and s in entry['rubric'] for s in group))
        mapping[atom] = entry
    require(set(mapping) == set(atoms))
    chosen = selection['questions']
    require(type(chosen) is list and len(chosen) == policy['questions'])
    seen = set()
    for row in chosen:
        require(type(row) is dict and set(row) == {'id', 'history', 'ability'})
        qid = row['id']
        require(qid in questions and qid not in seen)
        require(row['history'] == questions[qid]['scope'] and row['ability'] == golds[qid]['category'])
        seen.add(qid)
    controls = decode(blobs['controls.json'])
    require(type(controls) is list and len(controls) == policy['controls_n'])
    fingerprints = set()
    for control in controls:
        require(type(control) is dict and set(control) ==
                {'question', 'answer', 'rubric', 'mode', 'conditions', 'expected'})
        job = {'id': '0'*64, **{k: v for k, v in control.items() if k != 'expected'}}
        checked_job(job)
        marks_grade(control['expected'], job)
        fingerprint = sha(encoded(job))
        require(fingerprint not in fingerprints and control['question'] not in {q['question'] for q in queries})
        fingerprints.add(fingerprint)
    ledger = decode(blobs['ledger.json'])
    require(type(ledger) is dict and set(ledger) == {'version', 'evidence_sha256', 'files_sha256', 'rows'})
    require(ledger['version'] == 'agentic-beam-grading-handoff-v1')
    seals = ledger['files_sha256']
    require(type(seals) is dict and {'audit.sqlite3', 'receipts.jsonl'} <= set(seals)
            and set(seals) <= {'audit.sqlite3', 'receipts.jsonl', 'audit.sqlite3-journal'})
    require(all(hash_value(v) for v in seals.values()) and ledger['evidence_sha256'] == sha(encoded(seals)))
    schedule = [r['id'] + ':' + arm for r in chosen for arm in ARMS]
    rows = ledger['rows']
    require(type(rows) is list and len(rows) == len(schedule))
    for episode, row in zip(schedule, rows):
        require(type(row) is dict and set(row) ==
                {'episode', 'raw_status', 'normalized_status', 'reply', 'failure_stage', 'assigned_score'})
        require(row['episode'] == episode)
        status, raw = row['normalized_status'], row['raw_status']
        if status in ('answered', 'insufficient'):
            reply = row['reply']
            require(raw == status and row['assigned_score'] is None and row['failure_stage'] is None)
            require(type(reply) is dict and set(reply) == {'text', 'citations'}
                    and isinstance(reply['text'], str) and type(reply['citations']) is list)
        else:
            require(status in STOPS and row['reply'] is None)
            require(raw == status or (status == 'malformed_decision' and raw == 'decision_error'))
            require(type(row['assigned_score']) is int and row['assigned_score'] == 0)
            require(row['failure_stage'] == ('parsing' if status == 'malformed_decision' else
                                             'transport' if status == 'decision_error' else None))
    return chosen, questions, golds, mapping, controls, ledger


def build(blobs, cohort, ledger_sha, policy=LIVE):
    chosen, questions, golds, mapping, controls, ledger = validate_inputs(blobs, cohort, ledger_sha, policy)
    hashes = {name: sha(raw) for name, raw in blobs.items()}
    programs = program_digests()
    identity = sha(encoded({'version': VERSION, 'inputs': hashes, 'route': ROUTE,
                           'program_sha256': programs}))

    def opaque(*parts):
        return sha(encoded([identity, *parts]))

    groups, rows = {}, []
    for assignment, saved in zip((r for r in chosen for _ in ARMS), ledger['rows']):
        qid, arm = saved['episode'].rsplit(':', 1)
        reply = saved['reply']
        generated = reply is not None and bool(reply['text'].strip())
        coverage = ('abstention' if saved['normalized_status'] == 'insufficient' else 'natural') if generated else (
            'blank' if reply is not None else 'operational')
        for index, rubric in enumerate(golds[qid]['rubric']):
            atom = f'{qid}:n{index:03d}'
            key = opaque('real', saved['episode'], atom)
            rows.append({'id': key, 'question': qid, 'history': assignment['history'],
                         'ability': assignment['ability'], 'arm': arm, 'coverage': coverage,
                         'generated': generated, 'assigned_score': saved['assigned_score']})
            if generated:
                entry = mapping[atom]
                job = {'id': key, 'question': questions[qid]['question'], 'answer': reply['text'],
                       'rubric': rubric, 'mode': entry['mode'], 'conditions': entry['conditions']}
                checked_job(job)
                groups.setdefault(qid, []).append(job)
    count = sum(map(len, groups.values()))
    shards = max((count + 61)//62, max(map(len, groups.values()), default=0))
    buckets = [[] for _ in range(shards)]
    # Each question fits in one rotation, so its jobs use distinct sessions.
    # A continuous cursor keeps all shard sizes within one real job of each other.
    cursor = 0
    for qid in sorted(groups, key=lambda q: opaque('question', q)):
        for job in sorted(groups[qid], key=lambda j: opaque('order', j['id'])):
            buckets[cursor].append(job)
            cursor = (cursor + 1) % shards
    batches, private_controls = {}, {}
    for index, bucket in enumerate(buckets, 1):
        name = f'batch-{index:02d}.json'
        private_controls[name] = []
        pool = sorted(range(len(controls)), key=lambda n: opaque('control-order', index, n))
        for n in pool[:2]:
            control = controls[n]
            key = opaque('control', index, n)
            bucket.append({'id': key, **{k: v for k, v in control.items() if k != 'expected'}})
            private_controls[name].append({'id': key, 'expected': control['expected']})
        bucket.sort(key=lambda j: opaque('shuffle', index, j['id']))
        batches[name] = {'jobs': bucket}
    hidden = {'rows': rows, 'controls': private_controls}
    manifest = {'version': VERSION, 'route': ROUTE, 'input_sha256': hashes,
                'reviewed_ledger_sha256': ledger_sha, 'evidence_sha256': ledger['evidence_sha256'],
                'files_sha256': ledger['files_sha256'], 'identity': identity,
                'unblinding_sha256': sha(encoded(hidden)),
                'batches': {name: sha(encoded(value)) for name, value in batches.items()},
                'assignments': len(chosen)*2, 'real_jobs': sum(r['generated'] for r in rows)}
    manifest['program_sha256'] = programs
    return manifest, hidden, batches


def prepare(args, *, policy=LIVE):
    cohort = Path(args.cohort)
    paths = {'ledger.json': Path(args.verified_ledger), 'selection.json': Path(args.selection),
             'source-map.json': Path(args.source_map), 'controls.json': Path(args.controls),
             **{name: cohort/name for name in ('cohort.json', 'queries.jsonl', 'gold.jsonl')}}
    disjoint(args.output, cohort, *paths.values())
    blobs = {name: read(path) for name, path in paths.items()}
    manifest, hidden, batches = build(blobs, cohort, args.ledger_sha, policy)
    require(all(read(path) == blobs[name] for name, path in paths.items()))
    root = Path(args.output)
    root.mkdir(mode=0o700, exist_ok=False)
    root.chmod(0o700)
    for folder in ('sources', 'inputs'):
        (root/folder).mkdir(mode=0o700)
        (root/folder).chmod(0o700)
    for name, raw in blobs.items():
        put(root/'sources'/name, raw)
    for name, value in batches.items():
        put(root/'inputs'/name, encoded(value))
    put(root/'unblinding-private.json', encoded(hidden))
    sync_directory(root/'sources')
    sync_directory(root/'inputs')
    put(root/'manifest.json', encoded(manifest))
    sync_directory(root)
    sync_directory(root.parent)
    return {'status': 'PREPARED', 'batches': len(batches), 'real_jobs': manifest['real_jobs'],
            'manifest_sha256': sha(encoded(manifest))}


def sealed(root, policy=LIVE, *, manifest_sha):
    # The caller supplies the digest from prepare, independently of this directory.
    require(hash_value(manifest_sha))
    root = Path(root)
    for path in (root, root/'sources', root/'inputs'):
        directory(path)
    require({p.name for p in root.iterdir()} == {'sources', 'inputs', 'manifest.json', 'unblinding-private.json'})
    require({p.name for p in (root/'sources').iterdir()} == set(FILES))
    manifest_raw = read(root/'manifest.json', True)
    require(sha(manifest_raw) == manifest_sha)
    supplied = decode(manifest_raw)
    blobs = {name: read(root/'sources'/name, True) for name in FILES}
    manifest, hidden, batches = build(blobs, root/'sources', supplied['reviewed_ledger_sha256'], policy)
    require(manifest_raw == encoded(manifest))
    require(read(root/'unblinding-private.json', True) == encoded(hidden))
    require({p.name for p in (root/'inputs').iterdir()} == set(batches))
    for name, bundle in batches.items():
        require(read(root/'inputs'/name, True) == encoded(bundle))
    return manifest, hidden, batches


def aggregate(rows, grades):
    questions = {}
    for row in rows:
        q = questions.setdefault(row['question'], {'history': row['history'], 'ability': row['ability'],
                                                  'scores': {a: [] for a in ARMS}, 'coverage': {}})
        q['scores'][row['arm']].append(grades[row['id']] if row['generated'] else 0.0)
        q['coverage'][row['arm']] = row['coverage']
    result = []
    for qid, q in questions.items():
        require(all(q['scores'][a] for a in ARMS))
        result.append({'qid': qid, **q, **{a: sum(q['scores'][a])/len(q['scores'][a]) for a in ARMS}})
    return result


def contrast(questions):
    return {**paired([(q['history'], q['vector'], q['graph']) for q in questions]),
            'better': sum(q['graph'] > q['vector'] for q in questions),
            'worse': sum(q['graph'] < q['vector'] for q in questions),
            'ties': sum(q['graph'] == q['vector'] for q in questions)}


def report(args, *, policy=LIVE):
    root, returns = Path(args.prepared), Path(args.returns)
    disjoint(args.output, root, returns)
    disjoint(returns, root)
    private_path = getattr(args, 'private_case_ledger', None)
    if private_path is not None:
        disjoint(private_path, root, returns, args.output)
        public, private = Path(args.output), Path(private_path)
        # Absent leaves can resolve differently yet alias on case-insensitive
        # filesystems. Compare directory inodes and normalized names first.
        if os.path.samefile(public.parent, private.parent):
            require(unicodedata.normalize('NFD', public.name).casefold() !=
                    unicodedata.normalize('NFD', private.name).casefold())
    # Check both destinations before publishing either; exclusive writes also
    # protect against replacement if a destination appears during aggregation.
    for destination in (args.output, private_path):
        if destination is not None and os.path.lexists(destination):
            raise FileExistsError('output already exists')
    require(stat.S_ISDIR(returns.lstat().st_mode))
    manifest, hidden, batches = sealed(root, policy, manifest_sha=args.manifest_sha)
    require({p.name for p in returns.iterdir()} == set(batches))
    grades, hashes, matches, mismatches = {}, {}, 0, 0
    for name, bundle in batches.items():
        raw = read(returns/name)
        hashes[name] = sha(raw)
        result = decode(raw)
        # Original beam_terra_batches return grammar is a top-level list.
        require(type(result) is list)
        jobs = {j['id']: j for j in bundle['jobs']}
        observed = {}
        for row in result:
            require(type(row) is dict and set(row) == {'id', 'marks'})
            key = row['id']
            require(isinstance(key, str) and key in jobs and key not in observed)
            grades[key] = marks_grade(row['marks'], jobs[key])
            observed[key] = row['marks']
        require(set(observed) == set(jobs))
        for control in hidden['controls'][name]:
            match = observed[control['id']] == control['expected']
            matches += int(match)
            mismatches += int(not match)
    questions = aggregate(hidden['rows'], grades)
    require(len(questions) == policy['questions'])
    coverage = {a: dict(Counter(q['coverage'][a] for q in questions)) for a in ARMS}
    public = {'status': 'COMPLETE', 'matched_questions': len(questions),
              'assigned': {a: len(questions) for a in ARMS}, 'paired': contrast(questions),
              'coverage': coverage, 'by_ability': {}, 'by_history': [],
              'controls': {'checks': matches+mismatches, 'matches': matches, 'mismatches': mismatches,
                           'included_in_denominator': False},
              'execution': {'approved_route': ROUTE, 'execution_verified': False, 'inference_calls': 0},
              'evidence': {'manifest_sha256': args.manifest_sha, 'input_sha256': manifest['input_sha256'],
                           'program_sha256': manifest['program_sha256'],
                           'evidence_sha256': manifest['evidence_sha256'], 'files_sha256': manifest['files_sha256'],
                           'returns_sha256': hashes}}
    def grouped(subset):
        return {'paired': contrast(subset), 'coverage': {
            a: dict(Counter(q['coverage'][a] for q in subset)) for a in ARMS}}
    for ability in sorted({q['ability'] for q in questions}):
        public['by_ability'][ability] = grouped([q for q in questions if q['ability'] == ability])
    # Unlabelled, statistic-sorted history summaries disclose no original linkage.
    histories = [grouped([q for q in questions if q['history'] == h])
                 for h in {q['history'] for q in questions}]
    public['by_history'] = sorted(histories, key=lambda v: encoded(v))
    private = {'version': VERSION, 'manifest_sha256': args.manifest_sha,
               'batches_sha256': manifest['batches'], 'returns_sha256': hashes,
               'cases': [{'qid': q['qid'], 'history': q['history'], 'ability': q['ability'],
                          'arms': {a: {'score': q[a], 'coverage': q['coverage'][a]} for a in ARMS}}
                         for q in questions]} if private_path is not None else None
    require(sealed(root, policy, manifest_sha=args.manifest_sha)[0] == manifest)
    require({p.name for p in returns.iterdir()} == set(hashes))
    require(all(sha(read(returns/name)) == expected for name, expected in hashes.items()))
    write_new(args.output, public)
    if private_path is not None:
        write_new(private_path, private)
    return {'status': 'COMPLETE', 'matched_questions': len(questions), 'batches': len(batches),
            'report_sha256': sha(encoded(public))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare')
    for key in ('verified-ledger', 'ledger-sha', 'cohort', 'source-map', 'controls', 'selection', 'output'):
        prep.add_argument('--'+key, required=True)
    rep = sub.add_parser('report')
    for key in ('prepared', 'manifest-sha', 'returns', 'output'):
        rep.add_argument('--'+key, required=True)
    rep.add_argument('--private-case-ledger')
    args = parser.parse_args(argv)
    try:
        require(sys.version_info[:2] == (3, 12))
        summary = prepare(args) if args.command == 'prepare' else report(args)
    except Exception as exc:
        print(json.dumps({'status': 'rejected', 'error': type(exc).__name__}))
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
