"""Use the same observations for contrastive lessons and live sense choices."""
from functools import lru_cache
import json
from pathlib import Path

from rulelab.relational import ontology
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


@lru_cache(maxsize=2)
def policy(name):
    lessons = json.loads(Path(__file__).with_name('sense_lessons.json').read_text())
    return learn(name,lessons[name])


def select(matches,targets,fact):
    rule = policy('select')
    rows = candidates(matches,targets)
    winners = [sense for sense,row in zip(matches,rows) if rule.run(*row,len(rows))]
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
    if not rule.run(*values):
        reason = f'Definitions share {term}.' if term else 'Insufficient evidence.'
        raise ValueError(f'Cannot exclude {noun}. {reason}')
    fact.update(exclusion_inputs=json.dumps(values),exclusion_rule=rule.root.describe())
