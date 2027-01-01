"""Matched EvalPlus trial of the learned typed relation planner."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from growth_ablation import generate_first, grade as grade_he, scores
from growth_report import transfer
from mbpp_grade import PUBLIC, grade as grade_mbpp
from mbpp_inputs import inputs, sha
from plus_grade import frozen
from plus_run import run


REVISIONS = {
    'baseline':'02b0e5bfa21ac32f0eca34d42d89e9d77e098e4e',
    'candidate':'598930ed3260372cc20299e3a6afa5fd6a9767a3',
}
FOLDERS = {'he':'he', 'first':'first', 'mbpp':'mbpp/raw'}


def generate(root,suite,arm,*,revisions=REVISIONS):
    engine = root/(arm+'-engine')
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    if revision!=revisions[arm]:
        raise ValueError('Wrong engine')
    dest = root/FOLDERS[suite]/arm
    if suite=='he':
        run(engine,dest)
    elif suite=='first':
        generate_first(engine.resolve(),dest)
    else:
        public = root/'mbpp/public.jsonl'
        if sha(public)!=PUBLIC:
            raise ValueError('Wrong public projection')
        run(engine,dest,inputs(public,'raw'),
            dict(dataset='mbpp',version='v0.2.0',mode='raw',public_sha256=PUBLIC))


def compare(folder):
    before,after = [frozen(folder/a) for a in REVISIONS]
    outcomes = Counter()
    additions = {}
    for a,b in zip(before[1],after[1],strict=True):
        if a['task_id']!=b['task_id'] or a['prompt_sha256']!=b['prompt_sha256']:
            raise ValueError('Prompt mismatch')
        if a['submitted'] and (not b['submitted'] or a['reply_sha256']!=b['reply_sha256']):
            raise ValueError('Existing submission changed')
        trace = b['trace']
        if trace.get('policy')=='relations':
            outcomes['checked_requests'] += 1
            outcomes['checked_plans'] += trace['considered']
            outcomes['no_match'] += trace['exact']==0
            outcomes['tie'] += len(trace['finalists'])>1
        if b['submitted'] and not a['submitted']:
            if trace.get('policy')!='relations' or not trace.get('chosen'):
                raise ValueError('Unattributed gain in coverage')
            additions[b['task_id']] = trace['chosen']
    return dict(arms={a:dict(elapsed=m['elapsed'],hashes=m['hashes'],counts=m['counts'])
                      for a,(m,_,_) in zip(REVISIONS,(before,after))},
                relation_search=dict(outcomes),new_submissions=additions)


def report(root):
    he = scores(root/'he',root/'first',revisions=REVISIONS,compare_prior=False)
    mbpp = transfer(root/'mbpp',revisions=REVISIONS)
    if he['image']!=mbpp['image']:
        raise ValueError('Grader image mismatch')
    evidence = {k:compare(root/v) for k,v in FOLDERS.items()}
    result = dict(revisions=REVISIONS,human=he,mbpp=mbpp,evidence=evidence)
    if (root/'probes-candidate.json').exists():
        probes = {arm:json.loads((root/f'probes-{arm}.json').read_text()) for arm in REVISIONS}
        for arm,r in probes.items():
            if (r['commit']!=REVISIONS[arm] or r['results'].keys()!=probes['baseline']['results'].keys()
                    or any(v['total']!=24 for v in r['results'].values())
                    or r['solved']!=sum(x['correct']==24 for x in r['results'].values())):
                raise ValueError('Inconsistent probe record')
        result['initial_unpaired'] = probes
    if (root/'paired-probes.json').exists():
        paired = json.loads((root/'paired-probes.json').read_text())
        for arm,revision in REVISIONS.items():
            p = paired[arm]
            checks = p['checks']
            if (p['commit']!=revision or set(checks)!=set(p['programs']) or len(checks)!=16
                    or any(len(v)!=30 or set(v)-set('01-E') for v in checks.values())
                    or p['solved']!=sum(v=='1'*30 for v in checks.values())
                    or p['original_solved']!=sum(v[:24]=='1'*24 for v in checks.values())):
                raise ValueError('Mismatched probe statuses')
        a,b = paired['baseline'],paired['candidate']
        for k,source in a['programs'].items():
            if source==b['programs'][k] and a['checks'][k]!=b['checks'][k]:
                raise ValueError('Unequal verdicts on identical programs')
        result['paired_probes'] = paired
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--generate',nargs=2,metavar=('SUITE','ARM'))
    mode.add_argument('--grade-he',type=Path)
    mode.add_argument('--grade-mbpp',action='store_true')
    args = cli.parse_args()
    if args.generate:
        generate(args.root,*args.generate)
    elif args.grade_he:
        grade_he(args.root/'he',args.root/'first',args.grade_he,revisions=REVISIONS)
    elif args.grade_mbpp:
        mb = args.root/'mbpp'
        grade_mbpp(mb,mb/'grades.json',modes=('raw',),revisions=REVISIONS)
    else:
        print(json.dumps(report(args.root),indent=2))
