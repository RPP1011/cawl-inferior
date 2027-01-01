"""Trace frozen HumanEval inference, then join grades in a separate pass."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from grounding_trial import REVISIONS
from growth_ablation import collect
from growth_breakdown import status
from mbpp_grade import statuses
from plus_grade import digest, frozen


def replay(root):
    engine = (root/'candidate-engine').resolve()
    if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISIONS['candidate']
            or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
        raise ValueError('Changed engine')
    sys.path.insert(0,str(engine/'src'))
    import compositional_code as code
    from solve import Session
    from world_synthesis import Planner, compositions
    from base_data import rows
    if Path(code.__file__).resolve()!=engine/'src/compositional_code.py':
        raise ValueError('Wrong imports')
    generate,add = code.Search.generate,code.Search.add
    check,bounded = Planner.check,Planner.bounded

    def grammar(search):
        row.update(function=search.name,examples=len(search.cases),
                   cases=[(repr(args)[:220],repr(y)[:220]) for args,y in search.cases])
        source = generate(search)
        if source:
            row.update(grammar=digest(source),priority=round(search.best[1],4))
        return source

    def offer(search,*args,**kwargs):
        row['offers'] += 1
        before = search.best
        result = add(search,*args,**kwargs)
        if search.best is not before:
            exact,priority,body = search.best
            row['leaders'].append(dict(priority=round(priority,4),exact=exact,body=body))
        return result

    def proposals(planner,search,produce):
        nonlocal stage
        stage = 'composition' if produce is compositions else 'views'
        row['attempts'].append(stage)
        return bounded(planner,search,produce)

    def verify(planner,search,plans,**options):
        name = 'relations' if 'relations' in options else 'ranking' if 'ranked' in options else stage
        answer = check(planner,search,plans,**options)
        trace = planner.trace
        row['stages'][name] = dict(checked=trace['considered'],exact=trace['exact'],
            finalists=trace['finalists'],chosen=trace.get('chosen'),selected=bool(answer),
            plans=planner.world.tables['synthesis_plans'].rows)
        return answer

    _,trace,_ = frozen(root/'he/candidate')
    output = {}
    with ExitStack() as patches:
        for cls,method,fn in [(code.Search,'generate',grammar),(code.Search,'add',offer),
                              (Planner,'bounded',proposals),(Planner,'check',verify)]:
            patches.enter_context(patch.object(cls,method,fn))
        for item,t in zip(rows('humanevalplus',['task_id','prompt']),trace,strict=True):
            key = t['task_id']
            if key!=item['task_id'] or digest(item['prompt'])!=t['prompt_sha256']:
                raise ValueError('Changed prompt')
            stage = None
            row = output[key] = dict(offers=0,leaders=[],attempts=[],stages={},prompt_sha256=t['prompt_sha256'])
            reply = Session().submit({'text':item['prompt']})
            if (digest(str(reply['answer']))!=t['reply_sha256'] or reply['source']!=t['route']
                    or json.loads(json.dumps(reply.get('trace',{})))!=t['trace']):
                raise ValueError('Replay mismatch '+key)
            row['reply_sha256'] = t['reply_sha256']
            row['grounded'] = bool(t['trace'].get('grounding'))
    return output


def diagnose(row,t):
    if t['submitted']:
        if row.get('grammar')==t['reply_sha256']:
            return 'expression with examples' if row['examples'] else 'expression without examples'
        return next((name for name,stage in row['stages'].items() if stage['selected']),'other')
    if 'examples' not in row:
        return 'unparsed'
    if not row['examples']:
        return 'no examples'
    stages = list(row['stages'].values())
    if any(s['exact'] for s in stages):
        return 'unresolved'
    if any(s['checked'] for s in stages):
        return 'checked without fit'
    return 'no world proposals'


def analyze(root):
    replayed = json.loads((root/'replay-he.json').read_text())
    _,samples,runs = collect(root/'he',root/'first',revisions=REVISIONS)
    grades = statuses(json.loads((root/'first/grades.json').read_text())['grades'],samples)
    trace,keys = runs['full','candidate']
    full = defaultdict(Counter)
    buckets = defaultdict(list)
    details = {}
    for t in trace:
        key = t['task_id']
        r = replayed[key]
        if any(t[k]!=r[k] for k in ('prompt_sha256','reply_sha256')):
            raise ValueError('Replay hashes differ')
        outcome = status(t,grades[keys[key]])
        location = diagnose(r,t)
        full[outcome][location]+=1
        if outcome!='passed plus':
            buckets[outcome].append(key)
            details[key] = dict(outcome=outcome,location=location,examples=r.get('examples'),
                function=r.get('function'),offers=r['offers'],route=t['route'],
                stages={k:[v['checked'],v['exact']] for k,v in r['stages'].items()},
                source=samples[keys[key]]['solution'])
    # Fixed ordering within each stratum, independent of names or solution text.
    selected = {kind:sorted(ids,key=lambda k:digest('cawl-trace-v1/'+k))[:5]
                for kind,ids in buckets.items()}
    return dict(outcomes=full,sample=selected,with_bindings=sum(r['grounded'] for r in replayed.values()),
                misses=details)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--replay',action='store_true')
    args = cli.parse_args()
    print(json.dumps((replay if args.replay else analyze)(args.root),indent=2))
