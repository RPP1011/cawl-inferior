"""Diagnostic only. Suppress the early expression answer on every public prompt."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

from grounding_trial import REVISIONS
from mbpp_grade import pooled_worker, statuses
from plus_grade import DATA_SHA, digest, frozen, isolated_grade, summarize
from plus_run import run


def infer(root):
    engine = root/'candidate-engine'
    sys.path.insert(0,str(engine/'src'))
    import compositional_code
    with patch.object(compositional_code.Search,'generate',lambda search:None):
        run(engine,root/'bypass',protocol={'disable':'Search.generate'})


def pool(root):
    samples = {}
    runs = {}
    for name,folder in [('normal',root/'he/candidate'),('bypass',root/'bypass')]:
        meta,trace,sources = frozen(folder)
        if (meta['commit']!=REVISIONS['candidate'] or meta['count']!=164 or
                meta['deadline_seconds']!=3 or meta.get('protocol')!=(
                    {'disable':'Search.generate'} if name=='bypass' else None)):
            raise ValueError('Unexpected inference protocol')
        keys = {}
        for row in map(json.loads,sources.splitlines()):
            key = row['task_id'],digest(row['solution'])
            samples.setdefault(key,row)
            keys[row['task_id']] = key
        runs[name] = trace,keys
    return runs,samples


def grade(root,path):
    runs,samples = pool(root)
    data = path.read_text()
    if digest(data)!=DATA_SHA:
        raise ValueError('Wrong reference data')
    prompts = {r['task_id']:digest(r['prompt']) for r in map(json.loads,data.splitlines())}
    if any({r['task_id']:r['prompt_sha256'] for r in trace}!=prompts for trace,_ in runs.values()):
        raise ValueError('Mismatched public prompts')
    code = ''.join(json.dumps(v)+'\n' for v in samples.values())
    image,seconds,grades = isolated_grade(data,code,pooled_worker('humaneval'),memory='6g',scratch='3g')
    statuses(grades,samples)
    with (root/'bypass/grades.json').open('x') as f:
        json.dump(dict(image=image,seconds=seconds,grades=grades,sha256=DATA_SHA),f)


def audit(root):
    runs,samples = pool(root)
    record = json.loads((root/'bypass/grades.json').read_text())
    if record['sha256']!=DATA_SHA:
        raise ValueError('Wrong release')
    pairs = statuses(record['grades'],samples)
    report = dict(image=record['image'],seconds=record['seconds'],unique=len(pairs))
    solved = {}
    for name,(trace,keys) in runs.items():
        scores = summarize(trace,{k:pairs[v] for k,v in keys.items()})
        solved[name] = set(scores['passed']['plus'])
        report[name] = dict(submitted=sum(t['submitted'] for t in trace),
            passed={k:len(v) for k,v in scores['passed'].items()},timeouts=scores['timeouts'],
            errors=sum(t['route'].startswith('error/') for t in trace))
    report['plus_recovered'] = sorted(solved['bypass']-solved['normal'])
    report['plus_lost'] = sorted(solved['normal']-solved['bypass'])
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--infer',action='store_true')
    parser.add_argument('--grade',type=Path)
    args = parser.parse_args()
    if args.infer:
        infer(args.root)
    elif args.grade:
        grade(args.root,args.grade)
    else:
        print(json.dumps(audit(args.root),indent=2))
