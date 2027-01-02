"""Ground category filters in scoped observations and lexical evidence."""
from functools import lru_cache
import json
from pathlib import Path

from rulelab.relational import ontology
from rulelab.rewrite import Grammar
from world_data import Table


@lru_cache(maxsize=1)
def units():
    examples = json.loads(Path(__file__).with_name('units.json').read_text())
    return Grammar(examples,identity={w for _,y in examples for w in y})


def referent(group):
    """Prefer a lexicalized compound. Otherwise try learned count-unit projections."""
    from rulelab.language.inventory import singular
    if nodes:=ontology.senses(group.item):
        return group.item,nodes
    qty = str(group.qty)
    words = group.item.split()
    readings = {}
    for i in range(1,len(words)):
        left,right = ' '.join(words[:i]),' '.join(words[i:])
        prefix = ' '.join([singular(words[0]),*words[1:i]])
        for form,noun in [([qty,prefix,right],right),([qty,left,right],left)]:
            if units().predict(form,variables=(qty,noun))==(qty,noun):
                if nodes:=ontology.senses(noun):
                    readings[noun] = nodes
    if len(readings)==1:
        return next(iter(readings.items()))
    return group.item,()


def classify(world,candidates,target):
    """Materialize evidence only. The ordinary record plan filters and sums it."""
    from rulelab.language.perspective import collection
    targets = ontology.senses(target) if ontology.available() else ()
    facts = {}
    selected = []
    inferred = incomplete = False
    for i,report in candidates:
        readings = set()
        literal = False
        excluded = []
        for group in report.groups:
            if group.item==target:
                facts[i,group.item] = dict(category=target)
                literal = True
                continue
            if not targets:
                continue
            noun,nodes = referent(group)
            if not nodes:
                incomplete = True
                continue
            matches = ontology.classifications(nodes,targets)
            fact = dict(referent=noun,category='')
            if matches:
                if len(matches)>1:
                    # Prefer a reading only if both nouns agree in their first sense.
                    if targets[0] not in matches or matches[targets[0]][0]!=1:
                        raise ValueError('Ambiguous category sense.')
                    matches = {targets[0]:matches[targets[0]]}
                sense,(rank,path) = next(iter(matches.items()))
                # A distant ancestor of a secondary sense is weak evidence.
                if rank>1 and len(path)>4:
                    raise ValueError('Ambiguous inventory noun.')
                inferred = True
                readings.add(sense)
                fact.update(category=target,sense_rank=rank,**ontology.evidence(path))
            else:
                excluded.append(noun)
            facts[i,group.item] = fact
        if len(readings)>1:
            raise ValueError('Conflicting category senses.')
        if readings:
            sense, = readings
            for noun in excluded:
                if term:=ontology.definition_overlap(noun,target,sense):
                    raise ValueError(f'Cannot exclude {noun}. Definitions share {term}.')
        if literal or readings:
            selected.append((i,report))
    if not selected:
        raise ValueError('Unresolved object type.')
    if not inferred:
        return 'perspectives',selected
    if incomplete:
        raise ValueError('Unknown or ambiguous inventory noun.')
    name = 'typed_inventory'
    while name in world.tables:
        name += '_'
    table = collection(world.reports)
    rows = [dict(row,**facts.get((row['report'],row['item']),{})) for row in table.rows]
    checked = Table.observe(name,rows,table.origin)
    world.tables[name] = Table(checked.origin,checked.rows,table.proof)
    return name,selected
