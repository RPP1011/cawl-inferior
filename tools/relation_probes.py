"""Post-freeze transfer probes. Each intent is shown once and checked on 24 new inputs."""
import argparse
import json
from pathlib import Path
from random import Random
import subprocess
import sys

from plus_transfer import run


def tasks():
    return {
        'consensus': ('Count positions with matching readings across all four channels.',
                      lambda *cols:sum(len(set(row))==1 for row in zip(*cols))),
        'collisions': ('How many rows contain four distinct codes? The arguments are columns.',
                       lambda *cols:sum(len(set(row))==4 for row in zip(*cols))),
        'pairwise': ('For each position report whether the observations from both streams agree.',
                     lambda a,b:[x==y for x,y in zip(a,b)]),
        'spread': ('Find the highest sum across corresponding rows. The three arrays are columns.',
                   lambda a,b,c:max(x+y+z for x,y,z in zip(a,b,c))),
        'layout': ('Check whether two label streams have the same repetition pattern.',
                   lambda left,right:all((a==b)==(c==d) for a,c in zip(left,right)
                                         for b,d in zip(left,right))),
        'voltages': ('Return a tuple containing the fourth reading, then the first and second.',
                     lambda a,b,c,d:(d,a,b)),
        'traces': ('Return a tuple with the third channel and the last channel, in that order.',
                   lambda a,b,c,d:(c,d)),
        'masses': ('Find the lowest sum of a row.',
                   lambda rows: min(map(sum,rows))),
        'profile': ('Which row has the lowest sum? Keep the first for ties.',
                    lambda rows:min(rows,key=sum)),
        'weight': ('Return the maximum magnitude of an entry.',
                   lambda xs:max(map(abs,xs))),
        'bias': ('Return the magnitude of the maximum entry.',
                 lambda xs:abs(max(xs))),
        'distance': ('Compute the sum of magnitudes of the measurements.',
                     lambda xs:sum(map(abs,xs))),
        'pressure': ('Count negative measurements.',
                     lambda xs:sum(x<0 for x in xs)),
        'inventory': ('Give the distinct lengths of the labels in order of appearance.',
                      lambda xs:list(dict.fromkeys(map(len,xs)))),
        'buckets': ('Give a histogram of lengths of the labels.',
                    lambda xs:{n:sum(len(x)==n for x in xs) for n in set(map(len,xs))}),
        'tokens': ('Return lengths of words in the line.',
                   lambda text:list(map(len,text.split()))),
    }


def inputs(seed,n):
    rng = Random(seed)
    letters = 'BCDXYZ'
    cols = [[rng.randrange(4) for _ in range(n)] for _ in range(4)]
    if n>2:
        for i,col in enumerate(cols):
            col[0],col[1] = 0,i
    rows = [[rng.randint(-12,12) for _ in range(rng.randint(1,4))] for _ in range(n)]
    labels = [''.join(rng.choices(letters,k=rng.randint(1,6))) for _ in range(n)]
    values = [-21,7]+[rng.randint(-18,20) for _ in range(n)]
    rng.shuffle(values)
    args = list(rng.sample(range(-40,50),4))
    codes = [letters[i] for i in cols[0]]
    if seed%2:
        codes[-1] = 'Z'
    return dict(consensus=cols,collisions=cols,pairwise=cols[:2],spread=cols[:3],
                layout=[cols[0],codes],voltages=args,traces=args,
                masses=[rows],profile=[rows],weight=[values],bias=[values],
                distance=[values],pressure=[values],inventory=[labels],buckets=[labels],
                tokens=['  '.join(labels)])


def prompts():
    result = {}
    samples = inputs(1440,6)
    for name,(intent,fn) in tasks().items():
        args = samples[name]
        call = ', '.join(map(repr,args))
        header = ', '.join('abcd'[:len(args)])
        result[name] = (f'def {name}({header}):\n    """{intent}\n'
                        f'    {name}({call}) == {fn(*args)!r}\n    """')
    return result


def cases():
    for i in range(24):
        examples = inputs(8400+i,i%12+1)
        for name,(_,fn) in tasks().items():
            args = examples[name]
            # The sandbox transports tuple results as arrays and mapping keys as strings.
            expected = json.loads(json.dumps(fn(*args)))
            yield name,args,expected


def exact(got,want):
    if type(got)!=type(want):
        return False
    if type(got) is list:
        return len(got)==len(want) and all(exact(x,y) for x,y in zip(got,want))
    if type(got) is dict:
        return got.keys()==want.keys() and all(exact(got[k],want[k]) for k in got)
    return got==want


def additional():
    for i in range(6):
        examples = inputs(3190+i,i+1)
        signs = [[-8,-3,-2],[-20],[0],[4,4],[0,0,-6],[8,-8]]
        for key in ('weight','bias','distance','pressure'):
            examples[key] = [signs[i]]
        columns = [[i,i,i] for _ in range(4)] if i%2 else [[k,k,k] for k in range(4)]
        for key,width in [('consensus',4),('collisions',4),('pairwise',2),('spread',3)]:
            examples[key] = columns[:width]
        examples['layout'] = [[0,0,1,1], list('zzxx' if i%2 else 'xyyx')]
        examples['masses'] = examples['profile'] = [[[i], [0,i], [i,0]]]
        examples['inventory'] = examples['buckets'] = [['','x','y',''] if i%2 else []]
        examples['tokens'] = ['' if i%2 else ' A\tbb   CCC  ']
        for name,(_,fn) in tasks().items():
            args = examples[name]
            yield name,args,json.loads(json.dumps(fn(*args)))


def emit(engine):
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    from world_execution import validate
    programs = {}
    for k,prompt in prompts().items():
        answer = Session().submit({'text':prompt})['answer']
        try:
            validate(answer,k)
        except ValueError:
            answer = None
        programs[k] = answer
    return programs


def paired(root):
    from relation_trial import REVISIONS
    programs = {}
    for arm,revision in REVISIONS.items():
        engine = root/(arm+'-engine')
        if subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=revision:
            raise ValueError('Unmatched probe engine')
        source = subprocess.check_output([sys.executable,'-BS',__file__,engine,'--emit'],text=True)
        programs[arm] = json.loads(source)
    sys.path.insert(0,str((root/'candidate-engine/src').resolve()))
    from world_execution import Sandbox
    verdicts = {}
    with Sandbox() as box:
        for name,args,expected in [*cases(),*additional()]:
            seen = {}
            for arm,code in programs.items():
                answer = code[name]
                if answer not in seen:
                    if answer is None:
                        seen[answer] = '-'
                    else:
                        result = box.call(answer,name,{'args':args})
                        seen[answer] = ('E' if 'value' not in result else
                            '1' if exact(result['value'],expected) and result['before']==result['after'] else '0')
                rows = verdicts.setdefault(arm,{})
                rows[name] = rows.get(name,'') + seen[answer]
    return {arm:dict(commit=REVISIONS[arm],programs=programs[arm],checks=checks,
                     original_solved=sum(v[:24]=='1'*24 for v in checks.values()),
                     solved=sum(v=='1'*30 for v in checks.values()),total=len(checks))
            for arm,checks in verdicts.items()}


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('engine',type=Path)
    cli.add_argument('--emit',action='store_true')
    cli.add_argument('--paired',action='store_true')
    args = cli.parse_args()
    result = (paired(args.engine) if args.paired else emit(args.engine) if args.emit
              else run(args.engine,prompts(),cases,matches=exact))
    print(json.dumps(result,indent=2))
