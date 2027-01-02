"""Measure dictionary proposals, interpretation tests and behavior on frozen input sets."""
from collections import Counter
import json

from operand_trial import report
from plus_grade import frozen
from relation_trial import FOLDERS
from rulelab_trial import main
from sense_probes import CASES, PROBES
from typed_flow_trial import tables

REVISIONS = {
    'before':'8fe1e007f50559f9188db42381009941743f770c',
    'synonyms':'7681d90a9fd30592a5d7bb72371d823482570d48',
    'definitions':'09f1976054ec19ab2b53703f70f97bb5dcdd2201',
    'refined':'86282e445e722d260ce5f88c2aa3a296d4dfb02d',
}


def diagnostics(root,arm):
    data = json.loads((root/f'{arm}-senses.json').read_text())
    if data['revision']!=REVISIONS[arm] or data['cases']!=CASES:
        raise ValueError('Unexpected diagnostic configuration')
    questions = [(group,prompt,[fn(xs) for xs in CASES])
                 for group,probes in PROBES.items() for prompt,fn in probes]
    passed = Counter()
    for row,(group,prompt,expected) in zip(data['records'],questions,strict=True):
        if (row['group'],row['prompt'],row['expected'])!=(group,prompt,expected):
            raise ValueError('Changed diagnostic')
        if row['answers']==expected:
            passed[group] += 1
    return {g:dict(passed=passed[g],total=len(probes)) for g,probes in PROBES.items()}


def results(root):
    scores = report(root,REVISIONS)
    replay = json.loads((root/'refined-replay.json').read_text())
    if replay['revision']!=REVISIONS['refined']:
        raise ValueError('Wrong replay revision')
    for suite,key in [('he','human'),('mbpp','mbpp')]:
        for arm in REVISIONS:
            info = scores[key][arm]
            _,trace,_ = frozen(root/FOLDERS[suite]/arm)
            info['changed_trace_count'] = len(info.pop('changed_traces'))
            reviews = [r['trace']['encoding'] for r in trace if r['trace'].get('encoding')]
            if not reviews or not all(v.get('dictionary_available') for v in reviews):
                raise ValueError('Dictionary required on every arm')
            candidates = [r['trace'].get('rulelab',{}).get('meanings',[]) for r in trace]
            info['prompts_with_proposals'] = sum(bool(c) for c in candidates)
            info['proposals'] = dict(Counter(m['status'] for c in candidates for m in c))
            info['verification'] = dict(Counter(m['verification'] for c in candidates
                                                for m in c if 'verification' in m))
            if arm=='refined':
                plans = replay['programs'][suite]
                if [p['task'] for p in plans]!=[r['task_id'] for r in trace if r['submitted']]:
                    raise ValueError('Incomplete replay')
                info['replayed'] = len(plans)
    scores['diagnostics'] = {a:diagnostics(root,a) for a in REVISIONS}
    scores['tables'] = {a:{k:v for k,v in row.items() if k!='by_prompt'}
                        for a,row in tables(root,REVISIONS).items()}
    checks = json.loads((root/'contrasts.json').read_text())
    if checks['revisions']!=REVISIONS:
        raise ValueError('Wrong contrast revisions')
    scores['contrasts'] = checks['summary']
    return scores


if __name__=='__main__':
    main(REVISIONS,results,details=True,description=__doc__)
