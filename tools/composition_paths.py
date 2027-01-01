"""Attribute the winning program by replaying public prompts and checking reply hashes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from unittest.mock import patch

from plus_grade import digest, frozen
from plus_run import check_engine


def trace(root):
    from base_data import rows
    from mbpp_inputs import inputs
    engine = (root/'refined-engine').resolve()
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    from compositional_code import Search
    from synthesis.planner import Planner
    add,generate,check = Search.add,Search.generate,Planner.check
    routes = {}
    def attempt(request,*args,**kwargs):
        old = request.best
        add(request,*args,**kwargs)
        if old is request.best:
            return
        frame = sys._getframe(1)
        while frame.f_code.co_name in ('offer','propose') and frame.f_globals['__name__']=='compositional_code':
            frame = frame.f_back
        owner = frame.f_code.co_qualname
        module = frame.f_globals['__name__']
        if module=='synthesis.sequence':
            owner = 'sequence'
        elif owner.startswith('Compose.'):
            owner = 'beam'
        request.origin = owner.removeprefix('Search.')
    def propose(request):
        result = generate(request)
        if result:
            routes[result] = (request.origin,len(request.cases))
        return result
    def verify(backend,request,candidates,**kwargs):
        result = check(backend,request,candidates,**kwargs)
        if result:
            plan = candidates[backend.trace['chosen']['candidate']]
            if kwargs.get('ranked'):
                route = 'key ranking'
            elif kwargs.get('relations'):
                route = 'relation'
            elif plan.steps[0] in ('convert','coordinate','partition','power'):
                route = 'terms'
            elif plan.steps[0] in ('align','neighbors','reflect','position'):
                route = 'alignment'
            elif plan.program:
                route = 'view'
            else:
                route = 'other proposals'
            routes[result] = (route,len(request.cases))
        return result
    data = {}
    with patch.object(Search,'add',attempt),patch.object(Search,'generate',propose),patch.object(Planner,'check',verify):
        for suite,prompts in [('he',rows('humanevalplus',['task_id','prompt'])),
                              ('mbpp/raw',inputs(root/'mbpp/public.jsonl','raw'))]:
            meta,logs,_ = frozen(root/suite/'refined')
            for example,expected in zip(prompts,logs,strict=True):
                key,prompt = example['task_id'],example['prompt']
                if expected['task_id']!=key or digest(prompt)!=expected['prompt_sha256']:
                    raise ValueError('Unmatched prompt')
                routes.clear()
                r = Session().submit({'text':prompt})
                answer = str(r['answer'])
                if expected['reply_sha256']!=digest(answer):
                    raise ValueError('Different answer on replay '+key)
                if not expected['submitted']:
                    continue
                detail = r.get('trace',{})
                route,count = routes.get(answer,(detail.get('policy','other'),detail.get('examples')))
                data[key] = dict(origin=route,examples=count,solution=digest(answer))
            if meta['model_imports']!=check_engine(engine):
                raise ValueError('Model imports changed')
    return data


def attribution(root):
    """Group lost full-system passes by their actual winning source on replay."""
    from composition_trial import REVISIONS
    paths = json.loads((root/'paths.json').read_text())
    sources,summary = {},{}
    for suite in ('he','mbpp/raw'):
        marks = json.loads((root/suite.split('/')[0]/'grades.json').read_text())
        accepted = {(k,h) for k,h,b,p in marks['grades'] if b==p=='pass'}
        passed = {}
        for arm in REVISIONS:
            meta,log,_ = frozen(root/suite/arm)
            if meta['commit']!=REVISIONS[arm]:
                raise ValueError('Unexpected revision')
            submitted = {r['task_id']:r['reply_sha256'] for r in log if r['submitted']}
            if arm=='refined':
                sources.update(submitted)
            passed[arm] = {k for k,h in submitted.items() if (k,h) in accepted}
        counts = {}
        for arm in REVISIONS:
            lost = passed['refined']-passed[arm]
            counts[arm] = dict(passed=len(passed[arm]),retained=len(passed['refined'] & passed[arm]),
                lost=sorted(lost),gained=sorted(passed[arm]-passed['refined']),
                loss_origins=dict(Counter(paths[k]['origin'] for k in sorted(lost)).most_common()))
        summary[suite.split('/')[0]] = counts
    if sources!={k:v['solution'] for k,v in paths.items()}:
        raise ValueError('Missing or unmatched path records')
    return summary


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--summary',action='store_true')
    args = cli.parse_args()
    print(json.dumps(attribution(args.root) if args.summary else trace(args.root),indent=2))
