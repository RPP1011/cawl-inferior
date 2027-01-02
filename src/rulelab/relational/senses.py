"""Use the same observations for contrastive lessons and live sense choices."""
from functools import lru_cache
import json
from pathlib import Path

from rulelab.relational import ontology
from rulelab import inspection
from rulelab.relational.predicates import predicate


def candidates(matches,targets):
    return [(rank,targets.index(sense)+1,len(path)-1) for sense,(rank,path) in matches.items()]


def exclusion(noun,target,sense):
    term = ontology.definition_overlap(noun,target,sense)
    return (len(ontology.senses(noun)),len(ontology.senses(target)),int(bool(term))),term


def observations(name,records):
    if name not in ('select','exclude'):
        raise ValueError('Unknown sense decision.')
    for _,_,label,features in records:
        if name=='select':
            if not features or (label is not None and (
                    type(label) is not int or label not in [f[1] for f in features])):
                raise ValueError('No evidence for demonstrated sense.')
            for candidate in features:
                yield (*candidate,len(features)),candidate[1]==label
        else:
            yield tuple(features),label


def learn(name,lessons):
    return predicate(*(list(observations(name,lessons[k])) for k in ('examples','checks')))


@lru_cache(maxsize=1)
def lessons():
    return json.loads(Path(__file__).with_name('sense_lessons.json').read_text())


@lru_cache(maxsize=2)
def policy(name):
    return learn(name,lessons()[name])


def demonstrations(name):
    for split,rows in lessons()[name].items():
        for i,(noun,target,label,features) in enumerate(rows):
            yield dict(source=f'sense_lessons.json#/{name}/{split}/{i}',split=split,
                       input=f'{noun} -> {target}',target=label,features=json.dumps(features))


def decide(name,rule,args,noun,target,sense):
    audit = inspection.current.get()
    key = 'sense.'+name
    if audit and audit.without==key:
        raise ValueError(f'Withheld {key}.')
    result = rule.run(*args)
    if audit and audit.record:
        fields = ('source_rank target_rank distance candidate_count' if name=='select' else
                  'source_senses target_senses definition_overlap')
        root = rule.root
        clauses = root.children[0].children if root.op=='all' else (root,)
        failed = [c.describe() for c in clauses if not c.evaluate(args)]
        audit.observe(key,fields,root.describe(),demonstrations(name),
                      f'{noun} -> {target}',result,synset=sense,features=json.dumps(args),
                      failed=' & '.join(failed))
    return result


def select(matches,targets,fact,target=''):
    rule = policy('select')
    rows = candidates(matches,targets)
    winners = [sense for sense,row in zip(matches,rows)
               if decide('select',rule,(*row,len(rows)),fact['referent'],target,sense)]
    if len(winners)!=1:
        raise ValueError(f'Ambiguous category for {fact["referent"]}. '
                         f'{len(winners)} of {len(rows)} senses supported. '
                         f'Observed ranks and distances {rows}.')
    sense, = winners
    rank,path = matches[sense]
    fact.update(sense_rank=rank,target_rank=targets.index(sense)+1,
                candidates=json.dumps(rows),selection_rule=rule.root.describe(),
                **ontology.evidence(path))
    return sense


def exclude(noun,target,sense,fact):
    rule = policy('exclude')
    values,term = exclusion(noun,target,sense)
    if not decide('exclude',rule,values,noun,target,sense):
        reason = f'Definitions share {term}.' if term else 'Insufficient evidence.'
        raise ValueError(f'Cannot exclude {noun}. {reason}')
    fact.update(exclusion_inputs=json.dumps(values),exclusion_rule=rule.root.describe())
