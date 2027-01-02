"""Select a report before compiling a quantity or positional query."""
from dataclasses import asdict
import re

from logic import COLORS, num, nums
from world_program import Plan
from rulelab.language.perspective import Group, scope
from rulelab.language.reading import Bound
from rulelab.language.roles import roles


def singular(word):
    if word.endswith('ies'):
        return word[:-3]+'y'
    if word.endswith(('ses','xes','zes','ches','shes')):
        return word[:-2]
    return word[:-1] if word.endswith('s') and not word.endswith(('ss','us','is')) else word


def groups(body):
    """A counted noun phrase can have a color and a multiword head."""
    result = []
    for part in re.split(r',\s*(?:and\s+)?|\s+and\s+',body):
        words = part.split()
        if len(words)<2 or not (words[0] in nums or words[0].isdigit() or words[0]=='no'):
            return ()
        count = words.pop(0)
        color = words.pop(0) if len(words)>1 and words[0] in COLORS else ''
        if not words or len(words)>5 or any(not re.fullmatch(r'[^\W\d_][\w-]*',w)
                or w in ('but','except','or','not','if','then','with','in','on','at','from',
                         'more','less','than','only','to','each','is','are') for w in words):
            return ()
        qty = 0 if count=='no' else num(count)
        if qty>10**12:
            raise ValueError('Quantity exceeds the observation budget.')
        result.append(Group(qty,color,singular(' '.join(words))))
    return tuple(result)


def quantity(world,question):
    """Split the counted description from its governing predicate and optional exclusion."""
    changes = ''
    if ',' in question:
        changes,question = question.rsplit(',',1)
        question = question.strip()
    words = question.split()
    size = next((r for r in world.relation_grammar().read(tuple(words))
                 if r.start==0 and r.name=='size'),None)
    if not size:
        return
    words = words[size.stop:]
    requested = None
    for i in range(len(words)):
        if parsed:=scope(words[i:],world.notebook):
            requested,rest = parsed
            if rest or requested.predicate=='asserts':
                raise ValueError('Unresolved scope or qualifier.')
            words = words[:i]
            break
    else:
        if 'remain' in words:
            i = words.index('remain')
            if words[i+1:] not in ([],['on','it'],['there']):
                raise ValueError('Unresolved remainder.')
            words = words[:i]
        elif words[-2:]==['are','left']:
            words = words[:-2]
    filters = []
    def attributes(parts,op):
        if parts and parts[0] in COLORS:
            filters.append(('color',op,parts.pop(0)))
        if parts and parts not in (['objects'],['things'],['items']):
            if any(w in ('and','or','not','except','without','unless','from','only') for w in parts):
                raise ValueError('Unsupported restriction.')
            filters.append(('item',op,singular(' '.join(parts))))
    if changes:
        change = re.fullmatch(r'(?:if i |after i )?(?:remove|discard|exclude) (?:all )?(?:the )?(.+?)(?: from [\w ]+)?',changes)
        if not change:
            raise ValueError('Unresolved inventory change.')
        attributes(change[1].split(),'!=')
        if len(filters)!=1:
            raise ValueError('Expected one exclusion.')
    attributes(words,'=')
    return requested,tuple(filters)


def inventories(world,request,question):
    # Positional expressions use the very same scope selection as reductions.
    position = positional(question,world.notebook)
    if position:
        requested,query = position
        filters = ()
    else:
        parsed = quantity(world,question)
        if not parsed:
            return
        requested,filters = parsed
    available = [(i,r) for i,r in enumerate(world.reports) if r.groups]
    if not available:
        return
    candidates = [(i,r) for i,r in available if roles().accepts(requested,r.scope)]
    union = False
    if not candidates and requested:
        # An observed union can be bounded even without an exhaustive census.
        candidates = [(i,r) for i,r in available if roles().can_bound(requested,r.scope)]
        union = True
    # Restrict by the requested subject before deciding whether several
    # reports compete. An unrelated earlier report is not a zero count.
    subjects = [v for field,relation,v in filters if field=='item' and relation=='=']
    source = 'perspectives'
    if subjects and candidates:
        exact = [(i,r) for i,r in candidates
                      if all(any(g.item==s for g in r.groups) for s in subjects)]
        if exact:
            candidates = exact
        else:
            from rulelab.language.categories import classify
            source,candidates = classify(world,candidates,subjects[0])
            filters = tuple(('category' if k=='item' and op=='=' else k,op,v)
                            for k,op,v in filters)
    ids = tuple(i for i,r in candidates)
    if not candidates:
        return Bound(request,'records',reason='No report for the requested perspective.')
    if len(candidates)>8:
        raise ValueError('Specify a narrower perspective.')
    if position:
        if len(candidates)!=1 or union:
            raise ValueError('Position requires one ordered report.')
        program = relative(query,candidates[0][1])
        return Bound(request,'flow',(program,),operation='position',reports=ids)
    plans = []
    for i,r in candidates:
        for field,_,value in filters:
            if field=='item' and not any(g.item==value for g in r.groups):
                raise ValueError('Unresolved object type.')
            if field=='color' and any(not g.color for g in r.groups):
                raise ValueError('Missing color information.')
        # Compile the requested roles into ordinary world filters. Repeated
        # reports from the same perspective remain separate possible readings.
        selection = ()
        if requested or len(world.reports)>1:
            selection = tuple((k,'=',v) for k,v in asdict(r.scope).items())
            if sum(other.scope==r.scope for other in world.reports)>1:
                selection += (('report','=',i),)
        plans.append(Plan(source,selection+filters,'sum','qty'))
    if not requested and len(candidates)>1:
        union = all(roles().can_bound(requested,r.scope) for _,r in candidates)
    return Bound(request,'records',tuple(plans),operation='union' if union else '',
                 reports=ids,reason='Several reports match. Specify the perspective.' if len(plans)>1 else '')


