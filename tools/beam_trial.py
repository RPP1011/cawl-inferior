"""Measure reversible pruning, including coverage of unscored public examples."""
import argparse
from collections import Counter
from copy import copy
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from mbpp_inputs import inputs
from plus_grade import digest,frozen


REVISION = '40f330135089faa768660b46189c0dfa667b6047'
CAPS = (16,8,4,2,1)


def generate(root):
    engine = root/'beam-engine'
    if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISION
            or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
        raise ValueError('Different engine')
    from base_data import rows
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    if Path(sys.modules['solve'].__file__).resolve()!=engine.resolve()/'src/solve.py':
        raise ValueError('Engine import mismatch')
    from compositional_code import Search,equal
    from synthesis_review import Review,predict,UNKNOWN
    import synthesis_loop as loop
    init,record,refine = Search.__init__,Review.record,loop.refine

    def truncate(self,parsed):
        holdout[:] = parsed[5][1:]
        init(self,(*parsed[:5],parsed[5][:1],*parsed[6:]))

    def observe(self,body,fn,*args):
        # Score inert evaluators while the grammar's local closures are valid.
        # Results stay in this external recorder, outside Search and Review.
        prior = self.items.get(body)
        record(self,body,fn,*args)
        if self.items.get(body) is not prior and body in self.items:
            checks[body] = tuple(predict(fn,x) for x,y in holdout)

    def snapshot(items,review):
        result = refine(items,review)
        if review.law or any(v['rejected'] for v in result['votes']):
            raise ValueError('Unexpected supervision')
        live = tuple(range(len(items)))
        alternative = copy(review)
        selections = {}
        for k in CAPS:
            alternative.beam = k
            active,states = loop.focus(items,alternative,live)
            selections[str(k)] = list(active)
            if k==4 and result['active']!=list(active):
                raise ValueError('Different working set')
        trace.update(total=len(items),active=selections,
                     disposition=[s['status'] for s in result['disposition']],
                     held=len(holdout),fit=[i for i,h in enumerate(items) if holdout and
                         all(v is not UNKNOWN and equal(v,y)
                             for v,(_,y) in zip(checks[h.body],holdout,strict=True))])
        if holdout:
            # Only after freezing the working sets, simulate an external
            # answer arriving. Do not feed this second result to the engine.
            replay = copy(review)
            replay.probes = [x for x,y in holdout]
            replay.derived = [(x,y,str(i+1)) for i,(x,y) in enumerate(holdout)]
            rescored = [copy(h) for h in items]
            for h in rescored:
                h.predictions = checks[h.body]
            trace['after_evidence'] = refine(rescored,replay)['active']
        return result

    result = dict(revision=REVISION)
    for suite in ('he','mbpp','first'):
        data = (inputs(root/'mbpp/public.jsonl','raw') if suite=='mbpp'
                else rows('humanevalplus',['task_id','prompt']))
        records = result[suite] = {}
        with patch.object(Review,'record',observe),patch.object(loop,'refine',snapshot), \
                patch.object(Search,'__init__',truncate if suite=='first' else init):
            for row in data:
                text = row['prompt']
                holdout,checks,trace = [],{},{}
                reply = Session().submit(dict(text=text,passes=8,beam=4))
                records[row['task_id']] = dict(prompt=digest(text),reply=digest(str(reply['answer'])),**trace)
    return result


def audit(root):
    info = json.loads((root/'beam.json').read_text())
    if info['revision']!=REVISION:
        raise ValueError('Wrong commit')
    result = dict(revision=REVISION)
    for suite in ('he','mbpp','first'):
        _,trace,_=frozen(root/('mbpp/raw' if suite=='mbpp' else suite)/'candidate')
        records = info[suite]
        if len(records)!=len(trace):
            raise ValueError('Incomplete replay')
        for t in trace:
            row = records[t['task_id']]
            if row['prompt']!=t['prompt_sha256'] or row['reply']!=t['reply_sha256']:
                raise ValueError('Prompt or answer changed for '+t['task_id'])
        tasks = {k:r for k,r in records.items() if 'total' in r}
        possible = {k for k,r in tasks.items() if r['fit']}
        stats = result[suite] = dict(unchanged=len(trace),reviewed=len(tasks),
            programs=sum(r['total'] for r in tasks.values()),
            pairs=sum(r['total']*(r['total']-1)//2 for r in tasks.values()),
            beam4_reasons=dict(Counter(v for r in tasks.values() for v in r['disposition'])),
            have_holdout=sum(r['held']>0 for r in tasks.values()),possible=len(possible))
        for cap in CAPS:
            active = {k:r['active'][str(cap)] for k,r in tasks.items()}
            if any(not set(a)<=set(range(tasks[k]['total'])) or len(a)>cap
                   or len(set(a))!=len(a) for k,a in active.items()):
                raise ValueError('Malformed working set')
            kept = {k for k,a in active.items() if set(tasks[k]['fit']).intersection(a)}
            stats[str(cap)] = dict(programs=sum(map(len,active.values())),
                                   pairs=sum(len(a)*(len(a)-1)//2 for a in active.values()),
                                   retained=len(kept),lost=sorted(possible-kept))
        if possible:
            recovered = {k for k in possible if set(tasks[k]['fit']).intersection(tasks[k]['after_evidence'])}
            stats['after_evidence'] = dict(retained=len(recovered),lost=sorted(possible-recovered),
                                           restored=sorted(set(stats['4']['lost']) & recovered))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--generate',action='store_true')
    args = cli.parse_args()
    print(json.dumps(generate(args.root) if args.generate else audit(args.root),indent=2))
