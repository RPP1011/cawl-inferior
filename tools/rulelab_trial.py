"""Reproduce RuleLab consolidation and replay submitted programs on prompt evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from mbpp_grade import grade
from mbpp_inputs import inputs
from operand_trial import grade_he, report
from plus_grade import digest, frozen
from plus_run import check_engine
from relation_trial import FOLDERS, generate
from typed_flow_trial import probe, tables


REVISIONS = {
    'before':'47e1e01d393db3e71a70b6d39afd7a8b8583efac',
    'refined':'06a0c4d36765e2edafdb5fe54920797cf561a53c',
}
SUITES = ('he','mbpp')
LEGACY = {'flow','relations','synthesis','compositional_code','operator_policy',
          'key_programs','world_construction'}


def replay(root,arm='refined',revisions=REVISIONS,*,details=False):
    """Check surviving plans after enumeration, with no access to grader inputs."""
    engine = (root/f'{arm}-engine').resolve()
    def git(*args):
        return subprocess.check_output(['git','-C',engine,*args],text=True).strip()
    if git('rev-parse','HEAD')!=revisions[arm] or git('status','--porcelain','--','src'):
        raise ValueError('Wrong engine')
    sys.path.insert(0,str(engine/'src'))
    from base_data import rows
    from rulelab.flow.expression import Flow
    from rulelab.planner import Planner
    from rulelab.verification import assess
    prompts = {'he':rows('humanevalplus',['task_id','prompt']),
               'mbpp':inputs(root/'mbpp/public.jsonl','raw')}
    evidence = {}
    for key in SUITES:
        meta,trace,_ = frozen(root/FOLDERS[key]/arm)
        if meta['commit']!=revisions[arm]:
            raise ValueError('Wrong inference revision')
        results = evidence[key] = []
        for row,turn in zip(prompts[key],trace,strict=True):
            if row['task_id']!=turn['task_id'] or digest(row['prompt'])!=turn['prompt_sha256']:
                raise ValueError('Changed input')
            if not turn['submitted']:
                continue
            planner = Planner()
            answer = planner.solve_text(row['prompt'])
            plan = planner.selected
            if not isinstance(plan,Flow) or not answer or digest(answer)!=turn['reply_sha256']:
                raise ValueError('Direct and session answers differ on '+turn['task_id'])
            if plan.root.describe()[:512]!=turn['trace']['rulelab']['expression']:
                raise ValueError('Different recorded program')
            # Reconstruct only public observations, then replay once the generator
            # has returned. This catches closures that refer to a later iteration.
            from rulelab.interpreter import python_request
            from rulelab.python import parse_prompt
            text,parsed = python_request(row['prompt'])
            cases = (parsed or parse_prompt(text))[5]
            result = assess(plan.run,cases)
            if result['matched']!=len(cases) or len(cases)!=turn['trace']['examples']:
                raise ValueError('Plan no longer reproduces its evidence on '+turn['task_id'])
            primitives = [node for node in plan.root.walk() if node.primitive]
            single = bool(plan.root.primitive and all(n.op=='argument' for n in plan.root.children))
            results.append(dict(task=turn['task_id'],examples=len(cases),
                                form='single primitive' if single else 'mixed' if primitives else 'algebra',
                                unknown_output=plan.root.type.kind=='unknown'))
            if details:
                results[-1].update(nodes=[node.op for node in plan.root.walk()],
                                   expression=plan.root.describe(),primitives=len(primitives),
                                   spellings=[digest(node.primitive.spelling) for node in primitives])
    if LEGACY.intersection(m.split('.')[0] for m in check_engine(engine)):
        raise ValueError('Imported a retired module')
    return dict(revision=revisions[arm],programs=evidence)


def results(root):
    scores = report(root,REVISIONS)
    data = json.loads((root/'replay.json').read_text())
    if data['revision']!=REVISIONS['refined']:
        raise ValueError('Changed replay revision')
    out = dict(revisions=REVISIONS,image=scores['image'])
    previous = Path(__file__).resolve().parents[1]/'benchmarks/composition/dependencies.json'
    dependencies = json.loads(previous.read_text())
    for suite,key in zip(SUITES,('human','mbpp')):
        result = out[key] = {}
        for arm in REVISIONS:
            meta,trace,_ = frozen(root/FOLDERS[suite]/arm)
            submits = [r for r in trace if r['submitted']]
            result[arm] = {k:v for k,v in scores[key][arm].items() if k!='changed_traces'}
            result[arm].update(inference_seconds=meta['elapsed'],
                traced=sum(bool(r['trace'].get('rulelab',{}).get('expression')) for r in submits))
        plans = data['programs'][suite]
        if [p['task'] for p in plans]!=[r['task_id'] for r in submits]:
            raise ValueError('Replay coverage mismatch')
        result['replay'] = dict(forms=dict(Counter(p['form'] for p in plans)),
            without_examples=sum(not p['examples'] for p in plans),
            unknown_outputs=sum(p['unknown_output'] for p in plans),
            public_examples=sum(p['examples'] for p in plans))
        # These cohorts are used only in reporting, after grading is complete.
        prior = dependencies[suite]
        needed_search = set(prior['refined_typed']['lost'])
        needed_tree = needed_search.intersection(prior['refined_trees']['lost'])
        for group,tasks in [('prior_search',needed_search),('prior_untyped',needed_tree)]:
            forms = Counter(p['form'] for p in plans if p['task'] in tasks)
            result[group] = dict(count=len(tasks),forms=dict(forms),
                lost=sorted(tasks.intersection(result['refined']['plus_losses'])))
    out['tables'] = {a:{k:v for k,v in row.items() if k!='by_prompt'}
                     for a,row in tables(root,REVISIONS).items()}
    checks = json.loads((root/'contrasts.json').read_text())
    if checks['revisions']!=REVISIONS:
        raise ValueError('Changed contrast revision')
    out['contrasts'] = checks['summary']
    repeat = root/'recheck.json'
    if repeat.exists():
        other = json.loads(repeat.read_text())
        for field in ('programs','revisions','numbers','labels'):
            if other[field]!=checks[field]:
                raise ValueError('Changed '+field+' in contrast repeat')
        out['contrast_executions'] = {}
        for label,run in [('first',checks),('repeat',other)]:
            counts = {}
            for arm in REVISIONS:
                states = Counter(''.join(v['checks'][arm] for v in run['checks'].values()))
                counts[arm] = dict(total=sum(states.values()),correct=states['1'],
                                   errors={k:r['errors'][arm] for k,r in run['checks'].items()
                                           if arm in r['errors']})
            out['contrast_executions'][label] = counts
    return out


def main(revisions=REVISIONS,summary=results,*,details=False,description=__doc__):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument('root',type=Path)
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--infer',nargs=2,metavar=('SUITE','ARM'))
    action.add_argument('--probe',choices=revisions)
    if details:
        action.add_argument('--replay',choices=revisions)
    else:
        action.add_argument('--replay',action='store_true')
    action.add_argument('--contrasts',action='store_true')
    action.add_argument('--grade-he',type=Path)
    action.add_argument('--grade-mbpp',action='store_true')
    args = cli.parse_args()
    root = args.root
    if args.infer:
        suite,arm = args.infer
        if suite not in SUITES or arm not in revisions:
            cli.error('Expected he or mbpp, then before or refined')
        generate(root,suite,arm,revisions=revisions)
    elif args.probe:
        probe(root,args.probe,revisions)
    elif args.replay:
        arm = args.replay if details else 'refined'
        print(json.dumps(replay(root,arm,revisions,details=details),indent=2))
    elif args.contrasts:
        from interpretation_probes import run
        print(json.dumps(run(root,revisions=revisions),indent=2))
    elif args.grade_he:
        grade_he(root,args.grade_he,revisions)
    elif args.grade_mbpp:
        grade(root/'mbpp',root/'mbpp/grades.json',modes=('raw',),revisions=revisions)
    else:
        print(json.dumps(summary(root),indent=2))


if __name__=='__main__':
    main()
