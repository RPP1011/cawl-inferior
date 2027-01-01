"""Reproduce the raw MBPP transfer test or audit the saved HumanEval campaign offline."""
import argparse
import json
from pathlib import Path

from mbpp_grade import OFFICIAL, PUBLIC, grade, pool, statuses
from mbpp_inputs import inputs, sha
from mbpp_report import delta, metric
from plus_compare import repeated
from plus_grade import frozen
from plus_run import run

REVISIONS = {'baseline': '02de544bad7e98ccba1a2f5ab0548a69be7b7f25',
             'candidate': '696342cfa5487f4edf28c99f076c74539687e2db'}


def transfer(root, *, revisions=REVISIONS):
    runs, samples = pool(root, modes=('raw',), revisions=revisions)
    record = json.loads((root/'grades.json').read_text())
    if (record['public_sha256'] != PUBLIC or record['dataset_sha256'] != OFFICIAL
            or record['unique_pairs'] != len(samples)):
        raise ValueError('Wrong grade manifest')
    pairs = statuses(record['grades'], samples)
    results = {k:record[k] for k in ('public_sha256','dataset_sha256','image','seconds','unique_pairs')}
    original = runs['raw','baseline'][1]
    keys, passed = {}, {}
    for arm in revisions:
        meta, trace, keys[arm] = data = runs['raw',arm]
        if any((a['task_id'],a['prompt_sha256']) != (b['task_id'],b['prompt_sha256'])
               for a,b in zip(original,trace,strict=True)):
            raise ValueError('Mismatched MBPP prompts')
        scores = metric(data,pairs)
        passed[arm] = scores['passed']
        submitted = sum(t['submitted'] for t in trace)
        results[arm] = dict(commit=meta['commit'],count=len(trace),submitted=submitted,
                            abstained=len(trace)-submitted,passed={k:len(v) for k,v in passed[arm].items()},
                            pass_at_1=scores['pass_at_1'],predictions_sha256=meta['hashes']['predictions.jsonl'],
                            errors=sum(t['route'].startswith('error/') for t in trace),
                            timeouts=scores['timeouts'],incomplete=scores['incomplete'])
    results['changes'] = {k:delta(v,passed['candidate'][k]) for k,v in passed['baseline'].items()}
    results['changed_predictions'] = sum(keys['baseline'][k]!=keys['candidate'][k] for k in keys['baseline'])
    # Audit baseline drift when previous grades are available. These never
    # supplement or replace a grade from the paired comparison.
    previous = root/'previous-grades.json'
    if previous.exists():
        old = json.loads(previous.read_text())
        if old['sha256'] != OFFICIAL or old['image'] != record['image']:
            raise ValueError('Unmatched earlier MBPP grade')
        original = set(keys['baseline'].values())
        rows = [row for row in old['grades'] if tuple(row[:2]) in original]
        prior = statuses(rows, {k:samples[k] for k in original})
        results['previous_baseline_drift'] = [
            dict(task=key[0],source_sha256=key[1],before=prior[key],now=pairs[key])
            for key in keys['baseline'].values() if prior[key]!=pairs[key]]
    return results


def report(root):
    he = repeated(root/'baseline',root/'candidate',root/'recheck')
    mb = transfer(root/'transfer')
    if he['first']['protocol']['image'] != mb['image']:
        raise ValueError('Mismatched images')
    he['grade_flips'] = {}
    probes = {}
    for arm,commit in REVISIONS.items():
        if he['first'][arm]['commit'] != commit:
            raise ValueError('Unexpected revision')
        one, two = [json.loads((folder/arm/'grades.json').read_text())['grades']
                    for folder in (root,root/'recheck')]
        he['grade_flips'][arm] = [k for k in one if one[k]!=two[k]]
        probes[arm] = json.loads((root/f'probes-{arm}.json').read_text())
        for key, count, trials in [('new',12,24),('previous',8,20)]:
            group = probes[arm][key]
            rows = list(group['results'].values())
            if (group['commit']!=commit or len(rows)!=count or group['total']!=count
                    or any(r['total']!=trials for r in rows)
                    or group['solved']!=sum(r['submitted'] and r['correct']==trials for r in rows)):
                raise ValueError('Incomplete transfer checks')
    traces = {}
    _, records, predictions = frozen(root/'candidate')
    for row, item in zip(records, map(json.loads,predictions.splitlines()),strict=True):
        if row['task_id'] in he['repeated_changes']['plus']['gains']:
            traces[row['task_id']] = dict(trace=row['trace'],solution=item['solution'])
    timing = json.loads((root/'timing.json').read_text())
    for arm in REVISIONS:
        runs = [r for r in timing['runs'] if r['arm']==arm]
        if len(runs)!=4 or any(r['predictions_sha256']!=he['first'][arm]['predictions_sha256'] for r in runs):
            raise ValueError('Timing replays used different samples')
    return dict(humaneval=he,mbpp=mb,probes=probes,timing=timing,gain_traces=traces)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    actions = cli.add_mutually_exclusive_group()
    actions.add_argument('--mbpp-infer', choices=REVISIONS)
    actions.add_argument('--mbpp-grade', action='store_true')
    args = cli.parse_args()
    folder = args.root/'transfer'
    if args.mbpp_infer:
        arm = args.mbpp_infer
        engine = args.root/('start' if arm=='baseline' else 'candidate-engine')
        public = folder/'public.jsonl'
        if sha(public) != PUBLIC:
            raise ValueError('Wrong public MBPP projection')
        run(engine, folder/'raw'/arm, inputs(public,'raw'),
            dict(dataset='mbpp',version='v0.2.0',mode='raw',public_sha256=PUBLIC))
    elif args.mbpp_grade:
        grade(folder,folder/'grades.json',modes=('raw',),revisions=REVISIONS)
    else:
        print(json.dumps(report(args.root),indent=2))
