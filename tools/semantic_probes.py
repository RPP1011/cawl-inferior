"""Post-freeze tests of recombination versus transfer to unfamiliar wording."""
import argparse
from itertools import product
import json
from pathlib import Path
from random import Random
import subprocess
import sys

from relation_probes import exact
from semantic_trial import REVISIONS


WIDTHS = {2:'pairs',3:'triples',4:'quadruples'}
LAYOUTS = {'adjacent':'Use neighboring positions only.', 'ordered':'Order matters.',
           'unordered':'Ignore order.'}
REQUESTS = {
    'count':'Count the {}.',
    'same':'How many {} have equal values?',
    'distinct':'Count {} with all different entries.',
    'any':'Are there any {} with different entries?',
    'every':'Do all {} contain identical values?',
    'keep':'Return the {} whose members agree.',
    'list':'List all {}.',
}


def tasks():
    for width,noun in WIDTHS.items():
        for layout,alternate in LAYOUTS.items():
            for action,pattern in REQUESTS.items():
                label = f'{layout}-{width}-{action}'
                text = pattern.format(layout+' '+noun)
                yield label,(layout,width,action),text
                if action in ('same','distinct'):
                    yield 'reworded-'+label,(layout,width,action),pattern.format(noun)+' '+alternate


def expected(layout,width,action,xs):
    # Independent oracle over index vectors, including repeated input values.
    rows = []
    for indices in product(range(len(xs)),repeat=width):
        if len(set(indices))!=width:
            continue
        if layout=='adjacent' and any(j!=i+1 for i,j in zip(indices,indices[1:])):
            continue
        if layout=='unordered' and list(indices)!=sorted(indices):
            continue
        rows.append(tuple(xs[i] for i in indices))
    same = [row for row in rows if all(x==row[0] for x in row)]
    distinct = [row for row in rows if all(x not in row[:i] for i,x in enumerate(row))]
    return {'count':len(rows),'same':len(same),'distinct':len(distinct),
            'any':bool(distinct),'every':len(same)==len(rows),'keep':same,'list':rows}[action]


def prompt(spec,intent):
    example = [7,4,4,5]
    return (f'def transform(xs):\n    """{intent}\n'
            f'    transform({example}) == {expected(*spec,example)!r}\n    """')


def inputs():
    rng = Random(71129)
    yield from ([],[1],[2,2],[4,2],[0]*5,list(range(5)),['b','b','c','a'],['z']*4)
    for i in range(12):
        yield rng.choices(range(-2,3),k=3+i%5)


def emit(engine):
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    from world_execution import validate
    programs = {}
    for key,spec,intent in tasks():
        result = Session().submit({'text':prompt(spec,intent)})
        code = result['answer']
        try:
            validate(code,'transform')
        except ValueError:
            code = None
        programs[key] = code
    return programs


def run(root,*,revisions=REVISIONS):
    programs,results = {},{}
    for arm,revision in revisions.items():
        engine = root/(arm+'-engine')
        if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=revision
                or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
            raise ValueError('Changed probe engine')
        source = subprocess.check_output([sys.executable,'-BS',__file__,engine,'--emit'],text=True)
        programs[arm] = json.loads(source)
    sys.path.insert(0,str((root/'candidate-engine/src').resolve()))
    from world_execution import Sandbox
    observed = {}
    with Sandbox() as box:
        for key,spec,intent in tasks():
            rows = {a:'' for a in revisions}
            errors = {a:{} for a in revisions}
            for index,xs in enumerate(inputs()):
                answer = json.loads(json.dumps(expected(*spec,xs)))
                for arm in revisions:
                    code = programs[arm][key]
                    if code is None:
                        rows[arm] += '-'
                        continue
                    trial = code,tuple(xs)
                    if trial not in observed:
                        observed[trial] = box.call(code,'transform',{'args':[xs]})
                    result = observed[trial]
                    if 'value' not in result:
                        errors[arm][index] = result['error']
                        rows[arm] += 'E'
                    else:
                        ok = exact(result['value'],answer) and result['before']==result['after']
                        rows[arm] += '1' if ok else '0'
            results[key] = dict(prompt=prompt(spec,intent),checks=rows,errors=errors)
    score = {}
    for group,condition in [('compositions',False),('reworded',True)]:
        keys = [k for k in results if k.startswith('reworded-')==condition]
        score[group] = dict(total=len(keys))
        for arm in revisions:
            checks = [results[k]['checks'][arm] for k in keys]
            score[group][arm] = dict(solved=sum(row=='1'*20 for row in checks),
                                     submitted=sum('-' not in row for row in checks),
                                     errors=sum(row.count('E') for row in checks))
    return dict(revisions=revisions,score=score,inputs=list(inputs()),calls=len(observed),
                programs=programs,results=results)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--emit',action='store_true')
    args = cli.parse_args()
    print(json.dumps(emit(args.root) if args.emit else run(args.root),indent=2))
