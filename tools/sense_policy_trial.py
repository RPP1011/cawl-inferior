"""Score paired fresh questions and a label intervention in isolated BBH worktrees."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT/'benchmarks/sense-policy'


def leave_out(senses,name,lessons,column):
    """Withhold every pair involving the same noun or the same target class."""
    rows = lessons['examples']
    folds = []
    for key in sorted({r[column] for r in rows}):
        train = [r for r in rows if r[column]!=key]
        test = [r for r in rows if r[column]==key]
        fold = dict(group=key,test=len(test),correct=0)
        try:
            rule = senses.learn(name,dict(examples=train,checks=lessons['checks']))
        except ValueError as e:
            fold['error'] = str(e)
        else:
            fold['rule'] = rule.root.describe()
            seen = {x for x,_ in senses.observations(name,train)}
            for record in test:
                examples = list(senses.observations(name,[record]))
                novel = all(x not in seen for x,_ in examples)
                correct = all(rule.run(*x)==label for x,label in examples)
                fold['correct'] += correct
                if novel:
                    fold['novel'] = fold.get('novel',0)+1
                    fold['novel_correct'] = fold.get('novel_correct',0)+correct
        folds.append(fold)
    return folds


def trial(engine,intervene):
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    from rulelab.relational import ontology
    if not ontology.available() or Path(ontology.__file__).resolve().parents[3]!=engine:
        raise ValueError('Need isolated engine and WordNet links.')
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src'],check=True)
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    def ask(text,expected):
        r = Session().submit(dict(text=text))
        if r['answer'] is not None and r.get('derivation',{}).get('kind')!='records':
            raise ValueError('Unsupported answer')
        return dict(answer=r['answer'],correct=r['answer']==expected,
                    reason=r.get('reason'),trace=r.get('derivation'))
    probes = json.loads((HERE/'probes.json').read_text())
    result = dict(revision=revision,probes=[dict(topic=k,**ask(q,y)) for k,q,y in probes])
    if intervene:
        from rulelab.relational import senses
        data = json.loads(Path(senses.__file__).with_name('sense_lessons.json').read_text())
        result['holdouts'] = {name+'_'+kind:leave_out(senses,name,lessons,col)
                              for name,lessons in data.items()
                              for col,kind in enumerate(('noun','target'))}
        changes = []
        for row in data['select']['examples']:
            if row[:2] in (['mouse','artifact'],['boxer','animal'],['file','group'],['palm','plant']):
                row[2] = row[3][0][1]
                changes.append(row[:3])
        rule = senses.learn('select',data['select'])
        original = senses.policy
        result['rules'] = {k:original(k).root.describe() for k in data}
        q = 'I see two seals. How many mammals do I see?'
        control = dict(changes=changes,rule=rule.root.describe(),question=q,before=ask(q,2))
        with patch.object(senses,'policy',lambda k:rule if k=='select' else original(k)):
            control['after'] = ask(q,2)
        result['intervention'] = control
    return result


def summarize(folder):
    def load(name):
        return json.loads((folder/(name+'.json')).read_text())
    results = {}
    runs = {}
    for name in ('before','learned'):
        full,rest,trial = [load(name+'-'+tag) for tag in ('full','remaining','fresh')]
        cases = full['cases']|rest['cases']
        if (full['revision']!=rest['revision'] or trial['revision']!=full['revision']
                or len(full['cases'])!=276 or len(rest['cases'])!=6235 or len(cases)!=6511
                or any(r['method']=='error' for r in cases.values()) or len(trial['probes'])!=36):
            raise ValueError('Unexpected BBH or probe run.')
        rows = trial['probes']
        counts = Counter('correct' if v['correct'] else 'abstain' if v['answer'] is None
                         else 'wrong' for v in cases.values())
        topics = sorted({r['topic'] for r in rows})
        results[name] = dict(revision=trial['revision'],bbh=dict(counts),
            archived=sum(v['correct'] for v in full['cases'].values()),
            probes={t:[sum(r['correct'] for r in rows if r['topic']==t),
                       sum(r['topic']==t for r in rows)] for t in topics},
            misses=[i for i,r in enumerate(rows) if not r['correct']])
        runs[name] = (cases,rows)
    (old,a),(new,b) = runs.values()
    if old.keys()!=new.keys():
        raise ValueError('Different BBH inputs.')
    results['changed'] = dict(bbh=[k for k in old if any(old[k][f]!=new[k][f]
                                 for f in ('answer','correct'))],
                              fresh=[i for i,(x,y) in enumerate(zip(a,b)) if x['answer']!=y['answer']])
    results['rules'] = trial['rules']
    results['holdouts'] = {name:dict(
        folds=len(folds),unresolved=sum('error' in f for f in folds),
        pairs=sum(f['test'] for f in folds),correct=sum(f['correct'] for f in folds),
        unscored=sum(f['test'] for f in folds if 'error' in f),
        novel=sum(f.get('novel',0) for f in folds),
        novel_correct=sum(f.get('novel_correct',0) for f in folds))
        for name,folds in trial['holdouts'].items()}
    control = trial['intervention']
    results['intervention'] = dict(rule=control['rule'],question=control['question'],
                                    before=control['before']['answer'],after=control['after']['answer'])
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--report',action='store_true')
    parser.add_argument('--intervene',action='store_true')
    args = parser.parse_args()
    path = args.path.resolve()
    print(json.dumps(summarize(path) if args.report else trial(path,args.intervene),
                     indent=2,sort_keys=True))
