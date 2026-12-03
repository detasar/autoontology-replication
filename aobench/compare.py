"""Paired outcomes and cluster uncertainty. No inference or plotting."""
import argparse
from collections import defaultdict
import math
import random
from .artifacts import encoded, read_json, read_lines, unique, write_new

SEED = 20261127
REPLICATES = 10000


def quantile(values, p):
    values = sorted(values)
    pos = (len(values)-1)*p
    low = int(pos)
    return values[low] + (values[min(low+1,len(values)-1)]-values[low])*(pos-low)


def paired(values):
    """Rows are (cluster, control, treatment); missing scores already coarsened to zero."""
    if not values:
        return {'n':0,'clusters':0,'delta':None,'bootstrap_95':None,'leave_one_cluster_out':None}
    groups = defaultdict(lambda:[0.0,0])
    for cluster,a,b in values:
        groups[cluster][0] += b-a
        groups[cluster][1] += 1
    units = [groups[k] for k in sorted(groups)]
    total, n = sum(u[0] for u in units), len(values)
    rng = random.Random(SEED)
    samples = []
    for _ in range(REPLICATES):
        selected = [units[rng.randrange(len(units))] for _ in units]
        samples.append(sum(u[0] for u in selected)/sum(u[1] for u in selected))
    loo = [(total-u[0])/(n-u[1]) for u in units if n > u[1]]
    return {'n':n,'clusters':len(units),'control':sum(a for _,a,_ in values)/n,
            'treatment':sum(b for _,_,b in values)/n, 'delta':total/n,
            'bootstrap_95':[quantile(samples,.025),quantile(samples,.975)],
            'bootstrap_replicates':REPLICATES,'seed':SEED,
            'leave_one_cluster_out':[min(loo),max(loo)] if loo else None}


def value(row):
    if row is None:
        return None
    if 'correct' in row:
        raw = row['correct']
        if raw is not None and type(raw) is not bool:
            raise ValueError('SQL correct must be boolean/null')
        status = row['status']
        if status in {'missing', 'unknown_outcome', 'evaluator_error'} or status.startswith('generation_'):
            if raw is True:
                raise ValueError('unobserved SQL outcome cannot be correct')
            return None
        return None if raw is None else float(raw)
    raw = row.get('score')
    if raw is not None and (type(raw) not in {int,float} or not math.isfinite(raw) or not 0 <= raw <= 1):
        raise ValueError('invalid memory score')
    return raw


