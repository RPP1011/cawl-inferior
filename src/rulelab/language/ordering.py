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


def precedence(classes,examples):
    """Recover a total class order only if every next position is forced."""
    pending = {c:set() for c in set(classes.values())}
    for example in examples:
        labels = [classes[word] for word in example.split()]
        for x,y in zip(labels,labels[1:]):
            pending[y].add(x)
    order = []
    while pending:
        ready = [c for c,parents in pending.items() if not parents.difference(order)]
        if len(ready)!=1:
            raise ValueError('Insufficient or conflicting order evidence.')
        order.append(ready[0])
        del pending[ready[0]]
    return order


def modifier_class(word,classes):
    """Use morphology and the local dictionary for open vocabulary modifiers."""
    if word in classes:
        return classes[word]
    if word.endswith(('-size','-sized')):
        return 'size'
    from reason import senses
    entries = senses(word)
    if any('native or inhabitant of' in row[4] for row in entries):
        return 'origin'
    if any(re.search(r'\b(material made|metallic element|made by weaving)\b',r[4]) for r in entries):
        return 'material'
    if word.endswith('ing') and entries:
        return 'purpose'
    solids = r'(?:sphere|prism|cylinder|circle|cone|cube|pyramid|ellipse|oval)'
    if (re.fullmatch(solids+r'-?(like|shaped)',word)
            or any(re.match(r'resembling an? '+solids+r'\b',r[4]) for r in entries)):
        return 'shape'


def modifier_readings(word,classes,alternatives):
    from rulelab.relational import ontology
    if known:=modifier_class(word,classes):
        return dict.fromkeys(alternatives.get(word,(known,)),{})
    readings = {}
    for exemplar,path in ontology.adjective_neighbors(word):
        if exemplar in classes:
            for label in alternatives.get(exemplar,(classes[exemplar],)):
                readings.setdefault(label,dict(exemplar=exemplar,**ontology.evidence(path)))
    if not readings:
        raise ValueError('Unknown modifier class.')
    return readings


def modifiers(choices):
    """Check a permutation of the same modifiers against the induced precedence."""
    from itertools import product
    from pathlib import Path
    import json
    from rulelab.language.derivation import some
    from logic import COLORS
    data = json.loads(Path(__file__).with_name('modifiers.json').read_text())
    classes = {w:k for k,words in data['classes'].items() for w in words.split()}
    alternatives = {w:('color',classes[w]) for w in COLORS if w in classes}
    classes.update(dict.fromkeys(COLORS,'color'))
    order = precedence(classes,data['examples'])
    inputs = Inputs()
    levels = inputs.observe('modifier precedence',order)
    variants = [s.lower().strip(' .').split() for s in choices]
    modifiers,head = variants[0][:-1],variants[0][-1]
    if not 2<=len(modifiers)<=20 or any(v[-1]!=head or sorted(v[:-1])!=sorted(modifiers)
                                         for v in variants):
        raise ValueError('Expected permutations with one common head.')
    labels_by_word = {w:modifier_readings(w,classes,alternatives) for w in modifiers}
    if sum(len(labels_by_word[w])>1 for w in modifiers)>4:
        raise ValueError('Too many modifier readings.')
    checks = []
    for words in variants:
        readings = []
        for assignment in product(*(labels_by_word[w] for w in words[:-1])):
            labels = inputs.observe(' '.join(words),list(assignment))
            for row,word,label in zip(inputs.rows[-len(assignment):],words,assignment):
                row.update(labels_by_word[word][label])
            ranks = op('map',labels,op('index',levels,item(labels)))
            readings.append(op('unchanged by ascending',ranks))
        checks.append(some(*readings))
    return inputs.finish(op('flags',*checks),'unique')
