"""Compare expanded type binding, expression lessons and optional WordNet coverage."""
from collections import Counter
import json

from operand_trial import report
from plus_grade import frozen
from relation_trial import FOLDERS
from rulelab_trial import main
from typed_flow_trial import tables

REVISIONS = {
    'before':'4b878123bbd5237e30bed758b6912afb33264ced',
    'binder':'1c6e9c9cef35994f953e99eec4bc2eb92721fbce',
    'phrases':'f56d5503cf9711ec3d2205ac55aa8cb9b7e8492b',
    'dictionary':'f4d8def4d0ccf698eafa361f03d769106b82f1c1',
    'refined':'e9a6b2eb99973cfb8e3dd79a0387b23562b387d6',
}


def coverage(trace,installed):
    counts = Counter()
    words = {'unknown':set(),'dictionary_only':set()}
    routes = Counter()
    for row in trace:
        enc = row['trace'].get('encoding',{})
        routes[enc.get('route','no encoding')] += 1
        if not enc:
            continue
        if bool(enc.get('dictionary_available'))!=installed:
            raise ValueError('Wrong dictionary configuration')
        counts['reviews'] += 1
        counts['limited_sense_views'] += int(enc.get('senses_truncated',False))
        for key in ('unknown','dictionary_only','unknown_phrases'):
            counts[key] += len(enc.get(key,[]))
            if key in words:
                words[key].update(enc.get(key,[]))
    return dict(routes=dict(routes),**counts,**{'unique_'+k:len(v) for k,v in words.items()})


def results(root):
    scores = report(root,REVISIONS)
    replay = json.loads((root/'refined-replay.json').read_text())
    if replay['revision']!=REVISIONS['refined']:
        raise ValueError('Wrong replay revision')
    snapshots = {}
    for suite,key in [('he','human'),('mbpp','mbpp')]:
        runs = scores[key]
        for arm in REVISIONS:
            info = runs[arm]
            _,trace,_ = frozen(root/FOLDERS[suite]/arm)
            info.pop('changed_traces')
            info.update(coverage(trace,arm in ('dictionary','refined')))
            if arm=='refined':
                terms = Counter(w for t in trace for w in t['trace'].get('encoding',{}).get('unknown',[]))
                info['remaining_words'] = dict(terms.most_common())
            if arm in ('dictionary','refined') and info['predictions_sha256']!=runs['phrases']['predictions_sha256']:
                raise ValueError('The dictionary changed the predictions')
            for r in trace:
                if r['task_id'] in runs['refined']['plus_gains']+runs['refined']['plus_losses']:
                    snapshots.setdefault(r['task_id'],{})[arm] = r['trace'].get('rulelab',{}).get('expression')
        programs = replay['programs'][suite]
        if [p['task'] for p in programs]!=[t['task_id'] for t in trace if t['submitted']]:
            raise ValueError('Missing selected program')
        runs['replayed'] = len(programs)
    scores['expressions'] = {k:{a:v[a] for a in ('before','refined')} for k,v in snapshots.items()}
    scores['tables'] = {a:{k:v for k,v in row.items() if k!='by_prompt'}
                        for a,row in tables(root,REVISIONS).items()}
    contrasts = json.loads((root/'contrasts.json').read_text())
    if contrasts['revisions']!=REVISIONS:
        raise ValueError('Wrong contrast revision')
    scores['contrasts'] = contrasts['summary']
    return scores


if __name__=='__main__':
    main(REVISIONS,results,details=True,description=__doc__)
