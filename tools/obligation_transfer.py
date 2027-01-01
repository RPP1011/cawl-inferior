"""Controlled post-freeze checks of the same request on tables and Python examples."""
import argparse
import itertools
import json
import math
from pathlib import Path
from random import Random
import subprocess
import sys

from obligation_trial import PAIR
from relation_probes import exact


def prompts():
    # Independent reference operations. None are passed to the engine.
    yield 'meter','Is any cumulative sum below zero?',lambda a:min(itertools.accumulate(a),default=0)<0
    yield 'inventory','Are all running totals positive?',lambda a:min(itertools.accumulate(a),default=1)>0
    yield 'temperatures','Report the running minimum.',lambda a:[min(a[:i+1]) for i in range(len(a))]
    yield 'coefficients','Report the running product.',lambda a:[math.prod(a[:i+1]) for i in range(len(a))]
    yield 'payments','Sum squares of odd positive payments.',lambda a:sum(x*x for x in a if x%2 and x>0)
    yield 'signals','Sum cubes of even negative signals.',lambda a:sum(x**3 for x in a if x<0 and x%2==0)
    yield 'prices','Product of prices with more than one digit from the last three entries.',lambda a:math.prod(x for x in a[-3:] if abs(x)>=10)
    yield 'batches','Sum values with exactly two digits from the first three batches.',lambda a:sum(x for x in a[:3] if 10<=abs(x)<100)
    yield 'changes','Count negative running totals.',lambda a:sum(t<0 for t in itertools.accumulate(a))
    yield 'records','Sum the running maximum.',lambda a:sum(max(a[:i+1]) for i in range(len(a)))
    yield 'stock','Does stock ever dip into the red if it starts at zero and each entry is a change?',lambda a:min(itertools.accumulate(a),default=0)<0
    yield 'elevation','Give the lowest altitude seen so far at each step.',lambda a:[min(a[:i+1]) for i in range(len(a))]


def inputs():
    rng = Random(233731)
    return [[1],[-1],[0],[5,-4,-3,2],[99,100,-10,9],[-3,-3,2,0,5]] + [
        rng.choices([-101,-25,-9,-2,0,1,2,4,11,17,102],k=n%6+2) for n in range(18)]


def emit(engine):
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    from world_execution import validate
    results = {}
    for name,intent,oracle in prompts():
        demo = [4,-2,11,3]
        want = oracle(demo)
        goal = {bool:'flag',list:'sequence',int:'number'}[type(want)]
        prompt = f'def apply(xs):\n    """{intent}\n    apply({demo!r}) == {want!r}\n    """'
        result = Session().submit({'text':prompt})
        code = result['answer']
        try:
            validate(code,'apply')
        except ValueError:
            code = None
        trace = result.get('trace',{})
        rows = []
        for xs in inputs():
            spec = dict(fields=['v'],intent=intent,goal=goal)
            spec['from'] = name
            reply = Session().submit({'world':dict(observe={name:[{'v':x} for x in xs]},relation=spec)})
            rows.append([reply['answer'],reply.get('obligations',[])])
        results[name] = dict(prompt=prompt,code=code,policy=trace.get('policy'),
                             obligations=trace.get('review',{}).get('obligations',[]),rows=rows)
    return results


def run(root):
    results = {}
    for arm,revision in PAIR.items():
        engine = root/(arm+'-engine')
        if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=revision
                or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
            raise ValueError('Different engine')
        results[arm] = json.loads(subprocess.check_output([sys.executable,'-BS',__file__,engine,'--emit']))
    sys.path.insert(0,str((root/'candidate-engine/src').resolve()))
    from world_execution import Sandbox
    seen,summary = {},{}
    with Sandbox() as box:
        for arm,tasks in results.items():
            counts = dict(tables=0,python=0,both=0,shared_operations=0)
            for name,intent,oracle in prompts():
                row = tasks[name]
                records = row.pop('rows')
                table,python = '',''
                shared = row['policy']=='obligations' and bool(row['obligations'])
                for xs,(got,obligations) in zip(inputs(),records,strict=True):
                    correct = oracle(xs)
                    table += '-' if got is None else str(int(exact(got,correct)))
                    shared = shared and obligations==row['obligations']
                    if not row['code']:
                        python += '-'
                        continue
                    key = row['code'],tuple(xs)
                    if key not in seen:
                        seen[key] = box.call(row['code'],'apply',{'args':[xs]})
                    out = seen[key]
                    python += ('E' if 'value' not in out else
                               str(int(exact(out['value'],correct) and out['before']==out['after'])))
                target = '1'*len(inputs())
                counts['tables'] += table==target
                counts['python'] += python==target
                counts['both'] += python==table==target
                counts['shared_operations'] += shared
                row.update(table=table,python=python,shared=shared)
            summary[arm] = counts
    return dict(revisions=PAIR,inputs=inputs(),summary=summary,results=results)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--emit',action='store_true')
    args = cli.parse_args()
    print(json.dumps(emit(args.root) if args.emit else run(args.root),indent=2))
