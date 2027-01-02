"""Validate paired BBH outcomes and summarize the WordNet interaction trial."""
import argparse
from collections import Counter
from pathlib import Path
import json


def status(row):
    if row['correct']:
        return 'correct'
    return 'abstain' if row['answer'] is None else 'wrong'


def score(rows):
    return dict(Counter(map(status,rows)))


def summary(folder):
    def read(name):
        return json.loads((folder/(name+'.json')).read_text())
    result = {}
    for arm,commit in [('before','5b580a2'),('current','88abd8e'),('guarded','4a76df0')]:
        core = read(arm+'-full')
        rest = read(arm+'-remaining')
        revision = core['revision']
        cases = core['cases']|rest['cases']
        if (rest['revision']!=revision or not revision.startswith(commit) or
                len(core['cases'])!=276 or len(rest['cases'])!=6235 or len(cases)!=6511 or
                any(r['method']=='error' for r in cases.values())):
            raise ValueError('Unexpected revision, incomplete replay or engine error')
        result[arm] = record = dict(revision=revision,overall=score(cases.values()),
                                  archived=score(core['cases'].values()),prior_probes=score(core['probes']))
        if arm=='before':
            baseline = cases
            continue
        if cases.keys()!=baseline.keys():
            raise ValueError('Different BBH items')
        record['changed_answers'] = dict(Counter(
            k.split('/')[0]+' '+status(baseline[k])+' to '+status(v)
            for k,v in cases.items() if v['answer']!=baseline[k]['answer']))
        trial = read('ablation' if arm=='current' else 'guarded-ablation')
        ids = {k for k in cases if k.startswith(('object_counting/','hyperbaton/'))}
        if trial['revision']!=revision or len(ids)!=500:
            raise ValueError('Wrong ablation trial')
        record['ablations'] = {}
        for mode,row in trial['arms'].items():
            subset = row['cases']
            probes = row['probes']
            if subset.keys()!=ids or len(probes)!=25:
                raise ValueError('Missing items')
            if mode=='enabled' and any(subset[k][key]!=cases[k][key] for k in ids
                                       for key in ('answer','correct')):
                raise ValueError('Focused and full replays disagree')
            record['ablations'][mode] = dict(
                object_counting=score(v for k,v in subset.items() if k.startswith('object_counting/')),
                hyperbaton=score(v for k,v in subset.items() if k.startswith('hyperbaton/')),
                probes=score(probes),missed=[i for i,v in enumerate(probes) if not v['correct']],
                unstable=[i for i,v in enumerate(probes) if not v['stable']])
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    print(json.dumps(summary(parser.parse_args().folder),indent=2,sort_keys=True))
