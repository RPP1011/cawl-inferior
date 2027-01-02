"""Identity and order constraints as projections, permutations and predicates."""
import re

from logic import ORDER, normalize
from rulelab.composition import bind_value, item, literal
from rulelab.language.derivation import Inputs, op, every
from rulelab.language.expressions import lookup


def exchanges(text):
    # Trace the requested slot backwards through each transposition. The
    # assignment values are observed independently of the answer choices.
    _,body = text.split(':',1)
    initial,events = body.split('.',1)
    owners,values = [],[]
    for clause in re.split(r',\s*(?:and )?| and ',initial.strip()):
        match = re.fullmatch(r'(\w+) (?:is dancing with|is playing|gets|has|holds|owns) (?:an? )?(.+)',clause)
        if not match or match[1] in owners:
            raise ValueError('Unresolved assignment.')
        owners.append(match[1])
        values.append(match[2])
    steps = re.findall(r'(\w+) and (\w+) (?:trade|switch|swap|exchange)\b',events)
    if not 1<=len(steps)<=32:
        raise ValueError('Missing or excessive exchanges.')
    target, = [w for w in events.rstrip(' .?').split('.')[-1].split() if w in owners]
    inputs = Inputs()
    slot = inputs.observe('target',target)
    for a,b in reversed(steps):
        if a not in owners or b not in owners:
            raise ValueError('Unknown participant.')
        x,y = literal(a),literal(b)
        slot = bind_value(slot,lambda v:op('if',op('==',v,x),y,op('if',op('==',v,y),x,v)))
    index = op('index',inputs.observe('owner',owners),slot)
    return inputs.finish(lookup(inputs.observe('assignment',values),index))


def constraint(text,names):
    phrase = text.lower().strip()
    mentions = sorted((m.start(),n) for n in names
                      if (m:=re.search(r'\b'+re.escape(n)+r'\b',phrase)))
    if not 1<=len(mentions)<=2 or re.search(r'\b(not|except|or|neither)\b',phrase):
        raise ValueError('Unsupported order constraint.')
    x = mentions[0][1]
    if len(mentions)==2:
        if re.search('right of|below|after|younger|newer|more expensive|slower|behind|larger|heavier|taller|worse|later',phrase):
            return x,'>',mentions[1][1]
        if re.search('left of|above|before|older|less expensive|cheaper|faster|ahead|smaller|lighter|shorter|better|earlier',phrase):
            return x,'<',mentions[1][1]
        raise ValueError('Unresolved comparison.')
    ordinal = next((i for i,w in enumerate(ORDER) if re.search(r'\b'+w+r'\b',phrase)),None)
    last = re.search('right|last|youngest|newest|most expensive|bottom|slowest|largest|heaviest|tallest|worst|latest',phrase)
    if ordinal is None and not last and not re.search('left|oldest|cheapest|top|fastest|smallest|lightest|shortest|best|earliest',phrase):
        raise ValueError('Unknown ordinal.')
    rank = ordinal or 0
    return x,'==',len(names)-1-rank if last else rank


def arrangement(text,options):
    header,statements = text.rsplit(':',1)[1].split('.',1)
    names = [normalize(v) for v in re.split(r',\s*(?:and )?| and ',header.strip())]
    if len(set(names))!=len(names) or not 2<=len(names)<=7:
        raise ValueError('Expected distinct items.')
    rules = [constraint(s,names) for s in statements.split('.') if s.strip()]
    questions = [constraint(s,names) for s in options]
    inputs = Inputs()
    # Fix a declared position before expansion if the full permutation space
    # exceeds Flow's row budget. Keep the original constraint in the filter.
    anchor = None
    domain = names.copy()
    if len(domain)>6:
        anchor,_,position = next(rule for rule in rules if rule[1]=='==')
        domain.remove(anchor)
    rows = op('permutations',inputs.observe('domain',domain),literal(len(domain)))
    if anchor:
        row = item(rows)
        k = literal(position)
        rows = op('map',rows,op('concat',op('concat',op('before',row,k),
                  op('record',inputs.observe('fixed',anchor))),op('after',row,k)))
    def test(row,rule):
        x,relation,y = rule
        def rank(name):
            return op('index',row,literal(name))
        return op(relation,rank(x),literal(y) if relation=='==' else rank(y))
    valid = op('filter',rows,every(*(test(item(rows),rule) for rule in rules)))
    def entailed(candidates):
        # A statement must hold in every feasible world. An empty population
        # cannot justify any choice.
        exists = op('>',op('size',candidates),literal(0))
        return op('flags',*(every(exists,op('all',op('map',candidates,test(item(candidates),q))))
                            for q in questions))
    return inputs.finish(bind_value(valid,entailed),'unique')
