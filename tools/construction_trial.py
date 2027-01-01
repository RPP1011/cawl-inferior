"""Replay frozen construction experiments and audit identical EvalPlus predictions."""
import argparse
from collections import Counter
import json
from pathlib import Path

from mbpp_grade import OFFICIAL,PUBLIC,grade as grade_mbpp,pool,statuses
from plus_grade import DATA_SHA,digest,frozen,grade as grade_he,summarize
from relation_trial import generate

REVISIONS = {
    "baseline": "6195fc0b95d8674b33254e746f01b35c9552f520",
    "gates": "5703a95d119c4024bde5927eed62c5b1dfaa7cb6",
    "candidate": "8a7842866cb164d18494316b238e83f0728f9590",
    "final": "c926cb658fb26b8fff08ba4ad9e84b020f16ae37"
}

SUITES = {'he':('he',164),'mbpp':('mbpp/raw',378)}


def verify(root,suite):
    folder,count = SUITES[suite]
    arms = {}
    for name,rev in REVISIONS.items():
        meta,trace,predictions = arms[name] = frozen(root/folder/name)
        if (meta['commit']!=rev or len(trace)!=count or meta['deadline_seconds']!=3
                or any(t['route'].startswith('error/') for t in trace)):
            raise ValueError('Engine, count or budget changed, or inference failed')
        if predictions!=arms['baseline'][2]:
            raise ValueError('Grade different predictions separately')
        for t,b in zip(trace,arms['baseline'][1],strict=True):
            if any(t[k]!=b[k] for k in ('task_id','prompt_sha256','reply_sha256','submitted')):
                raise ValueError('Different prompts, replies or submission flags')
    return arms


def timing(cost,*,paired=False):
    rows = cost['runs']
    if (cost['clock']!='process_time_ns' or cost['modes']!={'default':{},'review':dict(passes=8,beam=4)}
            or [r['arm'] for r in rows]!=['baseline','final','final','baseline']*(1 if paired else 2)
            or any(r['revision']!=REVISIONS[r['arm']] for r in rows)):
        raise ValueError('Invalid CPU trial')
    result = {}
    for mode in cost['modes']:
        by_suite = result[mode] = {}
        for label in (*SUITES,'combined'):
            names = list(SUITES) if label=='combined' else [label]
            count = sum(SUITES[s][1] for s in names)
            times = {arm:[sum(r[s][mode] for s in names)/count/1e6
                          for r in rows if r['arm']==arm] for arm in ('baseline','final')}
            a,b = times.values()
            if min(a+b)<=0:
                raise ValueError('Nonpositive time')
            by_suite[label] = dict(mean_cpu_ms={k:round(sum(v)/len(v),4) for k,v in times.items()},
                                   speedup=round(sum(a)/sum(b),4),
                                   faster_pairs=sum(x>y for x,y in zip(a,b)))
    return result


def observe(trace):
    traces = [t['trace'] for t in trace]
    reports = [t['encoding'] for t in traces if 'encoding' in t]
    stats = Counter()
    for record in traces:
        stats.update(record.get('construction',{}))
    return dict(encoding=len(reports),truncated=sum(e['truncated'] for e in reports),
                with_unknown=sum(bool(e['unknown']) for e in reports),
                with_unbound=sum(bool(e['unbound']) for e in reports),
                with_cue_only=sum(bool(e['cue_only']) for e in reports),
                derivations=sum('derivation' in t for t in traces),
                recorded_searches=sum('construction' in t for t in traces),
                construction=dict(sorted(stats.items())))


def report(root):
    out = dict(revisions=REVISIONS)
    he = json.loads((root/'he/candidate/grades.json').read_text())
    mb = json.loads((root/'mbpp/grades.json').read_text())
    runs,samples = pool(root/'mbpp',modes=('raw',),revisions=REVISIONS)
    pairs = statuses(mb['grades'],samples)
    if (mb['image']!=he['image'] or mb['dataset_sha256']!=OFFICIAL or mb['public_sha256']!=PUBLIC
            or mb['unique_pairs']!=len(samples) or he['dataset_sha256']!=DATA_SHA
            or he['commit']!=REVISIONS['candidate']):
        raise ValueError('Grader or dataset mismatch')
    out['image'] = he['image']
    for suite in SUITES:
        arms = verify(root,suite)
        meta,trace,data = arms['final']
        if suite=='he':
            if digest(data)!=he['predictions_sha256']:
                raise ValueError('Unmatched graded predictions')
            grades = he['grades']
        else:
            grades = {task:pairs[key] for task,key in runs['raw','final'][2].items()}
        summary = summarize(trace,grades)
        if summary['incomplete']:
            raise ValueError('Incomplete grades')
        out[suite] = dict(count=len(trace),submitted=sum(t['submitted'] for t in trace),
                          identical_replies=len(trace),predictions_sha256=digest(data),
                          trace_sha256={k:r[0]['hashes']['trace.jsonl'] for k,r in arms.items()},
                          passed={k:len(v) for k,v in summary['passed'].items()},
                          timeouts=summary['timeouts'],diagnostics=observe(trace))
    out['cpu'] = timing(json.loads((root/'final-cost.json').read_text()))
    out['cpu_interleaved'] = timing(json.loads((root/'paired-cost.json').read_text()),paired=True)
    if not (root/'previous-mbpp-grades.json').exists():
        return out
    prior = json.loads((root/'previous-mbpp-grades.json').read_text())
    if any(prior[k]!=mb[k] for k in ('image','dataset_sha256','public_sha256')):
        raise ValueError('Different historical grading protocol')
    previous = statuses(prior['grades'],samples)
    out['prior_verdict_changes'] = [dict(task_id=k[0],solution_sha256=k[1],
                                        previous=previous[k],current=v)
                                    for k,v in sorted(pairs.items()) if previous[k]!=v]
    return out


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--generate',nargs=2,metavar=('SUITE','ARM'))
    mode.add_argument('--grade-he',type=Path)
    mode.add_argument('--grade-mbpp',action='store_true')
    args = cli.parse_args()
    if args.generate:
        generate(args.root,*args.generate,revisions=REVISIONS)
    elif args.grade_he:
        verify(args.root,'he')
        grade_he(args.root/'he/candidate',args.grade_he)
    elif args.grade_mbpp:
        verify(args.root,'mbpp')
        folder = args.root/'mbpp'
        grade_mbpp(folder,folder/'grades.json',modes=('raw',),revisions=REVISIONS)
    else:
        print(json.dumps(report(args.root),indent=2))