def compare(control, treatment, assignment, *, _split_languages=True):
    """Assignment is an ordered list of safe {id, cluster} records; missing arms remain assigned."""
    assigned = unique(assignment)
    if not assigned or any(set(r) != {'id','cluster'} or not isinstance(r['cluster'],str) or not r['cluster'] for r in assignment):
        raise ValueError('explicit assignment and cluster required')
    a, b = unique(control['items']), unique(treatment['items'])
    if (set(a)-set(assigned)) or (set(b)-set(assigned)):
        raise ValueError('unassigned outcome ID')
    sa,sb = control['summary'],treatment['summary']
    for key in ('cohort_sha256','metric'):
        if not sa.get(key) or sa.get(key) != sb.get(key):
            raise ValueError('different cohorts or independent metrics')
    if sa.get('arm') == sb.get('arm') or not sa.get('arm') or not sb.get('arm'):
        raise ValueError('distinct named arms required')
    for summary in (sa,sb):
        if summary.get('planned') != len(assigned) or ('ids' in summary and summary['ids'] != list(assigned)):
            raise ValueError('nominal assignment mismatch')
    values, observed_a, observed_b, exclusions = [], [], [], []
    categories = defaultdict(list)
    aligned = {}
    statuses = [defaultdict(int),defaultdict(int)]
    for key, item in assigned.items():
        left,right = a.get(key),b.get(key)
        for row,status in ((left,statuses[0]),(right,statuses[1])):
            status['absent' if row is None else row['status']] += 1
            if row is not None and row.get('cluster',row.get('db_id')) != item['cluster']:
                raise ValueError('cluster mismatch')
        va,vb = value(left),value(right)
        invalid = any(r is not None and r['status'].startswith('evaluator_invalid') for r in (left,right))
        if invalid:
            if not all(r is not None and r['status'].startswith('evaluator_invalid') for r in (left,right)):
                raise ValueError('gold validity differs across arms')
            exclusions.append(key)
            continue
        if va is not None:
            observed_a.append(va)
        if vb is not None:
            observed_b.append(vb)
        triple = (item['cluster'],va or 0.0,vb or 0.0)
        values.append(triple); aligned[key] = triple
        if left and right and left.get('category') != right.get('category'):
            raise ValueError('category mismatch')
        category = (left or right or {}).get('category')
        if category:
            categories[category].append(triple)
    binary = 'BEAM' not in sa['metric'] and all(x in {0,1} for _,a0,b0 in values for x in (a0,b0))
    transitions = {f'{i}->{j}':sum(a0==i and b0==j for _,a0,b0 in values) for i,j in ((0,0),(0,1),(1,0),(1,1))} if binary else None
    languages = defaultdict(list)
    for key,(cluster,va,vb) in aligned.items():
        if key.endswith(':es') or key.endswith(':en'):
            languages[key.rsplit(':',1)[1]].append((cluster,va,vb))
    contrast, language_control, language_treatment = [], [], []
    for key,(cluster,va,vb) in aligned.items():
        if not key.endswith(':es'):
            continue
        english = aligned.get(key[:-3]+':en')
        if english:
            if english[0] != cluster:
                raise ValueError('language pair cluster mismatch')
            # Difference of paired intervention effects, not an extra primary arm.
            contrast.append((cluster,english[2]-english[1],vb-va))
            language_control.append((cluster,english[1],va))
            language_treatment.append((cluster,english[2],vb))
    n = len(values)
    report = {'status':'COMPLETE' if len(a)==len(b)==len(assigned) and len(observed_a)==len(observed_b)==n and sa.get('status') != 'PARTIAL' and sb.get('status') != 'PARTIAL' else 'PARTIAL',
              'metric':sa['metric'],'nominal':len(assigned),'valid_assigned':n,'evaluator_invalid_ids':exclusions,
              'arms':{sa['arm']:{'n':len(observed_a),'accuracy_observed':sum(observed_a)/len(observed_a) if observed_a else None,
                                    'accuracy_assigned':sum(x[1] for x in values)/n if n else None,'statuses':dict(statuses[0])},
                      sb['arm']:{'n':len(observed_b),'accuracy_observed':sum(observed_b)/len(observed_b) if observed_b else None,
                                    'accuracy_assigned':sum(x[2] for x in values)/n if n else None,'statuses':dict(statuses[1])}},
              'paired':paired(values),'binary_transitions':transitions,
              'category_means':{c:{'n':len(v),'control':sum(x[1] for x in v)/len(v),'treatment':sum(x[2] for x in v)/len(v)} for c,v in sorted(categories.items())},
              'language_effects':{lang:paired(v) for lang,v in sorted(languages.items())},
              'spanish_minus_english_by_arm':{sa['arm']:paired(language_control),sb['arm']:paired(language_treatment)},
              'spanish_minus_english_intervention':paired(contrast)}
    for arm in report['arms'].values():
        arm['coverage'] = arm['n']/n if n else None
    if _split_languages and any(k.startswith('MultiSpider:') and k.endswith(':es') for k in assigned):
        if any(not k.startswith('MultiSpider:') or not k.endswith((':es', ':en')) for k in assigned):
            raise ValueError('mixed MultiSpider assignment')
        for summary, items in ((sa,a),(sb,b)):
            if 'ids' not in summary and set(items) != set(assigned):
                raise ValueError('full language input assignment required for partial outcomes')
        subsets = {}
        for language in ('es','en'):
            subset = [r for r in assignment if r['id'].endswith(':'+language)]
            keys = {r['id'] for r in subset}
            arms = []
            for source in (control,treatment):
                summary = {**source['summary'], 'planned':len(keys), 'ids':[r['id'] for r in subset]}
                # Subset completeness follows its own observed outcomes.
                summary.pop('status', None)
                arms.append({'summary':summary, 'items':[r for r in source['items'] if r['id'] in keys]})
            if subset:
                subsets[language] = compare(*arms, subset, _split_languages=False)
        primary = subsets['es']
        primary.update(assignment_total=len(assigned),
                       full_assignment_status=report['status'],
                       english_diagnostics=subsets.get('en'),
                       language_effects=report['language_effects'],
                       spanish_minus_english_by_arm=report['spanish_minus_english_by_arm'],
                       spanish_minus_english_intervention=report['spanish_minus_english_intervention'])
        report = primary
    def coarsen(obj):
        if isinstance(obj,float):
            return round(obj,8)
        if isinstance(obj,dict):
            return {k:coarsen(v) for k,v in obj.items()}
        if isinstance(obj,list):
            return [coarsen(v) for v in obj]
        return obj
    return coarsen(report)


def main(argv=None):
    from pathlib import Path
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('control','treatment','assignment','output'):
        p.add_argument('--'+name,required=True)
    args = p.parse_args(argv)
    try:
        assignment = read_json(args.assignment)
        if isinstance(assignment,dict):
            meta = assignment
            rows = read_lines(Path(args.assignment).parent/'inputs.jsonl') if 'databases' in meta else [
                {'id':key,'cluster':key.rsplit(':q',1)[0]} for key in meta['ids']]
            assignment = [{'id':r['id'],'cluster':r.get('cluster',r.get('db_id'))} for r in rows]
            if [r['id'] for r in assignment] != meta['ids']:
                raise ValueError('assignment ID mismatch')
        control, treatment = read_json(args.control), read_json(args.treatment)
        if isinstance(read_json(args.assignment), dict):
            from .artifacts import digest
            if any(source['summary']['cohort_sha256'] != digest(args.assignment) for source in (control,treatment)):
                raise ValueError('outcomes differ from supplied cohort')
        result = compare(control,treatment,assignment)
        write_new(args.output,result)
        print(encoded({'status':result['status'],'nominal':result['nominal']}).decode(),end='')
        return 0
    except Exception as exc:
        print(encoded({'status':'error','error_type':type(exc).__name__}).decode(),end='')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
