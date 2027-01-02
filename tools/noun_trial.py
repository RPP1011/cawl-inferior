"""Paired phrase tests and in-process ablations of the learned projections."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT/'benchmarks/noun-grammar'


def run(engine,ablate):
    sys.path.insert(0,str(engine/'src'))
    import reason
    from solve import Session
    from rulelab.relational import ontology
    if Path(reason.__file__).resolve()!=engine/'src/reason.py' or not ontology.available():
        raise ValueError('Use an isolated engine checkout with WordNet links.')
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src'],check=True)
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    def read(name):
        return json.loads((ROOT/'benchmarks'/name/'probes.json').read_text())
    samples = read('noun-grammar')
    def ask(topic,q,options,expected):
        if topic=='reference':
            q = 'Which person does the pronoun refer to? Sentence: '+q
        def submit(choices):
            return Session().submit(dict(question=q,options=choices) if choices else dict(text=q))
        r = submit(options)
        if r['answer'] is not None and r.get('derivation',{}).get('kind') not in ('flow','records'):
            raise ValueError('Missing derivation.')
        stable = not options or r['answer']==submit(options[::-1])['answer']
        return dict(topic=topic,answer=r['answer'],correct=r['answer']==expected,
                    stable=stable,reason=r.get('reason'),trace=r.get('derivation'))
    result = dict(revision=revision)
    for mode in ['enabled','no_heads','no_antecedents'] if ablate else ['enabled']:
        with ExitStack() as stack:
            if mode!='enabled':
                from rulelab.language import nouns,references
                grammar = nouns.nouns().heads if mode=='no_heads' else references.antecedents().grammar
                stack.enter_context(patch.dict(grammar.programs,{},clear=True))
            reason.senses.cache_clear()
            result[mode] = [ask(*row) for row in samples]
            if mode=='enabled':
                holdout = json.loads((HERE/'holdout.json').read_text())
                result['holdout'] = [ask(*row) for row in holdout]
                result['prior'] = [ask(t,q,[],y) for t,q,y in read('sense-policy')]
                result['prior'].extend(ask(*row) for row in read('wordnet-rules'))
    return result


def summary(folder,arms):
    result = {}
    for arm in arms:
        full,rest,probes = [json.loads((folder/f'{arm}-{k}.json').read_text())
                            for k in ('full','remaining','probes')]
        cases = full['cases']|rest['cases']
        if (len(cases)!=6511 or len(full['cases'])!=276 or len(rest['cases'])!=6235
                or full['revision']!=rest['revision'] or full['revision']!=probes['revision']
                or any(v['method']=='error' for v in cases.values())):
            raise ValueError('Incomplete or mixed replay')
        if arm==arms[0]:
            original,previous = cases,probes['prior']
        if cases.keys()!=original.keys():
            raise ValueError('Different case IDs')
        scores = Counter('correct' if v['correct'] else 'abstained' if v['answer'] is None
                         else 'wrong' for v in cases.values())
        def changes(v,w):
            return [v['answer'],w['answer'],w['correct']]
        entry = dict(revision=full['revision'],bbh=dict(scores),
                     changes={k:changes(original[k],v) for k,v in cases.items()
                              if original[k]['answer']!=v['answer']},
                     prior_changes={i:changes(x,y) for i,(x,y) in
                                    enumerate(zip(previous,probes['prior'],strict=True)) if x['answer']!=y['answer']})
        # The two entity choices in these authored probes name the intended
        # spans. Compare after inference only, never during participant binding.
        for subset,filename in (('enabled','probes'),('holdout','holdout')):
            if subset not in probes:
                continue
            questions = json.loads((HERE/(filename+'.json')).read_text())
            partial = []
            for i,(r,(topic,_,options,expected)) in enumerate(zip(probes[subset],questions,strict=True)):
                if topic!='reference' or expected is None or not r['correct']:
                    continue
                expected_names = {x.removeprefix('the ') for x in options if x!='Ambiguous'}
                names = {row['value'] for row in r['trace']['observations'] if row['field']=='participants'}
                if names!=expected_names:
                    partial.append(i)
            entry[subset+'_partial_names'] = partial
        for name,rows in probes.items():
            if name=='revision':
                continue
            entry[name] = dict(correct=sum(r['correct'] for r in rows),total=len(rows),
                               misses=[i for i,r in enumerate(rows) if not r['correct']],
                               unstable=[i for i,r in enumerate(rows) if not r['stable']])
        result[arm] = entry
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--ablate',action='store_true')
    parser.add_argument('--report',nargs='+')
    args = parser.parse_args()
    path = args.path.resolve()
    print(json.dumps(summary(path,args.report) if args.report else run(path,args.ablate),
                     indent=2,sort_keys=True))
