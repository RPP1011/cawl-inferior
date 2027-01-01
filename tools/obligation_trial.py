"""Grade frozen public-prompt runs and audit each change of the Python engine."""
import argparse
import json
from pathlib import Path

from growth_ablation import collect
from mbpp_grade import OFFICIAL, PUBLIC, pool, statuses
from plus_grade import DATA_SHA, summarize
from semantic_probes import run
from semantic_trial import generate, grade_he, grade_mbpp, probe_summary


REVISIONS = {
    'baseline':'79d4403198d13f8a61d5629a231705784fd90d63',
    'frontier':'4233564df6374bf244f86f7ea184be2326b2b4f4',
    'flow':'b222f37c3365564ad054f0a7492b4d4b29044f6e',
    'candidate':'a18d3acb42ef2d2327c462e0dac7312d60fcc10a',
}
PAIR = {arm:REVISIONS[arm] for arm in ('baseline','candidate')}


def review_stats(trace):
    reviews = {row['task_id']:row['trace']['review'] for row in trace if 'review' in row['trace']}
    obligations = {}
    for key,review in reviews.items():
        votes = review['disagreement']
        if votes and (len({r['inputs'] for r in votes})!=1 or any(r['labeled'] for r in votes)
                      or len({r['prediction'] for r in votes})<2):
            raise ValueError('Expected conflicting predictions on one unlabeled input')
        if review.get('obligations'):
            obligations[key] = dict(steps=[c['operation'] for c in review['obligations']],
                                    checks=review['checks'],changed=review['changed'])
    return dict(reviewed=len(reviews),multiple=sum(len(r['hypotheses'])>1 for r in reviews.values()),
                disagreement=sum(bool(r['disagreement']) for r in reviews.values()),
                obligations=obligations)


def compare(runs,pairs):
    scores,keys,solved = {},{},{}
    prompts = None
    for arm,(trace,codes) in runs.items():
        current = {r['task_id']:r['prompt_sha256'] for r in trace}
        if (prompts is not None and current!=prompts) or current.keys()!=codes.keys():
            raise ValueError('Mismatched inputs')
        prompts,keys[arm] = current,codes
        stats = summarize(trace,{k:pairs[v] for k,v in codes.items()})
        if stats['incomplete']:
            raise ValueError('Missing judgments')
        solved[arm] = {k:set(v) for k,v in stats['passed'].items()}
        scores[arm] = dict(count=len(trace),submitted=sum(r['submitted'] for r in trace),
                           passes={k:len(v) for k,v in solved[arm].items()},
                           errors=[r['task_id'] for r in trace if r['route'].startswith('error/')],
                           timeouts=stats['timeouts'],review=review_stats(trace))
    changes = {}
    for a,b in [*zip(runs,list(runs)[1:]),tuple(PAIR)]:
        change = dict(predictions=sorted(k for k in keys[a] if keys[a][k]!=keys[b][k]))
        for suite in ('base','plus'):
            before,after = solved[a][suite],solved[b][suite]
            change[suite] = dict(gains=sorted(after-before),losses=sorted(before-after))
        changes[a+'-to-'+b] = change
    return dict(scores=scores,changes=changes)


def audit(root):
    _,hs,hr = collect(root/'he',root/'first',revisions=REVISIONS)
    mr,ms = pool(root/'mbpp',modes=('raw',),revisions=REVISIONS)
    h,m = [json.loads((root/f/'grades.json').read_text()) for f in ('first','mbpp')]
    if (h['sha256']!=DATA_SHA or m['dataset_sha256']!=OFFICIAL or m['public_sha256']!=PUBLIC
            or m['unique_pairs']!=len(ms) or h['image']!=m['image']):
        raise ValueError('Wrong grade manifest or image mismatch')
    hp,mp = statuses(h['grades'],hs),statuses(m['grades'],ms)
    result = dict(revisions=REVISIONS,image=h['image'],unique_programs=dict(human=len(hs),mbpp=len(ms)))
    for condition in ('full','first'):
        result[condition] = compare({arm:hr[condition,arm] for arm in REVISIONS},hp)
    result['mbpp'] = compare({arm:mr['raw',arm][1:] for arm in REVISIONS},mp)
    result['probes'] = probe_summary(root,revisions=PAIR)
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--generate',nargs=2,metavar=('SUITE','ARM'))
    mode.add_argument('--grade-he',type=Path)
    mode.add_argument('--grade-mbpp',action='store_true')
    mode.add_argument('--probes',action='store_true')
    args = cli.parse_args()
    if args.generate:
        generate(args.root,*args.generate,revisions=REVISIONS)
    elif args.grade_he:
        grade_he(args.root/'he',args.root/'first',args.grade_he,revisions=REVISIONS)
    elif args.grade_mbpp:
        mb = args.root/'mbpp'
        grade_mbpp(mb,mb/'grades.json',modes=('raw',),revisions=REVISIONS)
    elif args.probes:
        print(json.dumps(run(args.root,revisions=PAIR),indent=2))
    else:
        print(json.dumps(audit(args.root),indent=2))
