"""Reproduce the composition trial in an isolated process per suite and policy."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from unittest.mock import patch

from mbpp_grade import grade
from operand_trial import grade_he, report
from relation_trial import FOLDERS, generate
from typed_flow_trial import probe, tables


BASE = '5269eead636115bf972a9095ca229be326a4b7dd'
MODEL = '6b4b168494484bdacdaaab1b64c6746157081cb2'
FULL = {'before':BASE,'refined':MODEL}
POLICIES = {'refined_no_generate':'no_generate', 'refined_typed':'typed',
            'refined_trees':'trees'}
REVISIONS = {**FULL, **dict.fromkeys(POLICIES,MODEL)}


def infer(root,suite,arm):
    # Only the runner alters dispatch. Neither the question nor the benchmark
    # identifier is visible to these switches. Every output is marked for audit.
    policy = POLICIES.get(arm)
    engine = (root/(arm+'-engine')).resolve()
    with ExitStack() as stack:
        if policy:
            sys.path.insert(0,str(engine/'src'))
            from solve import Session  # initialize the same modules as plus_run
            from compositional_code import Search
            from rulelab.planner import Planner
            from synthesis.planner import Planner as Backend
            if policy=='trees':
                # Retain example-directed search. Admit only proposals carrying
                # a checked expression. This includes opaque primitive leaves.
                add,bounded = Search.add,Backend.bounded
                def offer(search,*args,**kwargs):
                    if kwargs.get('program') is not None:
                        return add(search,*args,**kwargs)
                def restrict(backend,search,generate):
                    return bounded(backend,search,lambda s:(p for p in generate(s) if p.program))
                stack.enter_context(patch.object(Search,'add',offer))
                stack.enter_context(patch.object(Backend,'bounded',restrict))
            else:
                stack.enter_context(patch.object(Search,'generate',lambda self:None))
                if policy=='typed':
                    def only_relations(search,backend,reading):
                        return backend.relate(search,reading)
                    stack.enter_context(patch.object(Planner,'search',staticmethod(only_relations)))
        generate(root,suite,arm,revisions=REVISIONS)
        if policy:
            with (root/FOLDERS[suite]/arm/'ablation.json').open('x') as out:
                json.dump(dict(policy=policy,commit=MODEL),out)
                out.write('\n')


def results(root):
    for arm,policy in POLICIES.items():
        for suite in ('he','mbpp/raw'):
            data = json.loads((root/suite/arm/'ablation.json').read_text())
            if data!=dict(policy=policy,commit=MODEL):
                raise ValueError('Wrong search policy')
    data = report(root,REVISIONS)
    data['tables'] = tables(root,FULL)
    for key in ('human','mbpp'):
        for arm in POLICIES:
            passes = data[key]['before']['plus']-len(data[key][arm]['plus_losses'])
            data[key][arm]['retained_baseline'] = passes
    return data


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--probe',choices=FULL)
    action.add_argument('--infer',nargs=2,metavar=('SUITE','ARM'))
    action.add_argument('--grade-he',type=Path)
    action.add_argument('--grade-mbpp',action='store_true')
    args = cli.parse_args()
    root = args.root
    if args.infer:
        suite,arm = args.infer
        if suite not in ('he','mbpp') or arm not in REVISIONS:
            cli.error('Choose he or mbpp and a listed arm')
        infer(root,suite,arm)
    elif args.probe:
        probe(root,args.probe,FULL)
    elif args.grade_he:
        grade_he(root,args.grade_he,REVISIONS)
    elif args.grade_mbpp:
        grade(root/'mbpp',root/'mbpp/grades.json',modes=('raw',),revisions=REVISIONS)
    else:
        print(json.dumps(results(root),indent=2))
