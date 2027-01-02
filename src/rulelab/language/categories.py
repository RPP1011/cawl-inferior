"""Ground category filters in scoped observations and lexical evidence."""
from functools import lru_cache
import json
from pathlib import Path

from rulelab.relational import ontology, senses
from rulelab.rewrite import Grammar
from rulelab import inspection
from world_data import Table


@lru_cache(maxsize=1)
def units():
    examples = json.loads(Path(__file__).with_name('units.json').read_text())
    grammar = Grammar(examples,identity={w for _,y in examples for w in y})
    grammar.lessons = [(f'units.json#/{i}',x,y) for i,(x,y) in enumerate(examples)]
    return grammar


def referent(group):
    """Prefer a lexicalized compound. Otherwise try learned count-unit projections."""
    if nodes:=ontology.senses(group.item):
        return group.item,nodes
    qty = str(group.qty)
    words = group.item.split()
    readings = {}
    for i in range(1,len(words)):
        left,right = ' '.join(words[:i]),' '.join(words[i:])
        for noun in (left,right):
            words = [qty,left,right]
            grammar = units()
            slots = grammar.pieces(words,(qty,noun))
            if inspection.reduce('unit',grammar,slots,words)==(qty,noun):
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
                readings.add(senses.select(matches,targets,fact,target))
                inferred = True
                fact.update(category=target)
            else:
                excluded.append(fact)
            facts[i,group.item] = fact
        if len(readings)>1:
            raise ValueError('Conflicting category senses.')
        if readings:
            sense, = readings
            for fact in excluded:
                senses.exclude(fact['referent'],target,sense,fact)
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
