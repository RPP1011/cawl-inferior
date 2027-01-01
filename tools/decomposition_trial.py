"""Compare opaque operations, verified expressions and paired EvalPlus verdicts."""
from collections import Counter
import json
from pathlib import Path

from operand_trial import report
from plus_grade import digest, frozen
from relation_trial import FOLDERS
from rulelab_trial import main
from typed_flow_trial import tables


REVISIONS = {
    'before':'1c935c7d9dc0fe2e8585449ccaec30d115545e84',
    'refined':'25f23230b2ea3c93a596a316d21182650a86f053',
}
# Packing arguments or introducing a scope alone does not constitute a
# decomposition. A scalar min over a stack of arguments is still one operation.
STRUCTURAL = {'argument','item','let','stack','flags','record',
              'literal','string','boolean','missing'}


def category(program):
    if program is None:
        return 'abstained'
    if program['form']!='algebra':
        return program['form']
    steps = sum(op not in STRUCTURAL for op in program['nodes'])
    if steps<1:
        return 'structural'
    return 'composed' if steps>=2 else 'atomic'


def templates(programs,suites):
    # Different prompts can use the same rendering, and one rule can emit
    # multiple spellings. Count each exact template once across the suites.
    original = {p['spellings'][0] for k in suites for p in programs['before'][k]
                if p['form']=='single primitive'}
    current = {s for k in suites for p in programs['refined'][k] for s in p['spellings']}
    return dict(distinct=len(original),still_selected=len(original & current))


def audit(root,suite,score,programs,prior):
    grades = json.loads((root/suite/'grades.json').read_text())['grades']
    verdicts = {(t,h):(base,plus) for t,h,base,plus in grades}
    result = dict(distinct_pairs=score['unique_pairs'])
    plans,passed = {},{}
    for arm in REVISIONS:
        meta,trace,lines = frozen(root/FOLDERS[suite]/arm)
        rows = programs[arm][suite]
        if [p['task'] for p in rows]!=[t['task_id'] for t in trace if t['submitted']]:
            raise ValueError('Replay coverage mismatch')
        for p,t in zip(rows,(t for t in trace if t['submitted']),strict=True):
            if (p['expression'][:512]!=t['trace']['rulelab']['expression']
                    or p['examples']!=t['trace']['examples']):
                raise ValueError('Replay evidence changed')
        plans[arm] = {p['task']:p for p in rows}
        passed[arm] = {p['task_id']:verdicts[p['task_id'],digest(p['solution'])]
                       for p in map(json.loads,lines.splitlines())}
        result[arm] = {k:v for k,v in score[arm].items() if k!='changed_traces'}
        result[arm].update(inference_seconds=meta['elapsed'],
            forms=dict(Counter(p['form'] for p in rows)),public_examples=sum(p['examples'] for p in rows),
            unknown_outputs=sum(p['unknown_output'] for p in rows),
            without_examples=sum(not p['examples'] for p in rows),
            primitive_nodes=sum(p['primitives'] for p in rows))
    for i,level in enumerate(('base','plus')):
        for label,source,other in [('losses','before','refined'),('gains','refined','before')]:
            tasks = sorted(t for t,v in passed[source].items()
                           if v[i]=='pass' and passed[other][t][i]!='pass')
            if level=='plus' and tasks!=score['refined'][level+'_'+label]:
                raise ValueError('Paired verdict mismatch')
            result['refined'][level+'_'+label] = tasks
    # Only reporting reads historical ablation membership or verdicts.
    cohort = set(prior['refined_typed']['lost']) & set(prior['refined_trees']['lost'])
    result['original_spellings'] = templates(programs,[suite])
    records,transitions = [],Counter()
    for task,p in plans['before'].items():
        q = plans['refined'].get(task)
        transitions[p['form']+' -> '+(q['form'] if q else 'abstained')] += 1
        if p['form']=='single primitive':
            records.append(dict(task=task,before=p['expression'],refined=q['expression'] if q else None,
                                category=category(q),prior_dependency=task in cohort,
                                plus={a:v[task][1] for a,v in passed.items()}))
    result.update(transitions=dict(transitions),single_primitive_audit=records,
                  single_outcomes=dict(Counter(r['category'] for r in records)),
                  prior_dependency_outcomes=dict(Counter(r['category'] for r in records if r['prior_dependency'])))
    return result


def timings(root,scores):
    """Optional repetitions run consecutively in alternating order after grading."""
    times = {}
    for name in ('time-one','time-two'):
        if not (root/name).exists():
            continue
        times[name] = {}
        for arm,revision in REVISIONS.items():
            row = times[name][arm] = {}
            for suite,key in [('he','human'),('mbpp','mbpp')]:
                meta,_,_ = frozen(root/name/FOLDERS[suite]/arm)
                if (meta['commit']!=revision or meta['deadline_seconds']!=3 or
                        meta['hashes']['predictions.jsonl']!=scores[key][arm]['predictions_sha256']):
                    raise ValueError('Timing repetition differs from the graded run')
                row[key] = meta['elapsed']
    return times


def results(root):
    scores = report(root,REVISIONS)
    out = dict(revisions=REVISIONS,image=scores['image'])
    programs = {}
    for arm,revision in REVISIONS.items():
        data = json.loads((root/f'{arm}-replay.json').read_text())
        if data['revision']!=revision:
            raise ValueError('Wrong replay revision')
        programs[arm] = data['programs']
    previous = Path(__file__).resolve().parents[1]/'benchmarks/composition/dependencies.json'
    dependencies = json.loads(previous.read_text())
    out['original_spellings'] = templates(programs,programs['before'])
    for suite,key in [('he','human'),('mbpp','mbpp')]:
        out[key] = audit(root,suite,scores[key],programs,dependencies[suite])
    out['tables'] = {a:{k:v for k,v in row.items() if k!='by_prompt'}
                     for a,row in tables(root,REVISIONS).items()}
    checks = json.loads((root/'contrasts.json').read_text())
    if checks['revisions']!=REVISIONS:
        raise ValueError('Changed contrast revisions')
    out['contrasts'] = checks['summary']
    for arm in REVISIONS:
        out['contrasts'][arm] = dict(Counter(''.join(v['checks'][arm] for v in checks['checks'].values())))
    if runs:=timings(root,scores):
        out['inference_repeats_seconds'] = runs
    return out


if __name__=='__main__':
    main(REVISIONS,results,details=True,description=__doc__)
