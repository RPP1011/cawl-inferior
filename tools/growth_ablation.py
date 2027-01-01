"""Test sensitivity to the number of parsed examples in two frozen Python engines.

Inference caps the data passed to Search. Prompt text, cues, routing and signatures
are unchanged. Grading runs in a separate process, pooling identical submissions.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from growth_report import REVISIONS
from mbpp_grade import pooled_worker, statuses
from plus_grade import DATA_SHA, digest, frozen, isolated_grade, summarize
from plus_run import function_names, run

PROTOCOL = dict(dataset='humaneval', intervention='first parsed example only')


def engine_path(root, arm):
    engine = root/('start' if arm=='baseline' else 'candidate-engine')
    commit = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    if commit!=REVISIONS[arm]:
        raise ValueError('Unexpected engine')
    return engine.resolve()


def generate(root, out, arm):
    engine = engine_path(root, arm)
    generate_first(engine,out/arm)


def generate_first(engine,out):
    sys.path.insert(0,str(engine/'src'))
    import compositional_code as code
    original = code.Search.__init__

    def first(self, parsed):
        return original(self, (*parsed[:5], parsed[5][:1], *parsed[6:]))

    with patch.object(code.Search,'__init__',first):
        run(engine,out,protocol=PROTOCOL)


def collect(root, out, *, revisions=REVISIONS):
    samples, runs = {}, {}
    prompts = None
    for condition, folder in [('full',root),('first',out)]:
        for arm, revision in revisions.items():
            meta, trace, lines = frozen(folder/arm)
            expected = PROTOCOL if condition=='first' else None
            if (meta['commit']!=revision or meta.get('protocol')!=expected
                    or meta['count']!=164 or meta['deadline_seconds']!=3):
                raise ValueError('Unexpected protocol')
            current = {r['task_id']:r['prompt_sha256'] for r in trace}
            if prompts is not None and current!=prompts:
                raise ValueError('Mismatched prompts')
            prompts = current
            keys = {}
            for row in map(json.loads,lines.splitlines()):
                key = (row['task_id'],digest(row['solution']))
                samples.setdefault(key,row)
                keys[row['task_id']] = key
            runs[condition,arm] = trace,keys
    return prompts, samples, runs


def grade(root, out, official, *, revisions=REVISIONS):
    prompts, samples, runs = collect(root,out,revisions=revisions)
    data = official.read_text()
    if digest(data)!=DATA_SHA:
        raise ValueError('Wrong reference dataset')
    tasks = {r['task_id']:r for r in map(json.loads,data.splitlines())}
    if {k:digest(t['prompt']) for k,t in tasks.items()}!=prompts:
        raise ValueError('Mismatched prompt projection')
    for trace, keys in runs.values():
        for row in trace:
            tid = row['task_id']
            offered = tasks[tid]['entry_point'] in function_names(samples[keys[tid]]['solution'])
            if row['submitted']!=offered:
                raise ValueError('Incorrect submission flag')
    predictions = ''.join(json.dumps(v)+'\n' for v in samples.values())
    image, seconds, grades = isolated_grade(data,predictions,pooled_worker('humaneval'),
                                           memory='6g',scratch='3g')
    statuses(grades,samples)
    with (out/'grades.json').open('x') as f:
        json.dump(dict(sha256=DATA_SHA,image=image,seconds=seconds,grades=grades),f)
    print(len(samples),'distinct grades in',seconds,'seconds')


def scores(root, out, *, revisions=REVISIONS, compare_prior=True):
    _, samples, runs = collect(root,out,revisions=revisions)
    record = json.loads((out/'grades.json').read_text())
    if record['sha256']!=DATA_SHA:
        raise ValueError('Wrong reference release')
    pairs = statuses(record['grades'],samples)
    result = dict(seconds=record['seconds'],image=record['image'],unique=len(samples))
    passed = {}
    for condition in ('full','first'):
        group = {}
        for arm in revisions:
            trace,keys = runs[condition,arm]
            grades = {k:pairs[v] for k,v in keys.items()}
            score = summarize(trace,grades)
            if score['incomplete']:
                raise ValueError('Missing grades')
            passed[condition,arm] = score['passed']
            group[arm] = dict(submitted=sum(r['submitted'] for r in trace),
                              errors=sum(r['route'].startswith('error/') for r in trace),
                              passed={k:len(v) for k,v in score['passed'].items()},
                              timeouts=score['timeouts'])
            if condition=='full' and compare_prior:
                prior = json.loads((root/arm/'grades.json').read_text())
                if prior['image']!=record['image']:
                    raise ValueError('Different grading images')
                group[arm]['grade_flips'] = [k for k in grades if prior['grades'][k]!=grades[k]]
        for suite in ('base','plus'):
            before,after = [set(passed[condition,a][suite]) for a in revisions]
            group[suite] = dict(gains=sorted(after-before), losses=sorted(before-after),
                                net=len(after)-len(before))
        result[condition] = group
    for suite in ('base','plus'):
        gains = set(result['full'][suite]['gains'])
        result['first'][suite]['original_gains_still_passing'] = sorted(
            gains.intersection(passed['first','candidate'][suite]))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--infer',choices=REVISIONS)
    mode.add_argument('--grade',type=Path)
    args = cli.parse_args()
    if args.infer:
        generate(args.root,args.out,args.infer)
    elif args.grade:
        grade(args.root,args.out,args.grade)
    else:
        print(json.dumps(scores(args.root,args.out),indent=2))