def overlap(trials):
    """Bounds for distinct observed items. A question about reality may include unseen items."""
    from rulelab.language.derivation import op
    from rulelab.flow.expression import Flow
    from rulelab.composition import arguments
    from rulelab.relational.algebra import shape
    counts = [t['answer'] for t in trials]
    response = dict(source='world',answer=None,status='ambiguous',interpretations=trials,
                    reason='Observation overlap and coverage are unknown.')
    if counts and all(type(v) is int for v in counts):
        types = (shape(counts),)
        xs, = arguments(types)
        flow = Flow(op('record',*(op(name,xs) for name in roles().bounds)),types)
        lower,upper = flow.run(counts)
        response['observed_union'] = dict(lower=lower,upper=upper,expression=flow.root.describe())
        response['derivation'] = dict(kind='records',collection='perspectives',counts=counts)
    return response


def positional(query,notebook):
    count = re.fullmatch(r'how many (?:(non-)?(\w+) )?(?:things|objects|items) '
                         r'(?:(.+?) )?(?:to the )?(left|right) of (?:the )?(.+)',query)
    attribute = re.fullmatch(r'what (?:is the colou?r of|colou?r is) (?:the )?(.+)',query)
    compare = re.fullmatch(r'is (?:the )?(.+) (\w+)',query)
    if compare and compare[2] not in COLORS:
        return
    if not (count or attribute or compare):
        return
    requested = None
    if count and count[3] and count[3] not in ('are','are there','to the'):
        parsed = scope(count[3].split(),notebook)
        if not parsed or parsed[1]:
            raise ValueError('Unsupported positional scope.')
        requested = parsed[0]
    return requested,(count,attribute,compare)


def relative(query,report):
    """Select by identity or position in an ordered inventory of single items."""
    from rulelab.composition import literal, item
    from rulelab.language.derivation import Inputs, op, every
    from rulelab.language.expressions import lookup
    count,attribute,compare = query
    rows = [asdict(g) for g in report.groups]
    if not rows or any(r['qty']!=1 or not r['color'] for r in rows):
        raise ValueError('Expected individual objects of known color.')
    inputs = Inputs()
    colors = inputs.observe('color',[r['color'] for r in rows])
    target = count[5] if count else (attribute or compare)[1]
    far = re.fullmatch(r'(?:object|thing|item) (?:furthest|farthest) from (?:the )?(.+)',target)
    if far:
        target = far[1]
    named = re.fullmatch(r'(\w+) (?:object|thing|item)',target)
    column = colors if named else inputs.observe('item',[r['item'] for r in rows])
    key = inputs.observe('reference',named[1] if named else singular(target))
    unique = op('==',op('count',column,key),literal(1))
    index = op('index',column,key)
    if count:
        positions = op('range',literal(0),op('size',colors))
        i = item(positions)
        tests = [op('<' if count[4]=='left' else '>',i,index)]
        if count[2]:
            color = op('==',lookup(colors,i),inputs.observe('color qualifier',count[2]))
            tests.append(op('not',color) if count[1] else color)
        value = op('size',op('filter',positions,every(*tests)))
    else:
        if far:
            end = op('-',op('size',colors),literal(1))
            other = op('-',end,index)
            unique = every(unique,op('not',op('==',index,other)))
            index = op('if',op('<',index,other),end,literal(0))
        value = lookup(colors,index)
        if compare:
            value = op('==',value,inputs.observe('color qualifier',compare[2]))
    from rulelab.flow.expression import Expr
    guarded = op('if',unique,value,Expr('missing'))
    return inputs.finish(guarded,'yesno' if compare else 'text')
