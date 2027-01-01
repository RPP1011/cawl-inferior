"""Reproduce the before, empty-grammar and frozen-grammar trial."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from mbpp_grade import OFFICIAL, PUBLIC, pool, statuses
from plus_grade import DATA_SHA, digest, frozen, summarize
from plus_run import function_names


GRAMMAR = 'ea5fd88b474df00711ea10aa399a19c9b46b378b13eb00f7fd86836736aed96e'
REVISIONS = {
    "baseline": "92ae17053efc9c8f19c8bdf7263244af6aa69c25",
    "control": "ad19a4ccf9060e0e2f98861dbab426a713105358",
    "candidate": "df76a84ce3200b47fc64ca410f3551245d644377"
}


def human(root):
    runs = {}
    for arm,sha in REVISIONS.items():
        meta,trace,data = frozen(root/'he'/arm)
        if (meta['commit']!=sha or meta.get('protocol') or meta['count']!=164
                or meta['deadline_seconds']!=3):
            raise ValueError('Wrong HumanEval protocol')
        runs[arm] = meta,trace,data
    return runs


def aligned(runs):
    """Sharing a grade is valid only for identical submissions to identical tasks."""
    meta,reference,_ = runs['candidate']
    for arm,(record,trace,_) in runs.items():
        if record['hashes']['predictions.jsonl']!=meta['hashes']['predictions.jsonl']:
            raise ValueError('Predictions differ. Grade each distinct program.')
        if not record['model_imports'].get('solve'):
            raise ValueError('Unverified model imports')
        if arm=='control' and record['model_imports']!=meta['model_imports']:
            raise ValueError('Control and treatment loaded different code')
        for a,b in zip(reference,trace,strict=True):
            if any(a[k]!=b[k] for k in ('task_id','prompt_sha256','submitted')):
                raise ValueError('Different prompts or submissions')


def grade_human(root,official):
    from plus_grade import grade
    runs = human(root)
    aligned(runs)
    prompts = {r['task_id']:r for r in map(json.loads,official.read_text().splitlines())}
    _,trace,predictions = runs['candidate']
    for row,prediction in zip(trace,map(json.loads,predictions.splitlines()),strict=True):
        expected = prompts[row['task_id']]['entry_point']
        if row['submitted']!=(expected in function_names(prediction['solution'])):
            raise ValueError('Unexpected submission flag')
    grade(root/'he/candidate',official)


def compare(runs,grades):
    aligned(runs)
    candidate,trace,_ = runs['candidate']
    score = summarize(trace,grades)
    if score['incomplete']:
        raise ValueError('Incomplete grading')
    metrics = {}
    for arm,(meta,rows,_) in runs.items():
        encoded = [r['trace']['encoding'] for r in rows if 'encoding' in r['trace']]
        metrics[arm] = dict(recorded=len(encoded),seconds=meta['elapsed'],
            errors=sum(t['route'].startswith('error/') for t in rows),
            unknown_combination_prompts=sum(bool(x['unknown_combinations']) for x in encoded),
            evidence_in_obligations=sum(any(c.get('evidence') for c in
                t['trace'].get('review',{}).get('obligations',[])) for t in rows))
    changes = {}
    for before,after in (('baseline','control'),('control','candidate')):
        pairs = list(zip(runs[before][1],runs[after][1],strict=True))
        modified = [y for x,y in pairs if x['trace']!=y['trace']]
        routes = Counter(y['trace'].get('encoding',{}).get('route','') for y in modified)
        changes[before+'_to_'+after] = dict(traces=[y['task_id'] for y in modified],
            routes=dict(routes),different_replies=sum(x['reply_sha256']!=y['reply_sha256'] for x,y in pairs))
    return dict(count=len(trace),submitted=sum(t['submitted'] for t in trace),
                predictions_sha256=candidate['hashes']['predictions.jsonl'],
                scores={k:len(v) for k,v in score['passed'].items()},timeouts=score['timeouts'],
                metrics=metrics,changes=changes)


def same(x,y):
    if type(x) in (int,float) and type(y) in (int,float):
        return math.isclose(x,y,rel_tol=1e-7,abs_tol=1e-7)
    if isinstance(x,list) and isinstance(y,list):
        return len(x)==len(y) and all(same(a,b) for a,b in zip(x,y))
    return type(x)==type(y) and x==y


def verify_probes(data):
    """Recompute pass bits from the observed values without executing any source."""
    from retrieval_probes import tasks, prompt, inputs, scores
    seen = {}
    if (data['revisions']!=REVISIONS or data['inputs']!=list(inputs())
            or set(data['results'])!={k for k,*_ in tasks()}):
        raise ValueError('Mismatched probe protocol')
    for key,goal,oracle,intent in tasks():
        row = data['results'][key]
        if row['prompt']!=prompt(intent,oracle) or row['goal']!=goal:
            raise ValueError('Mismatched probe')
        for arm in REVISIONS:
            record = data['outputs'][arm][key]
            observations = row[arm]['observations']
            code = record['code']
            if len(observations)!=(20 if code else 0):
                raise ValueError('Missing execution results')
            table,python = '',''
            for idx,(xs,value) in enumerate(zip(inputs(),record['table'],strict=True)):
                expected = oracle(xs)
                table += '-' if value is None else str(int(same(expected,value)))
                if not code:
                    python += '-'
                    continue
                obs = observations[idx]
                if seen.setdefault((code,tuple(xs)),obs)!=obs or not 0<=obs['timeouts']<=4:
                    raise ValueError('Inconsistent execution replay')
                if 'error' in obs:
                    python += 'E'
                else:
                    if obs['before']!={'xs':xs}:
                        raise ValueError('Mismatched call inputs')
                    python += str(int(obs['before']==obs['after'] and same(expected,obs['value'])))
            if (table,python)!=(row[arm]['table'],row[arm]['python']):
                raise ValueError('Mismatched probe verdict')
    if len(seen)!=data['calls'] or scores(data['results'])!=data['scores']:
        raise ValueError('Mismatched probe summary')
    cited = {}
    for arm,rows in data['outputs'].items():
        counts = Counter()
        for key,row in rows.items():
            plans = {'python':row['trace'].get('review',{}),'table':row['example']}
            for mode,plan in plans.items():
                if data['results'][key][arm][mode]=='1'*20:
                    counts[mode] += int(any(r.get('evidence') for r in plan.get('obligations',[])))
        cited[arm] = dict(counts)
    return dict(calls=len(seen),timeouts=sum(v['timeouts'] for v in seen.values()),
                solved_with_citation=cited,
                first=scores(data['results'],first=True)['all'],scores=data['scores'])


def selected_traces(root):
    """Small projections of the same sealed traces used in the report."""
    data = json.loads((root/'fresh.json').read_text())
    selected = {}
    for key in ('mixed-count-rephrased','procedure-negative-rephrased'):
        row = data['results'][key]
        sample = data['outputs']['candidate'][key]
        selected[key] = dict(prompt=row['prompt'],python=sample['code'],
            encoding=sample['trace']['encoding'],obligations=sample['trace'].get('review',{}).get('obligations',[]),
            first_table_input=data['inputs'][0],table=sample['example'],
            checks={a:{k:row[a][k] for k in ('python','table')} for a in REVISIONS})
    for suite,key in [('he','HumanEval/69'),('mbpp/raw','Mbpp/167')]:
        pair = {}
        for arm in ('control','candidate'):
            _,trace,_ = frozen(root/suite/arm)
            row = next(t for t in trace if t['task_id']==key)
            enc = row['trace']['encoding']
            pair[arm] = dict(reply_sha256=row['reply_sha256'],submitted=row['submitted'],
                             arguments=enc['arguments'],target=enc['target'],route=enc['route'],
                             comparison=[p for p in enc['phrases'] if 'than' in p['phrase']])
        selected[key] = pair
    return dict(revisions=REVISIONS,inputs=data['inputs'],traces=selected)


def report(root):
    def read(name):
        return json.loads((root/name).read_text())
    catalog = (root/'learned.json').read_text()
    if digest(catalog)!=GRAMMAR:
        raise ValueError('Wrong learned grammar')
    payload = json.loads(catalog)
    h = read('he/candidate/grades.json')
    human_runs = human(root)
    if (h['dataset_sha256']!=DATA_SHA or h['commit']!=REVISIONS['candidate']
            or h['predictions_sha256']!=digest(human_runs['candidate'][2])):
        raise ValueError('Unmatched HumanEval grades')
    m = read('mbpp/grades.json')
    if m['dataset_sha256']!=OFFICIAL or m['public_sha256']!=PUBLIC or h['image']!=m['image']:
        raise ValueError('Wrong MBPP dataset or evaluation image')
    runs,samples = pool(root/'mbpp',modes=('raw',),revisions=REVISIONS)
    pairs = statuses(m['grades'],samples)
    mbpp_runs = {arm:runs['raw',arm] for arm in REVISIONS}
    grades = {k:pairs[v] for k,v in mbpp_runs['candidate'][2].items()}
    fresh = verify_probes(read('fresh.json'))
    prior = read('known-probes.json')
    if prior['revisions']!=REVISIONS or len(prior['results'])!=81:
        raise ValueError('Wrong regression probes')
    for variant,group in prior['score'].items():
        rows = [r for k,r in prior['results'].items() if k.startswith('reworded-')==(variant=='reworded')]
        for arm in REVISIONS:
            if (len(rows)!=group['total'] or
                    sum(r['checks'][arm]=='1'*20 for r in rows)!=group[arm]['solved']):
                raise ValueError('Wrong regression score')
    result = dict(revisions=REVISIONS,grammar_sha256=GRAMMAR,image=h['image'],
                  observations_sha256=digest((root/'examples.json').read_text()),
                  evidence=dict(Counter(row['kind'] or row['status'] for row in payload['evidence'])),
                  bindings=dict(Counter(row['via'] for row in payload['bindings'])),
                  he=compare(human_runs,h['grades']),mbpp=compare(mbpp_runs,grades),
                  fresh=fresh,prior=prior['score'])
    # Include observed grader drift when the identical samples have prior grades.
    for suite,main,runs in [('he',h['grades'],human_runs),('mbpp',grades,mbpp_runs)]:
        for path in sorted((root/'rechecks').glob(suite+'-*.json')):
            record = json.loads(path.read_text())
            if record['image']!=h['image']:
                raise ValueError('Unmatched grader')
            if suite=='he':
                if (record['dataset_sha256']!=DATA_SHA
                        or record['predictions_sha256']!=result['he']['predictions_sha256']):
                    raise ValueError('Unmatched sample')
                other = record['grades']
            else:
                if record['dataset_sha256']!=OFFICIAL:
                    raise ValueError('Unmatched sample')
                lookup = statuses(record['grades'],samples)
                other = {k:lookup[v] for k,v in runs['candidate'][2].items()}
            check = summarize(runs['candidate'][1],other)
            if check['incomplete']:
                raise ValueError('Incomplete repeat')
            result[suite].setdefault('other_grades',{})[path.name] = dict(
                plus=len(check['passed']['plus']),flips=sorted(k for k in main if main[k]!=other[k]))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--infer',nargs=2,metavar=('SUITE','ARM'))
    action.add_argument('--grade-he',type=Path)
    action.add_argument('--grade-mbpp',action='store_true')
    action.add_argument('--prior',action='store_true')
    action.add_argument('--traces',action='store_true')
    args = cli.parse_args()
    if args.infer:
        from relation_trial import generate
        suite,arm = args.infer
        if suite not in ('he','mbpp') or arm not in REVISIONS:
            cli.error('Use he or mbpp with baseline, control or candidate.')
        generate(args.root,suite,arm,revisions=REVISIONS)
    elif args.grade_he:
        grade_human(args.root,args.grade_he)
    elif args.grade_mbpp:
        from mbpp_grade import grade
        grade(args.root/'mbpp',args.root/'mbpp/grades.json',modes=('raw',),revisions=REVISIONS)
    elif args.prior:
        from semantic_probes import run
        print(json.dumps(run(args.root,revisions=REVISIONS)))
    elif args.traces:
        print(json.dumps(selected_traces(args.root),indent=2))
    else:
        print(json.dumps(report(args.root),indent=2,sort_keys=True))
