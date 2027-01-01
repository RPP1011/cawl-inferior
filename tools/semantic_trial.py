"""Reproduce or audit the paired semantic-goal evaluation."""
import argparse
import json
from pathlib import Path

from growth_ablation import grade as grade_he, scores
from growth_report import transfer
from mbpp_grade import grade as grade_mbpp
from plus_grade import frozen
from relation_trial import FOLDERS, generate

REVISIONS = {
    'baseline':'71d6983377c5d3933edcd746ee1b5ea0be82ae39',
    'candidate':'2fc084815099bbfed397cb6b8788b37fecd21c17',
}


def changes(folder,*,revisions=REVISIONS):
    runs = [frozen(folder/k) for k in revisions]
    out = {}
    for left, right in zip(*(r[1] for r in runs),strict=True):
        if (left['task_id'],left['prompt_sha256'])!=(right['task_id'],right['prompt_sha256']):
            raise ValueError('Different public inputs')
        if (left['submitted'] or right['submitted']) and left['reply_sha256']!=right['reply_sha256']:
            t = right['trace']
            out[left['task_id']] = dict(submitted=[left['submitted'],right['submitted']],
                before=left['trace'].get('chosen'), after=t.get('chosen'),
                requirements=t.get('requirements'), rejected=t.get('rejected_matches',[]))
    return dict(changed=out,hashes={arm:r[0]['hashes'] for arm,r in zip(revisions,runs)})


def probe_summary(root,*,revisions=REVISIONS):
    """Count complete solves and flag differences between paired executions."""
    records = [json.loads((root/name).read_text()) for name in ('probes.json','probes-confirm.json')]
    first,second = records
    if (any(r['revisions']!=revisions for r in records) or
            first['inputs']!=second['inputs'] or len(first['inputs'])!=20 or
            first['programs']!=second['programs'] or first['results'].keys()!=second['results'].keys()):
        raise ValueError('Different probe programs, inputs or tasks')
    groups = {}
    for name,reworded,n in [('compositions',False,63),('reworded',True,18)]:
        keys = [k for k in first['results'] if k.startswith('reworded-')==reworded]
        if len(keys)!=n:
            raise ValueError('Missing probes')
        group = groups[name] = dict(total=n)
        for arm in revisions:
            solved = []
            checks = []
            for r in records:
                rows = {k:r['results'][k]['checks'][arm] for k in keys}
                for k,v in rows.items():
                    if (len(v)!=20 or set(v)-set('01-E') or
                            (v=='-'*20)!=(r['programs'][arm][k] is None)):
                        raise ValueError('Malformed check')
                checks.append(rows)
                solved.append({k for k,v in rows.items() if v=='1'*20})
            group[arm] = dict(solved=list(map(len,solved)),both=len(set.intersection(*solved)),
                              unstable=sorted(k for k in keys if checks[0][k]!=checks[1][k]))
    return groups


def report(root,*,revisions=REVISIONS):
    he = scores(root/'he',root/'first',revisions=revisions,compare_prior=False)
    mbpp = transfer(root/'mbpp',revisions=revisions)
    if he['image']!=mbpp['image']:
        raise ValueError('Mismatched grader')
    evidence = {k:changes(root/path,revisions=revisions) for k,path in FOLDERS.items()}
    if len(evidence['mbpp']['changed'])!=mbpp['changed_predictions']:
        raise ValueError('Submission changes do not match the grade manifest')
    result = dict(revisions=revisions,human=he,mbpp=mbpp,evidence=evidence)
    if (root/'probes.json').exists():
        result['probes'] = probe_summary(root,revisions=revisions)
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
        generate(args.root,*args.generate,revisions=REVISIONS)
    elif args.grade_he:
        grade_he(args.root/'he',args.root/'first',args.grade_he,revisions=REVISIONS)
    elif args.grade_mbpp:
        mb = args.root/'mbpp'
        grade_mbpp(mb,mb/'grades.json',modes=('raw',),revisions=REVISIONS)
    else:
        print(json.dumps(report(args.root),indent=2))
