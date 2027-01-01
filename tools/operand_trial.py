"""Audit whole-input checks with distinct-program grading across three commits."""
import argparse
import json
from pathlib import Path

from mbpp_grade import OFFICIAL, PUBLIC, pool, pooled_worker, statuses
from plus_grade import DATA_SHA, digest, frozen, isolated_grade, summarize
from plus_run import function_names

REVISIONS = {
    "before": "47c15f1ec7befb6f8633a7f070a9e87dbfc06d33",
    "comparisons": "5e1de69ae4162532d5981b36d99083f23fad0901",
    "combined": "5baf551c5ac68c81d4673009e4c72810fab385e0"
}


def human(root,revisions=REVISIONS):
    runs,samples = {},{}
    for arm,revision in revisions.items():
        meta,trace,lines = frozen(root/'he'/arm)
        if (meta['commit']!=revision or meta['count']!=164 or meta.get('protocol')
                or meta['deadline_seconds']!=3):
            raise ValueError('Unexpected HumanEval run')
        keys = {}
        for p in map(json.loads,lines.splitlines()):
            task = p['task_id']
            key = task,digest(p['solution'])
            keys[task] = key
            samples.setdefault(key,p)
        runs[arm] = meta,trace,keys
    return runs,samples


def grade_he(root,official,revisions=REVISIONS):
    runs,samples = human(root,revisions)
    data = official.read_text()
    if digest(data)!=DATA_SHA:
        raise ValueError('Wrong HumanEval+ release')
    tasks = {p['task_id']:p for p in map(json.loads,data.splitlines())}
    for _,trace,keys in runs.values():
        for t in trace:
            task = t['task_id']
            problem = tasks[task]
            functions = function_names(samples[keys[task]]['solution'])
            if (digest(problem['prompt'])!=t['prompt_sha256']
                    or (problem['entry_point'] in functions)!=t['submitted']):
                raise ValueError('Mismatched prompt or submission')
    lines = ''.join(json.dumps(p)+'\n' for p in samples.values())
    image,seconds,grades = isolated_grade(data,lines,pooled_worker('humaneval'))
    statuses(grades,samples)
    with (root/'he/grades.json').open('x') as f:
        json.dump(dict(dataset_sha256=DATA_SHA,seconds=seconds,image=image,grades=grades),f)
    print('Graded',len(grades),'distinct HumanEval pairs in',seconds,'seconds')


def suite(runs,samples,grades):
    pairs = statuses(grades,samples)
    result = dict(unique_pairs=len(pairs))
    _,reference,reference_keys = runs['before']
    passed = {}
    for arm,(meta,trace,keys) in runs.items():
        if not any(meta['model_imports'].get(k) for k in ('relation_flow','flow.binder','rulelab.flow.binder')):
            raise ValueError('Missing engine provenance')
        changed,traces = [],[]
        for t,u in zip(reference,trace,strict=True):
            k = t['task_id']
            if k!=u['task_id'] or t['prompt_sha256']!=u['prompt_sha256']:
                raise ValueError('Unmatched prompts')
            if keys[k]!=reference_keys[k]:
                changed.append(k)
            if t['trace']!=u['trace']:
                traces.append(k)
        score = summarize(trace,{k:pairs[key] for k,key in keys.items()})
        if score['incomplete']:
            raise ValueError('Incomplete grades')
        passed[arm] = set(score['passed']['plus'])
        result[arm] = dict(count=len(trace),submitted=sum(t['submitted'] for t in trace),
            base=len(score['passed']['base']),plus=len(passed[arm]),timeouts=score['timeouts'],
            errors=sum(t['route'].startswith('error/') for t in trace),
            predictions_sha256=meta['hashes']['predictions.jsonl'],
            changed_predictions=changed,changed_traces=traces,
            plus_gains=sorted(passed[arm]-passed['before']),plus_losses=sorted(passed['before']-passed[arm]))
    return result


