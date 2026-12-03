"""Offline private, blinded source exposure packets. Never invokes a grader.

Only the CLI's pinned original cohort is admissible. Helper functions accept
fictional inputs for offline qualification. Public output is counts/digests only.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import tempfile

from aobench import agentic_beam as runner
from aobench import agentic_beam_evidence as evidence
from aobench.artifacts import encoded
from aobench.memory_data import ABILITIES, load_projection

SOURCE_SHA = '168341abdfcbb935fb099b621c6e438824acf20f13f30a9c83f743bc3a8b8a95'
SELECTION = Path(__file__).resolve().parents[1] / 'research/agentic-beam-cohort.json'
require = runner.require


def opaque():
    return secrets.token_hex(32)


def original_inputs(cohort, source_map):
    """Bind original questions and all 1051 atoms, without conversions."""
    cohort = Path(cohort)
    paths = [SELECTION, Path(source_map), cohort / 'cohort.json',
             cohort / 'queries.jsonl', cohort / 'gold.jsonl']
    blobs = {p: runner.read_regular(p) for p in paths}
    require(runner.sha(blobs[SELECTION]) == runner.SELECTION_SHA, 'selection seal mismatch')
    selection = runner.strict_json(blobs[SELECTION])
    require(runner.sha(blobs[Path(source_map)]) == SOURCE_SHA, 'criterion seal mismatch')
    require(runner.sha(blobs[cohort / 'cohort.json']) == selection['source_cohort_sha256'],
            'cohort seal mismatch')
    for kind in ('queries', 'gold'):
        require(runner.sha(blobs[cohort / (kind + '.jsonl')]) ==
                selection['source_projection_sha256'][kind], 'projection seal mismatch')
    # Validate the captured, hashed bytes, never a second read of mutable inputs.
    with tempfile.TemporaryDirectory(prefix='beam-stop-projection-') as temporary:
        copy = Path(temporary)
        copy.chmod(0o700)
        for name in ('cohort.json', 'queries.jsonl', 'gold.jsonl'):
            fd = os.open(copy / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(blobs[cohort / name])
        meta, queries = load_projection(copy, 'queries')
        gold_meta, gold = load_projection(copy, 'gold')
    require(meta == gold_meta and meta['dataset'] == 'beam', 'cohort mismatch')
    require([q['id'] for q in queries] == [g['id'] for g in gold], 'projection order mismatch')
    questions = {q['id']: q for q in queries}
    golds = {g['id']: g for g in gold}
    atoms = {}
    for q in queries:
        g = golds[q['id']]
        require(g['scope'] == q['scope'] and g['category'] in ABILITIES and
                isinstance(g['rubric'], list) and bool(g['rubric']), 'invalid original rubric')
        for i, rubric in enumerate(g['rubric']):
            require(isinstance(rubric, str) and bool(rubric.strip()), 'invalid criterion')
            atoms[f'{q["id"]}:n{i:03d}'] = rubric
    require(len(atoms) == 1051, 'atom count mismatch')
    source = runner.strict_json(blobs[Path(source_map)])
    require(set(source) == {'version', 'cohort_sha256', 'provenance', 'entries'} and
            type(source['version']) is int and source['version'] == 1 and
            source['cohort_sha256'] == selection['source_cohort_sha256'] and
            isinstance(source['provenance'], dict), 'invalid criterion map')
    mapping = {}
    for entry in source['entries']:
        require(set(entry) == {'atom', 'rubric', 'mode', 'conditions', 'spans'}, 'invalid atom map')
        key = entry['atom']
        require(key in atoms and key not in mapping and entry['rubric'] == atoms[key],
                'criterion mismatch')
        conditions = entry['conditions']
        require(isinstance(conditions, list) and bool(conditions) and
                all(isinstance(c, str) and c.strip() for c in conditions) and
                len(set(conditions)) == len(conditions), 'invalid conditions')
        require((entry['mode'] == 'retained' and conditions == [entry['rubric']]) or
                (entry['mode'] == 'conjunction' and len(conditions) >= 2), 'invalid criterion mode')
        spans = entry['spans']
        require(isinstance(spans, list) and len(spans) == len(conditions) and all(
            isinstance(group, list) and group and all(isinstance(s, str) and s.strip() and
            s in entry['rubric'] for s in group) for group in spans), 'invalid criterion spans')
        mapping[key] = entry
    require(set(mapping) == set(atoms), 'criterion coverage mismatch')
    chosen = selection['questions']
    require(len(chosen) == 200 and len({r['id'] for r in chosen}) == 200,
            'selection coverage mismatch')
    for row in chosen:
        qid = row['id']
        require(qid in questions and row['history'] == questions[qid]['scope'] and
                row['ability'] == golds[qid]['category'], 'selection scope mismatch')
    audit = selection['stop_audit_ids']
    selected = {r['id']: r for r in chosen}
    require(len(audit) == 40 and len(set(audit)) == 40 and set(audit) <= set(selected),
            'invalid audit selection')
    require(Counter(selected[q]['history'] for q in audit) ==
            Counter({h: 2 for h in {r['history'] for r in chosen}}) and
            len({r['history'] for r in chosen}) == 20, 'audit history mismatch')
    requirements = {qid: [{k: mapping[f'{qid}:n{i:03d}'][k]
                          for k in ('rubric', 'mode', 'conditions')}
                         for i in range(len(golds[qid]['rubric']))] for qid in audit}

    def unchanged():
        require(all(runner.read_regular(p) == raw for p, raw in blobs.items()), 'input changed')
    unchanged()
    return selection, questions, requirements, {str(p): runner.sha(b) for p, b in blobs.items()}, unchanged


def source_page(event):
    """Only successful core open bodies; catalogs and graph text are excluded."""
    if event.get('kind') != 'action' or event.get('action', {}).get('op') != 'open':
        return None
    response = event.get('response', {})
    if 'passage' not in response:
        return None
    require('status' not in response, 'contradictory open response')
    passage, action = response['passage'], event['action']
    require(set(passage) == {'id', 'history', 'role', 'timestamp', 'text'} and
            all(isinstance(v, str) for v in passage.values()) and
            passage['id'] == action['passage_id'] and passage['history'] == event['history'],
            'invalid source metadata')
    page, start, end, total = (response[k] for k in ('page', 'start', 'end', 'total_chars'))
    require(all(type(v) is int and v >= 0 for v in (page, start, end, total)) and
            page == action['page'] and start == page * evidence.memory.TEXT_PAGE_CHARS and
            end == min(start + evidence.memory.TEXT_PAGE_CHARS, total) and start <= end and
            page < max(1, (total + evidence.memory.TEXT_PAGE_CHARS - 1) // evidence.memory.TEXT_PAGE_CHARS) and
            len(passage['text']) == end - start, 'invalid page boundaries')
    require(response['next_page'] == (page + 1 if end < total else None), 'invalid continuation')
    return (passage['history'], passage['id'], page), {
        'role': passage['role'], 'timestamp': passage['timestamp'], 'page': page,
        'start': start, 'end': end, 'text': passage['text'], 'total_chars': total}


def packet(episode, question, requirements, groups, catalog):
    """groups must come from attempts AFTER reconcile validated this same stream."""
    pages, sources, first, sets, decisions = {}, {}, [], {}, []
    page_mapping, source_metadata = {}, {}
    last_input_set = None
    for group in groups:
        request = runner.strict_json(group['input']['messages'][1][1])
        require(request['question'] == question and request['episode'] == episode,
                'question/input mismatch')
        position = group['input']['index'] // 3 + 1
        confirmed = group.get('outcome', {}).get('kind') == 'model_output'
        visible, newly, native_visible = set(), [], []
        # Literal LF framing: str.splitlines would split native U+2028 page text.
        for line in request['context'].split('\n'):
            if not line:
                continue
            event = runner.strict_json(line)
            require(event['episode'] == episode, 'foreign context event')
            item = source_page(event)
            if item is None:
                continue
            key, body = item
            require(key not in catalog or catalog[key] == body, 'conflicting page metadata')
            require(all((old['role'], old['timestamp'], old['total_chars']) ==
                        (body['role'], body['timestamp'], body['total_chars'])
                        for other, old in catalog.items() if other[:2] == key[:2]),
                    'conflicting source metadata')
            catalog[key] = body
            native_visible.append({'history': key[0], 'source': key[1], 'page': key[2]})
            source_key = key[:2]
            metadata = (body['role'], body['timestamp'], body['total_chars'])
            require(source_key not in source_metadata or source_metadata[source_key] == metadata,
                    'conflicting source metadata')
            source_metadata[source_key] = metadata
            # Incomplete/failed transport inputs are kept only in the private map.
            if not confirmed:
                continue
            if key not in pages:
                page_id = opaque()
                sources.setdefault(source_key, opaque())
                pages[key] = {'id': page_id, 'source_id': sources[source_key],
                              **{k: v for k, v in body.items() if k != 'total_chars'}}
                page_mapping[page_id] = {'history': key[0], 'source': key[1], 'page': key[2],
                                         'first_decision': position}
                newly.append(pages[key])
            visible.add(pages[key]['id'])
        set_id = None
        if confirmed:
            frozen = frozenset(visible)
            sets.setdefault(frozen, opaque())
            set_id = sets[frozen]
            if newly:
                first.append({'pages': sorted(newly, key=lambda p: p['id'])})
        last_input_set = set_id
        decisions.append({'position': position, 'input_index': group['input']['index'],
                          'outcome': group.get('outcome', {}).get('kind'),
                          'visible_set': set_id, 'confirmed': confirmed,
                          'input_pages': sorted({(p['history'], p['source'], p['page'])
                                                 for p in native_visible})})
    identity = opaque()
    payload = {'id': identity, 'question': question, 'requirements': requirements,
               'first_exposure_groups': first,
               'visible_sets': sorted([{'id': value, 'pages': sorted(key)}
                                       for key, value in sets.items()], key=lambda s: s['id'])}
    private = {'episode': episode, 'pages': page_mapping, 'decisions': decisions,
               'last_input_set': last_input_set,
               'last_input_pages': decisions[-1]['input_pages'] if decisions else None,
               'last_confirmed_set': next((d['visible_set'] for d in reversed(decisions)
                                           if d['confirmed']), None)}
    return payload, private


def directory_unchanged(output, fd):
    owned = os.fstat(fd)
    try:
        current = output.lstat()
    except FileNotFoundError:
        raise ValueError('destination missing') from None
    require(stat.S_ISDIR(current.st_mode) and
            (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino),
            'destination replaced')


def write_private(fd, name, value):
    require(Path(name).name == name, 'invalid private filename')
    target = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=fd)
    with os.fdopen(target, 'wb') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(encoded(value))
        stream.flush()
        os.fsync(stream.fileno())


def _prepare(run, cohort, source_map, verified_ledger, ledger_sha, output, created):
    require(sys.version_info[:2] == (3, 12) and sys.getrecursionlimit() == 1000,
            'Python 3.12 with default recursion limit required')
    output = Path(output).absolute()
    require(not os.path.lexists(output), 'destination exists')
    for path in (run, cohort, source_map, verified_ledger, SELECTION):
        a, b = output.resolve(), Path(path).resolve()
        require(not a.is_relative_to(b) and not b.is_relative_to(a), 'overlapping destination')
    ledger_raw = runner.read_regular(verified_ledger)
    require(runner.sha(ledger_raw) == runner.digest_value(ledger_sha), 'ledger digest mismatch')
    ledger = runner.strict_json(ledger_raw)
    with evidence.sealed_source(run) as (_, meta, events, receipts, seal, source_unchanged):
        rows, _ = evidence.reconcile(meta, events, receipts)
        require(meta['binding']['mode'] == 'benchmark', 'benchmark required')
        evidence_sha = runner.sha(encoded(seal))
        expected = {'version': 'agentic-beam-grading-handoff-v1', 'files_sha256': seal,
                    'evidence_sha256': evidence_sha, 'rows': rows}
        require(ledger == expected, 'verified handoff mismatch')
        selection, questions, requirements, input_seals, inputs_unchanged = original_inputs(cohort, source_map)
        schedule = [q['id'] + ':' + arm for q in selection['questions'] for arm in ('vector', 'graph')]
        require([r['episode'] for r in rows] == schedule and meta['binding']['schedule'] == schedule,
                'registered schedule mismatch')
        row_map = {r['episode']: r for r in rows}
        streams = {}
        for event in events:
            streams.setdefault(event['episode'], []).append(event)
        packets, mappings, catalog = {}, {}, {}
        for qid in selection['stop_audit_ids']:
            for arm in ('vector', 'graph'):
                episode = qid + ':' + arm
                key = '@decision:' + episode
                groups = evidence.attempts(streams.get(key, []), key, 'model_input', 'model_output',
                                           'model_failure', {'model_parse_failure', 'completion_rejected'})
                payload, private = packet(episode, questions[qid]['question'], requirements[qid], groups, catalog)
                private.update(verified_row=row_map[episode], operations=streams.get(episode, []))
                name = payload['id'] + '.json'
                packets[name], mappings[name] = payload, private
        require(len(packets) == 80, 'packet count mismatch')
        manifest = {'version': 'agentic-beam-stop-packets-v1', 'files_sha256': seal,
                    'evidence_sha256': evidence_sha, 'ledger_sha256': ledger_sha,
                    'inputs_sha256': input_seals, 'selection_sha256': runner.SELECTION_SHA,
                    'source_map_sha256': SOURCE_SHA, 'verified_handoff': expected,
                    'packets': {name: {'sha256': runner.sha(encoded(value)), **mappings[name]}
                                for name, value in packets.items()}}

        def unchanged():
            source_unchanged()
            inputs_unchanged()
            require(runner.read_regular(verified_ledger) == ledger_raw, 'ledger changed')
        unchanged()
        # All writes stay anchored to the owned directory, even if renamed.
        # Rejected attempts remain private for inspection; never delete by path.
        output.mkdir(mode=0o700)
        identity = output.lstat()
        fd = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        created.append(fd)
        owned = os.fstat(fd)
        require(stat.S_ISDIR(identity.st_mode) and
                (identity.st_dev, identity.st_ino) == (owned.st_dev, owned.st_ino),
                'destination replaced')
        os.fchmod(fd, 0o700)
        directory_unchanged(output, fd)
        for name, value in packets.items():
            write_private(fd, name, value)
        write_private(fd, 'manifest.json', manifest)
        unchanged()
        os.fsync(fd)
        directory_unchanged(output, fd)
        result = {'packets': len(packets), 'pairs': len(selection['stop_audit_ids']),
                  'manifest_sha256': runner.sha(encoded(manifest)), 'evidence_sha256': evidence_sha,
                  'packets_sha256': runner.sha(encoded({n: runner.sha(encoded(p))
                                                      for n, p in packets.items()}))}
    # sealed_source performs its own final verification on context exit.
    directory_unchanged(output, fd)
    return result


def prepare(run, cohort, source_map, verified_ledger, ledger_sha, output):
    created = []
    try:
        return _prepare(run, cohort, source_map, verified_ledger, ledger_sha, output, created)
    finally:
        for fd in created:
            os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run', 'cohort', 'source-map', 'verified-ledger', 'ledger-sha', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    try:
        result = prepare(args.run, args.cohort, args.source_map, args.verified_ledger,
                         args.ledger_sha, args.output)
    except Exception as exc:
        print(json.dumps({'error': type(exc).__name__}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
