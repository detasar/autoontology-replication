"""Literature memory instrument: python -m aobench.memory --help."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import sys
import time
from .artifacts import Journal, digest, encoded, read_json, unique, write_new
from .memory_data import load_projection, prepare, assert_safe
from .memory_native import KNOWN_CAP, scope_name
from .scoring import prediction_snapshot
from .local_inference import selected_profile, require_same_profile


def code_hash():
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob('*.py')):
        h.update(path.name.encode()); h.update(path.read_bytes())
    return h.hexdigest()


def checked_journal(output, manifest, args):
    root = Path(output)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    root.chmod(0o700)
    events = root / 'events.jsonl'
    if events.exists() and events.stat().st_size and not events.read_bytes().endswith(b'\n'):
        raise ValueError('truncated journal; do not replay unknown calls')
    return Journal(root, manifest, resume=args.resume, retry_failed=args.retry_failed)


def base_manifest(args, meta, ids):
    return {'version':1, 'operation':args.operation, 'cohort_sha256':digest(Path(args.cohort)/'cohort.json'),
            'instrument_sha256':code_hash(), 'dataset':meta['dataset'], 'ids':ids,
            'workers':getattr(args, 'workers', 1)}


def execute(journal, key, operation):
    if not journal.claim(key):
        return
    started = time.monotonic()
    try:
        result = operation()
        assert_safe(result.get('answer', ''))
        outcome = {'id':key, 'status':'ok', **result}
    except Exception as exc:
        from .memory_judge import ParseError, JudgeTransport, DeadlineError
        status = ('parse_error' if isinstance(exc, ParseError) else 'deadline' if isinstance(exc, (TimeoutError, DeadlineError))
                  else 'transport_error' if isinstance(exc, JudgeTransport) else 'infrastructure_error')
        outcome = {'id':key, 'status':status, 'error_type':type(exc).__name__}
    journal.append({**outcome, 'seconds':time.monotonic()-started})


def workers_bound(value):
    n = int(value)
    if not 1 <= n <= 8:
        raise ValueError('workers must be 1..8')
    return n


def parallel(jobs, operation, workers):
    """Consume every future before closing journals or taking snapshots."""
    with ThreadPoolExecutor(max_workers=workers_bound(workers)) as pool:
        for _ in pool.map(operation, jobs):
            pass


def native_summary(journal, jobs):
    latest = journal.snapshot()
    statuses = Counter(latest[j['id']]['status'] for j in jobs if j['id'] in latest)
    done = statuses['ok']
    return {'status':'COMPLETE' if done == len(jobs) else 'PARTIAL',
            'assigned':len(jobs), 'attempted':sum(statuses.values()),
            'completed':done, 'failures':dict(statuses - Counter(ok=done))}


def run_native(args):
    profile = selected_profile(args)
    from .runtime import install, Receipts, resolve_upstream, EMBED_DIGEST
    from .native import catalog_identity, physical_catalog_identity
    from . import memory_native as native
    workers = workers_bound(getattr(args, 'workers', 1))
    meta, jobs = load_projection(args.cohort, 'transcripts' if args.operation == 'build' else 'queries')
    if args.embedding_digest != EMBED_DIGEST:
        raise ValueError('embedding digest differs from registration')
    identity = catalog_identity()
    cohort_hash = digest(Path(args.cohort)/'cohort.json')
    manifest = {**base_manifest(args,meta,[j['id'] for j in jobs]), 'catalog':identity,
                'known_cap':KNOWN_CAP, 'window_chars':12000, 'embedding_digest':args.embedding_digest,
                'database_image_attested':args.database_image, 'reader_model':'gpt-6.1-sol',
                'scope_names':{s:scope_name(cohort_hash,s) for s in meta['scopes']}, 'arm':getattr(args,'arm',None)}
    if profile:
        manifest['local_profile'] = profile.metadata()
        manifest['reader_model'] = profile.model
    build_meta = build_events = None
    if args.operation == 'answer':
        build_meta, build_events, snapshot = prediction_snapshot(args.build_run)
        if (build_meta.get('operation') != 'build' or build_meta['cohort_sha256'] != cohort_hash or
                build_meta['instrument_sha256'] != code_hash() or build_meta['catalog'] != identity or
                build_meta['ids'] != meta['scopes'] or set(build_events) != set(meta['scopes']) or
                any(r['status'] != 'ok' for r in build_events.values())):
            raise ValueError('memory build incomplete or lineage mismatch')
        require_same_profile(build_meta, profile)
        manifest['build_snapshot'] = snapshot
    with checked_journal(args.output,manifest,args) as journal:
        latest = journal.snapshot()
        pending = [job for job in jobs if job['id'] not in latest or
                   (args.retry_failed and latest[job['id']]['status'] != 'ok')]
        if not pending:
            return native_summary(journal, jobs)
        os.environ['CONVERSATION_EXTRACT_KNOWN_CAP'] = KNOWN_CAP
        receipts = Receipts(Path(args.output)/'receipts.jsonl')
        config = install(resolve_upstream(args.upstream), receipts, workers=workers, **({"local_profile": profile} if profile else {}))
        if profile and config.get('local_profile') != profile.metadata():
            raise ValueError('effective local runtime differs from manifest')
        physical = physical_catalog_identity()
        if args.operation == 'answer':
            build_acceptance = read_json(Path(args.build_run)/'accepted.json')
            if (build_acceptance.get('manifest_sha256') != digest(Path(args.build_run)/'manifest.json') or
                    build_acceptance.get('physical_catalog') != physical):
                raise ValueError('build acceptance lineage mismatch')
            require_same_profile(build_acceptance, profile)
            if profile:
                require_same_profile(build_acceptance.get('runtime', {}), profile)
            if profile and (build_acceptance.get('runtime', {}).get('local_profile') != profile.metadata() or
                            build_acceptance.get('runtime', {}).get('local_embedding_profile') !=
                            config.get('local_embedding_profile')):
                raise ValueError('build/answer effective local model mismatch')
        acceptance = {'manifest_sha256':digest(Path(args.output)/'manifest.json'),
                      'physical_catalog':physical, 'runtime':config}
        if profile:
            acceptance['local_profile'] = profile.metadata()
        marker = Path(args.output)/'accepted.json'
        if marker.exists():
            if read_json(marker) != acceptance:
                raise ValueError('catalog/runtime acceptance changed')
        else:
            if journal.events:
                raise ValueError('attempts without catalog acceptance')
            if args.operation == 'build':
                from .native import validate_raw_catalog
                validate_raw_catalog(empty=True)
                native.assert_empty_memory()
            write_new(marker, acceptance)
        native.initialize_storage()
        if args.operation == 'answer':
            # Verify every history snapshot before constructing a reader or generating.
            for history in meta['scopes']:
                if native.coverage(manifest['scope_names'][history]) != build_events[history]['coverage']:
                    raise ValueError('memory catalog changed after build')
            from auto_ontology.utils.llm_invoke import get_llm_client
            reader = get_llm_client(model=manifest['reader_model'], temperature=0, max_tokens=8192)
        def process(job):
            history = job['id'] if args.operation == 'build' else job['scope']
            scope = manifest['scope_names'][history]
            def operation(job=job, history=history, scope=scope):
                if args.operation == 'build':
                    return native.build(job, scope)
                return native.answer(job, scope, build_events[history]['mapping'], args.arm, reader)
            execute(journal, job['id'], operation)
        parallel(pending, process, workers)
        return native_summary(journal, jobs)


def judge(args):
    from .memory_judge import (beam_reference, reference, AMA_REV, make_ask, grade_atom,
                               BEAM_MODEL, AMA_MODEL, lexical_f1)
    from .runtime import Receipts
    profile = selected_profile(args)
    workers = workers_bound(getattr(args, 'workers', 1))
    # Freeze generation before opening gold. Provider never receives arm or run metadata.
    answers_meta, answers, snapshot = prediction_snapshot(args.run)
    meta, queries = load_projection(args.cohort,'queries')
    if (answers_meta.get('operation') != 'answer' or answers_meta['cohort_sha256'] != digest(Path(args.cohort)/'cohort.json') or
            answers_meta['ids'] != meta['ids']):
        raise ValueError('answer/cohort mismatch')
    if profile and meta['dataset'] != 'ama':
        raise ValueError('local judging supports AMA only')
    _, gold_rows = load_projection(args.cohort,'gold')
    gold = unique(gold_rows)
    beam = beam_reference(args.eval_root) if meta['dataset'] == 'beam' else None
    ref_hash = None
    if meta['dataset'] == 'ama':
        root = reference(args.ama_reference, AMA_REV)
        ref_hash = digest(root/'utils/evaluation_metrics.py')
    atom_jobs = []
    for query in queries:
        for index, nugget in enumerate(gold[query['id']]['rubric'] if beam else ['binary']):
            atom_jobs.append((query, nugget, f'{query["id"]}:n{index:03d}'))
    manifest = {**base_manifest(args,meta,[a[2] for a in atom_jobs]), 'answer_snapshot':snapshot,
                'judge_model':BEAM_MODEL if beam else AMA_MODEL, 'reference_sha256':ref_hash,
                'reference_revision': '871bb9244ae8efc57a950721e4496dbb4c3adbb5' if beam else AMA_REV}
    if profile:
        manifest['local_profile'] = profile.metadata()
        manifest['judge_model'] = profile.model
    with checked_journal(args.output,manifest,args) as journal:
        pending = [job for job in atom_jobs if journal.pending(job[2])]
        ask = (make_ask(meta['dataset'], Receipts(Path(args.output)/'receipts.jsonl'), workers=workers,
                        **({'local_profile': profile} if profile else {}))
               if any(answers.get(q['id'], {}).get('status') == 'ok' and
                      answers[q['id']].get('answer', '').strip() for q, _, _ in pending) else None)
        def process(job):
            query,nugget,key = job
            pred = answers.get(query['id'])
            def operation(query=query,nugget=nugget,pred=pred):
                if pred is None or pred['status'] != 'ok' or not pred.get('answer','').strip():
                    return {'grade':None, 'generation_status':'missing' if pred is None else pred['status']}
                grade = grade_atom(meta['dataset'], query, gold[query['id']], pred['answer'], nugget, ask, beam)
                return {'grade':grade}
            execute(journal,key,operation)
        parallel(pending, process, workers)
        latest = journal.snapshot()
        items = []
        for query in queries:
            key = query['id']
            atoms = [latest[a[2]] for a in atom_jobs if a[0]['id'] == key]
            grades = [a.get('grade') for a in atoms]
            valid = all(a['status'] == 'ok' and a.get('grade') is not None for a in atoms)
            pred = answers.get(key)
            items.append({'id':key, 'cluster':query['scope'], 'category':gold[key]['category'],
                          'score':sum(grades)/len(grades) if valid else None,
                          'status':'graded' if valid else 'missing_grade', 'rubric_count':len(atoms),
                          'atom_statuses':dict(Counter(a['status'] if a.get('grade') is not None or a['status'] != 'ok' else 'missing_generation' for a in atoms)),
                          'lexical_f1':lexical_f1(pred['answer'],gold[key]['reference']) if meta['dataset']=='ama' and pred and pred['status']=='ok' else None,
                          'seconds':sum(a['seconds'] for a in atoms)})
        generated = sum(bool(p.get('answer','').strip()) and p['status']=='ok' for p in answers.values())
        judged = sum(i['score'] is not None for i in items)
        categories = sorted({i['category'] for i in items})
        means = {c:sum(i['score'] or 0 for i in items if i['category']==c)/sum(i['category']==c for i in items) for c in categories}
        summary = {'status':'COMPLETE' if judged == len(queries) else 'PARTIAL', 'planned':len(queries),
                   'attempted':len(answers), 'generated':generated, 'judged':judged, 'missed':len(queries)-judged,
                   'assigned_mean_failures_zero':sum(i['score'] or 0 for i in items)/len(items),
                   'category_assigned_means':means, 'macro_category_mean':sum(means.values())/len(means),
                   'judge_model':manifest['judge_model'], 'dataset':meta['dataset'],
                   'arm':answers_meta['arm'], 'ids':meta['ids'], 'cohort_sha256':manifest['cohort_sha256'],
                   'metric':'BEAM_atomic_credit' if beam else 'AMA_binary_authors_criteria_OpenAI_alternative',
                   'lexical_f1_note':None if beam else 'Supplementary lowercase Unicode word-token F1; not the reference tokenizer.',
                   **snapshot}
        if profile:
            summary['local_profile'] = profile.metadata()
            summary['metric'] = 'AMA_binary_authors_criteria_local_alternative'
        safe = {'summary':summary,'items':items}
        safe_path = Path(args.output)/'outcomes.json'
        if safe_path.exists():
            if read_json(safe_path) != safe:
                # Never replace a public snapshot: failures require a new named export.
                safe_path = Path(args.output)/('outcomes-'+hashlib.sha256(encoded(safe)).hexdigest()[:16]+'.json')
        if not safe_path.exists():
            write_new(safe_path,safe)
        return {'status':summary['status'], 'planned':len(queries),'generated':generated,'judged':judged}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='operation',required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--dataset',choices=['beam','ama'],required=True)
    for name in ('source','output','revision','source-sha256'):
        prep.add_argument('--'+name,required=True)
    prep.add_argument('--eligibility')
    for name in ('build','answer','judge'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--local-profile', help='digest-pinned Ollama profile JSON')
        cmd.add_argument('--workers',type=workers_bound,default=1)
        cmd.add_argument('--cohort',required=True); cmd.add_argument('--output',required=True)
        cmd.add_argument('--resume',action='store_true'); cmd.add_argument('--retry-failed',action='store_true')
        if name == 'judge':
            cmd.add_argument('--run',required=True)
            cmd.add_argument('--eval-root',default=os.environ.get('AO_EVAL_ROOT'))
            cmd.add_argument('--ama-reference')
        else:
            cmd.add_argument('--upstream')
            cmd.add_argument('--embedding-digest',required=True)
            cmd.add_argument('--database-image',required=True)
        if name == 'answer':
            cmd.add_argument('--build-run',required=True)
            cmd.add_argument('--arm',choices=['raw','ontology'],required=True)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.operation == 'prepare':
            result = prepare(args.dataset,args.source,args.output,args.revision,args.source_sha256,args.eligibility)
        elif args.operation == 'judge':
            result = judge(args)
        else:
            result = run_native(args)
        print(encoded(result).decode(),end='')
        return 2 if result['status']=='PARTIAL' else 0
    except Exception as exc:
        print(encoded({'status':'error','error_type':type(exc).__name__}).decode(),file=sys.stderr,end='')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
