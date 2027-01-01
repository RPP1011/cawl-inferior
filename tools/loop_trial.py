"""Compare verification budgets on the public prompts, then check prediction hashes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from mbpp_inputs import inputs
from plus_grade import frozen
from plus_run import run


REVISION = '199ad03f80492bc4c299071311c163cf3b4c6df5'


def generate(root):
    engine = (root/'loop-engine').resolve()
    if subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISION:
        raise ValueError('Wrong engine')
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    original = Session.submit
    for n in (1,8):
        def submit(self,request):
            return original(self,dict(request,passes=n))
        with patch.object(Session,'submit',submit):
            for suite in ('he','mbpp'):
                rows = inputs(root/'mbpp/public.jsonl','raw') if suite=='mbpp' else None
                run(engine,root/'loop'/suite/str(n),rows,protocol=dict(suite=suite,passes=n))


def audit(root):
    result = dict(revision=REVISION)
    for suite,folder in [('he','he'),('mbpp','mbpp/raw')]:
        _,base,predictions = frozen(root/folder/'candidate')
        loops = []
        for n in (1,8):
            meta,trace,source = frozen(root/'loop'/suite/str(n))
            if (meta['commit']!=REVISION or meta['protocol']!=dict(suite=suite,passes=n)
                    or source!=predictions or len(trace)!=len(base)):
                raise ValueError('Different engine, inputs or submissions')
            group = {}
            for t,r in zip(trace,base,strict=True):
                if any(t[k]!=r[k] for k in ('task_id','prompt_sha256','reply_sha256','route')):
                    raise ValueError('Different prompts or replies')
                if 'loop' in t['trace']:
                    loop = t['trace']['loop']
                    if (loop['law'] or len(loop['rounds'])>n or
                            any(v['rejected'] for v in loop['votes'])):
                        raise ValueError('Unexpected supervision or budget')
                    group[t['task_id']] = loop
            loops.append(group)
        one,many = loops
        if one.keys()!=many.keys():
            raise ValueError('Unmatched trials')
        for task,x in many.items():
            if (one[task]['rounds']!=x['rounds'][:1] or one[task]['live']!=x['live']
                    or one[task]['unresolved']<x['unresolved']):
                raise ValueError('Inconsistent state prefix')
        result[suite] = dict(prompts=len(base),unchanged=len(base),reviews=len(one),
            pairs=sum(len(x['live'])*(len(x['live'])-1)//2 for x in one.values()),
            unresolved=[sum(x['unresolved'] for x in g.values()) for g in loops],
            separated=[sum(sum(r['separated'] for r in x['rounds']) for x in g.values()) for g in loops],
            improved=[k for k in many if many[k]['unresolved']<one[k]['unresolved']],
            reached_budget=sum(x['stop']=='budget' for x in many.values()))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--generate',action='store_true')
    args = cli.parse_args()
    if args.generate:
        generate(args.root)
    else:
        print(json.dumps(audit(args.root),indent=2))
