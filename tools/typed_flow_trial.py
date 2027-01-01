"""Paired expression diagnostics on new table queries and the existing EvalPlus protocols."""
import argparse
import itertools
import json
from pathlib import Path
import statistics
import subprocess
import sys

from mbpp_grade import grade
from operand_trial import grade_he, report
from plus_run import check_engine


REVISIONS = {'before':'8a687fde048a884e32677cd7253d051086259d82',
             'typed':'0ceefd217a443fb7fadf74d70b63ab1d8742177f',
             'checked':'5f60d93ac2892e5b120e8f62043b392f0f3e519c',
             'integrated':'ad3818f8d0959760aae018ea725fcaae885d359f',
             'bound':'5710acb2d284814236fe880c7f3bfe0113c2b211'}
RULELAB = {'before':'aa0eafc1b59840ad71d7d77ec822007750020c31',
           'interpreted':'b72021911c15e00bba9334286802a1178d12ad27'}
INTERPRETATIONS = {'before':'82f6945b10ab70fdea6bd6eed1d49bf9117ca413',
                   'atom':'9fccf6b3a7fecb10b378a02ed154f96d1815b3fe',
                   'layout':'61a04b7a8dc7892cc835912110aff28d50005133',
                   'refined':'6e23ccc8ce7095fa5d9db6e662297620f31580e2'}
# Authored after freezing before and typed. The subsequent revisions
# followed failure analysis. No labels go to the model.
CASES = ([5,-6,3,2],[-2,4,-1,-3],[2,3,4,1],[-4,0,2,1],[3,-1,2,-1])
PROBES = [
    ('Cube of the total','number',lambda x:sum(x)**3),
    ('Total of cubes','number',lambda x:sum(v**3 for v in x)),
    ('Average of absolute values then square','number',lambda x:statistics.mean(map(abs,x))**2),
    ('Magnitude of the average then cube','number',lambda x:abs(statistics.mean(x))**3),
    ('Running product of absolute values','sequence',lambda x:list(itertools.accumulate(map(abs,x),int.__mul__))),
    ('Absolute values of running products','sequence',lambda x:list(map(abs,itertools.accumulate(x,int.__mul__)))),
    ('Running minimum of cumulative sums','sequence',lambda x:list(itertools.accumulate(itertools.accumulate(x),min))),
    ('Cumulative sums of running minima','sequence',lambda x:list(itertools.accumulate(itertools.accumulate(x,min)))),
    ('Total of the last two running sums','number',lambda x:sum(list(itertools.accumulate(x))[-2:])),
    ('Running sums of the last two values','sequence',lambda x:list(itertools.accumulate(x[-2:]))),
    ('Is the maximum of squares greater than the square of the maximum?','flag',
        lambda x:max(v*v for v in x)>max(x)**2),
    ('Is the absolute value of the total less than the total of absolute values?','flag',
        lambda x:abs(sum(x))<sum(map(abs,x))),
    ('Average of the cubes of positive values','number',lambda x:statistics.mean(v**3 for v in x if v>0)),
    ('Population variance of squares','number',lambda x:statistics.pvariance(v*v for v in x)),
    ('Square of the population standard deviation','number',lambda x:statistics.pstdev(x)**2),
    ('Running average of cubes','sequence',lambda x:[statistics.mean(v**3 for v in x[:i]) for i in range(1,len(x)+1)]),
]


def probe(root,arm,revisions=REVISIONS):
    engine = (root/(arm+'-engine')).resolve()
    def git(*args):
        return subprocess.check_output(['git','-C',engine,*args],text=True).strip()
    if git('rev-parse','HEAD')!=revisions[arm] or git('status','--porcelain','--','src'):
        raise ValueError('Changed engine')
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    if (engine/'src/rulelab/discovery/support.py').exists():
        from rulelab.discovery.support import equal
    else:
        from compositional_code import equal
    records = []
    for intent,goal,fn in PROBES:
        for xs in CASES:
            spec = dict(intent=intent,goal=goal,fields=['value'])
            spec['from'] = 'signals'
            reply = Session().submit({'world':dict(observe={'signals':[{'value':v} for v in xs]},
                                                   relation=spec)})
            actual,expected = reply['answer'],fn(xs)
            records.append(dict(intent=intent,goal=goal,signals=xs,answer=actual,expected=expected,
                                correct=equal(actual,expected),steps=reply.get('chosen'),
                                obligations=reply.get('obligations',[])))
    if not {'relation_flow','flow.binder','rulelab.flow.binder'}.intersection(check_engine(engine)):
        raise ValueError('Missing Flow')
    with (root/(arm+'-tables.json')).open('x') as f:
        json.dump(dict(revision=revisions[arm],records=records),f,indent=2)


def tables(root,revisions=REVISIONS):
    from math import isclose
    def same(a,b):
        if type(a) is list and type(b) is list:
            return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
        if type(a) in (int,float) and type(b) in (int,float):
            return isclose(a,b,rel_tol=1e-8,abs_tol=1e-8)
        return type(a) is type(b) and a==b
    result = {}
    for arm,revision in revisions.items():
        data = json.loads((root/(arm+'-tables.json')).read_text())
        if data['revision']!=revision:
            raise ValueError('Wrong revision')
        counts = dict.fromkeys((t for t,_,_ in PROBES),0)
        abstentions = 0
        cases = ((t,g,xs,fn(xs)) for t,g,fn in PROBES for xs in CASES)
        for r,(t,g,xs,expected) in zip(data['records'],cases,strict=True):
            if ((r['intent'],r['goal'],r['signals'])!=(t,g,xs) or not same(r['expected'],expected)
                    or r['correct']!=same(r['answer'],expected)):
                raise ValueError('Mismatched probe')
            counts[t] += int(r['correct'])
            abstentions += int(r['answer'] is None)
        result[arm] = dict(total=len(data['records']),correct=sum(counts.values()),abstentions=abstentions,
                           complete=sum(n==len(CASES) for n in counts.values()),by_prompt=counts)
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    trial = cli.add_mutually_exclusive_group()
    trial.add_argument('--rulelab',action='store_true',help='Compare the two RuleLab execution revisions')
    trial.add_argument('--interpretations',action='store_true',help='Compare binding and order alternatives')
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--probe',choices=sorted(REVISIONS.keys() | RULELAB.keys() | INTERPRETATIONS.keys()))
    action.add_argument('--infer',nargs=2,metavar=('SUITE','ARM'))
    action.add_argument('--grade-he',type=Path)
    action.add_argument('--grade-mbpp',action='store_true')
    args = cli.parse_args()
    root = args.root
    revisions = INTERPRETATIONS if args.interpretations else RULELAB if args.rulelab else REVISIONS
    if args.probe:
        if args.probe not in revisions:
            cli.error('Choose a revision from the selected trial')
        probe(root,args.probe,revisions)
    elif args.infer:
        from relation_trial import generate
        suite,arm = args.infer
        if suite not in ('he','mbpp') or arm not in revisions:
            cli.error('Use he or mbpp and a listed arm')
        generate(root,suite,arm,revisions=revisions)
    elif args.grade_he:
        grade_he(root,args.grade_he,revisions)
    elif args.grade_mbpp:
        grade(root/'mbpp',root/'mbpp/grades.json',modes=('raw',),revisions=revisions)
    else:
        print(json.dumps(dict(**report(root,revisions),tables=tables(root,revisions)),indent=2))
