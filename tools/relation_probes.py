"""Post-freeze transfer probes. Each intent is shown once and checked on 24 new inputs."""
import argparse
import json
from pathlib import Path
from random import Random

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


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('engine',type=Path)
    print(json.dumps(run(cli.parse_args().engine,prompts(),cases,matches=exact),indent=2))