def report(root,revisions=REVISIONS):
    h = json.loads((root/'he/grades.json').read_text())
    m = json.loads((root/'mbpp/grades.json').read_text())
    if (h['dataset_sha256']!=DATA_SHA or m['dataset_sha256']!=OFFICIAL
            or m['public_sha256']!=PUBLIC or h['image']!=m['image']):
        raise ValueError('Wrong dataset or grader')
    hr,hs = human(root,revisions)
    mr,ms = pool(root/'mbpp',modes=('raw',),revisions=revisions)
    return dict(revisions=revisions,image=h['image'],human=suite(hr,hs,h['grades']),
                mbpp=suite({a:mr['raw',a] for a in revisions},ms,m['grades']))


def walkthrough(root,prompt):
    """Replay public examples only. No test solutions or private checks enter Cawl."""
    import subprocess
    import sys
    engine = root/'combined-engine'
    if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISIONS['combined']
            or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
        raise ValueError('Changed engine')
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    from world_execution import Sandbox
    from relation_algebra import FLAG,NUMBER,seq
    from relation_flow import compile_flow
    from plus_run import check_engine
    runs,samples = human(root)
    task = 'HumanEval/72'
    stages = {}
    for arm,(_,rows,keys) in runs.items():
        r = next(t for t in rows if t['task_id']==task)
        if digest(prompt)!=r['prompt_sha256']:
            raise ValueError('Not the frozen public prompt')
        t = r['trace']
        stages[arm] = dict(code=samples[keys[task]]['solution'],encoding=t['encoding'],
                         construction=t['construction'],policy=t['policy'],
                         derivation=t.get('derivation',[]),review=t['review'])
    session = Session()
    reply = session.submit({'text':prompt})
    if reply['answer']!=stages['combined']['code']:
        raise ValueError('Different prediction')
    states = session.world.tables['synthesis_states'].rows
    examples = session.world.tables['synthesis_examples'].rows
    plan = compile_flow(reply['trace']['encoding']['instruction'],[seq(NUMBER),NUMBER],FLAG,('q','w'))
    if not plan or plan.obligations()!=reply['trace']['review']['obligations']:
        raise ValueError('Different plan')
    check_engine(engine)
    # Inspect how dropping either condition changes the outcomes.
    public = [([1,2],5),([3,2,3],1),([3,2,3],9),([3],5)]
    probes = [([2,2],4),([1,1,2],6),([3,2,3],4),([8],8),([4,1,4],9)]
    omitted = {key:[sub.run(*case) for case in public] for key,sub in plan.alternatives()}
    calls = []
    with Sandbox() as box:
        for i,(xs,w) in enumerate(public+probes):
            history = []
            expected = (all(xs[j]==xs[-j-1] for j in range(len(xs)//2)) and sum(xs)<=w)
            actual = plan.run(xs,w,history=history)
            if actual!=expected:
                raise ValueError('Unexpected local result')
            observed = {}
            for arm in ('before','combined'):
                value = box.call(stages[arm]['code'],'will_it_fly',dict(args=[xs,w]))
                if 'value' not in value or value['before']!=value['after']:
                    raise ValueError('Invalid sandbox execution')
                observed[arm] = value['value']
            if observed['combined']!=actual:
                raise ValueError('Rendered program disagreed with world plan')
            calls.append(dict(public=i<len(public),sequence=xs,limit=w,expected=expected,
                              actual=observed,states=history))
    return dict(task=task,revisions=REVISIONS,stages=stages,examples=examples,
                synthesis_states=states,omitted=omitted,calls=calls)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--grade-he',type=Path)
    action.add_argument('--walk',type=Path,help='Exact public prompt as text')
    action.add_argument('--infer',nargs=2,metavar=('SUITE','ARM'))
    args = cli.parse_args()
    if args.infer:
        from relation_trial import generate
        suite_name,arm = args.infer
        if suite_name not in ('he','mbpp') or arm not in REVISIONS:
            cli.error('Use he or mbpp and a listed arm.')
        generate(args.root,suite_name,arm,revisions=REVISIONS)
    elif args.grade_he:
        grade_he(args.root,args.grade_he)
    elif args.walk:
        print(json.dumps(walkthrough(args.root,args.walk.read_text()),indent=2))
    else:
        print(json.dumps(report(args.root),indent=2))
