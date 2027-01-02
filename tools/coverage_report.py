"""Join per-item judgments, contrasts and lost capabilities from coverage_trial."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from headline_trial import archived


ROOT = Path(__file__).resolve().parents[1]
METHODS = {
    'geometric_shapes': 'SVG command counts and diagonal heuristic',
    'hyperbaton': 'minimum adjective rank inversions',
    'date_understanding': 'date parser and calendar shifts',
    'formal_fallacies': 'implication reachability with invalid on failed search',
    'disambiguation_qa': 'lexical option ranking',
    'salient_translation_error_detection': 'number, polarity and capitalized token differences',
    'ruin_names': 'word lookup and sentiment scores',
    'snarks': 'sentiment variation and cue words',
    'sports_understanding': 'binary polarity fallback',
    'causal_judgement': 'binary polarity fallback',
    'movie_recommendation': 'article term overlap with zero for missing entries',
}
LIMITS = {
    'snarks':'No grounded intent or contextual contrast',
    'causal_judgement':'No supported causal model for this narrative',
    'movie_recommendation':'Incomplete article coverage',
    'sports_understanding':'Missing biography or activity domain',
    'ruin_names':'No unique dictionary-supported substitution',
}


def read(path):
    return json.loads(path.read_text())


def stats(rows):
    return dict(count=len(rows),correct=sum(v['correct'] for v in rows.values()),
                wrong=sum(v['answer'] is not None and not v['correct'] for v in rows.values()),
                unknown=sum(v['answer'] is None and v['route']!='error' for v in rows.values()),
                errors=sum(v['route']=='error' for v in rows.values()))


def compare(arms):
    old,prior,current = arms.values()
    if not old.keys()==prior.keys()==current.keys():
        raise ValueError('Different evaluation items.')
    def gained(a,b):
        return sorted(k for k in a if not a[k]['correct'] and b[k]['correct'])
    groups = sorted({k.split('/')[0] for k in old})
    by_task = {}
    for task in groups:
        subset = {arm:{k:r for k,r in rows.items() if k.split('/')[0]==task}
                  for arm,rows in arms.items()}
        by_task[task] = {arm:stats(v) for arm,v in subset.items()}
    return dict(summary={arm:stats(v) for arm,v in arms.items()},
                gained=gained(prior,current),lost=gained(current,prior),by_task=by_task)


def audit(folder,out):
    out.mkdir(exist_ok=True,parents=True)
    names = ('old','before','current')
    full = {arm:read(folder/(arm+'-full.json')) for arm in names}
    remaining = {arm:read(folder/(arm+'-remaining.json')) for arm in names}
    data = {arm:r['cases'] for arm,r in full.items()}
    other = {arm:r['cases'] for arm,r in remaining.items()}
    original = archived()['BBH']
    history = read(ROOT/'benchmarks/language-derivations/report.json')
    def historical(label):
        s = history[label]['suites']['BBH']
        return ({k for k,v in original.items() if v}|set(s['gains']))-set(s['losses'])
    old,strict = historical('before'),historical('current')
    losses = old-strict
    if len(losses)!=61 or old!={k for k,r in data['old'].items() if r['correct']}:
        raise ValueError('Historical replay differs from the archived sample.')
    if any(data['before'][k]['correct'] for k in losses):
        raise ValueError('Baseline already solved a historical loss.')
    if data['old'].keys()!=original.keys() or set(other['old'])&original.keys():
        raise ValueError('Wrong split.')
    revisions = {arm:r['revision'] for arm,r in full.items()}
    if any(remaining[k]['revision']!=rev for k,rev in revisions.items()):
        raise ValueError('Mixed revisions.')
    report = dict(revisions=revisions,development=compare(data),remaining=compare(other),
                  probes={},history={})
    current = data['current']
    proofs = read(folder/'current-proofs.json')
    counts = Counter()
    with (out/'losses.csv').open('w',newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['item','old_answer','old_method','old_choice_order_stable',
                         'before_reason','current_answer','current_derivation','current_choice_order_stable',
                         'evidence_or_gap'])
        for k in sorted(losses):
            task = k.split('/')[0]
            prev,now = data['old'][k],current[k]
            if now['correct']:
                counts[task]+=1
                proof = proofs[k]
                evidence = ', '.join(dict.fromkeys(r['field'] for r in proof['observations']))
            else:
                evidence = LIMITS[task]
                if k in proofs:
                    evidence+=' '+str(proofs[k].get('result'))
            writer.writerow([k,prev['answer'],METHODS[task],prev.get('stable'),data['before'][k]['reason'],
                             now['answer'],now['method'] if now['correct'] else '',now.get('stable'),evidence])
    report['history'] = dict(lost=len(losses),restored=sum(counts.values()),
        restored_by_task=dict(counts),old_order_sensitive=sorted(k for k in losses if data['old'][k].get('stable') is False),
        old_binary_fallback=sorted(k for k in losses if data['old'][k]['method']=='binary'),
        outstanding=sorted(k for k in losses if not current[k]['correct']))
    for arm,r in full.items():
        cases = r['probes']
        report['probes'][arm] = dict(count=len(cases),
            expected_unknown=sum(v['expected'] is None for v in cases),
            correct_unknown=sum(v['correct'] and v['expected'] is None for v in cases),
            correct_answers=sum(v['correct'] and v['expected'] is not None for v in cases),
            order_sensitive=[v['id'] for v in cases if not v['stable']],
            missed=[v['id'] for v in cases if not v['correct']])
    # The full replay exposed a task absent from the 276-item development
    # sample. Keep this post-inspection iteration separate from transfer.
    final = read(folder/'final-full.json')
    rest = read(folder/'final-remaining.json')
    if (final['revision']!=rest['revision'] or final['cases']!=current
            or final['probes']!=full['current']['probes'] or other['current'].keys()!=rest['cases'].keys()):
        raise ValueError('Check the follow-up comparison.')
    changes = {k for k,r in rest['cases'].items() if other['current'][k]!=r}
    if len(other['current'])!=6235:
        raise ValueError('Incomplete BBH remainder.')
    report['follow_up'] = dict(revision=final['revision'],
        changed_by_task=dict(Counter(k.split('/')[0] for k in changes)),
        gained=sum(rest['cases'][k]['correct'] and not other['current'][k]['correct'] for k in changes),
        lost=sum(other['current'][k]['correct'] and not rest['cases'][k]['correct'] for k in changes),
        remaining=stats(rest['cases']))
    report['combined'] = {arm:stats({**data[arm],**other[arm]}) for arm in names}
    report['combined']['final'] = stats({**current,**rest['cases']})
    report['development']['reversal'] = {arm:dict(tested=sum('stable' in row for row in rows.values()),
        changed=sum(row.get('stable') is False for row in rows.values())) for arm,rows in data.items()}
    (out/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    audit(args.folder,args.out)
