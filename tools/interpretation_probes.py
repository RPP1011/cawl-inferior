"""Contrast labels while holding the wording, function name and input fixed."""
import argparse
from itertools import product
import json
import math
from pathlib import Path
from random import Random
import subprocess
import sys

from relation_probes import exact
from typed_flow_trial import INTERPRETATIONS


def grouped(width,predicate,layout,xs):
    count = 0
    for indices in product(range(len(xs)),repeat=width):
        if len(set(indices))!=width:
            continue
        if layout=='sets' and list(indices)!=sorted(indices):
            continue
        if layout=='neighbors' and any(b!=a+1 for a,b in zip(indices,indices[1:])):
            continue
        count += predicate([xs[i] for i in indices])
    return count


def scan(op,xs):
    return [op(xs[:i+1]) for i in range(len(xs))]


def tasks():
    for key,text,width,test in (
            ('labels','How many pairs contain identical values?',2,lambda g:g[0]==g[1]),
            ('diversity','Count triples with all different entries.',3,lambda g:len(set(g))==3),
            ('sign','How many pairs have a positive product?',2,lambda g:math.prod(g)>0),
            ('average','Count triples whose average is negative.',3,lambda g:sum(g)<0),
            ('total','How many quadruples have an odd total?',4,lambda g:sum(g)%2==1),
            ('bits','Count triples whose exclusive or is even.',3,lambda g:(g[0]^g[1]^g[2])%2==0)):
        yield key,text,{k:lambda xs,k=k,w=width,p=test:grouped(w,p,k,xs)
                        for k in ('sets','orders','neighbors')}
    for key,text,a,b in (
            ('floor','Running minimum cumulative sum.',min,sum),
            ('accumulate','Running product running total.',math.prod,sum),
            ('bottom','Running minimum cumulative product.',min,math.prod),
            ('peak','Running maximum running product.',max,math.prod)):
        yield key,text,{'forward':lambda xs,a=a,b=b:scan(b,scan(a,xs)),
                        'reverse':lambda xs,a=a,b=b:scan(a,scan(b,xs))}


def questions():
    for key,text,functions in tasks():
        # One deliberately separating example per family, shared by all readings.
        xs = ['m','t','m','k','m','k'] if key in ('labels','diversity') else [-2,5,3,-4,2,-1]
        outputs = [f(xs) for f in functions.values()]
        if len(set(map(repr,outputs)))!=len(functions):
            raise ValueError('Non-distinguishing example for '+key)
        for reading,fn in functions.items():
            prompt = f'def metric(xs):\n    """{text}\n    metric({xs!r}) == {fn(xs)!r}\n    """'
            yield key+'-'+reading,prompt,fn


def inputs(labels):
    rng = Random(98871)
    values = 'sxyz' if labels else range(-4,5)
    return [rng.choices(values,k=i%8) for i in range(24)]


def generate(engine):
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    return {key:r['answer'] if (r:=Session().submit({'text':text}))['source']=='code' else None
            for key,text,_ in questions()}


def run(root,revisions=INTERPRETATIONS):
    programs = {}
    for arm,revision in revisions.items():
        engine = root/(arm+'-engine')
        if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=revision
                or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
            raise ValueError('Changed engine')
        programs[arm] = json.loads(subprocess.check_output([sys.executable,'-BS',__file__,engine,'--emit']))
    sys.path.insert(0,str((root/'refined-engine/src').resolve()))
    from world_execution import Sandbox
    checks,cache = {},{}
    with Sandbox() as sandbox:
        for key,prompt,fn in questions():
            cases = inputs(key.startswith(('labels-','diversity-')))
            results,errors = {},{}
            for arm,program in programs.items():
                code = program[key]
                if code is None:
                    results[arm] = '-'*len(cases)
                    continue
                status = ''
                for i,xs in enumerate(cases):
                    k = code,tuple(xs)
                    if k not in cache:
                        cache[k] = sandbox.call(code,'metric',{'args':[xs]})
                    r = cache[k]
                    if 'error' in r:
                        errors.setdefault(arm,{})[i] = r['error']
                    ok = 'value' in r and exact(r['value'],fn(xs)) and r['before']==r['after']
                    status += '1' if ok else 'E' if 'error' in r else '0'
                results[arm] = status
            checks[key] = dict(prompt=prompt,checks=results,errors=errors)
    summary = {}
    for variable,suffixes in [('order',('-forward','-reverse')),('layout',('-sets','-orders','-neighbors'))]:
        rows = [r['checks'] for k,r in checks.items() if k.endswith(suffixes)]
        summary[variable] = dict(total=len(rows),**{
            arm:dict(solved=sum(r[arm]=='1'*24 for r in rows),submitted=sum('-' not in r[arm] for r in rows))
            for arm in programs})
    return dict(revisions=revisions,summary=summary,checks=checks,programs=programs,
                numbers=inputs(False),labels=inputs(True))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--emit',action='store_true')
    cli.add_argument('--composition',action='store_true')
    args = cli.parse_args()
    if args.composition:
        from composition_trial import FULL
        print(json.dumps(run(args.root,FULL),indent=2))
    else:
        print(json.dumps(generate(args.root) if args.emit else run(args.root),indent=2))
