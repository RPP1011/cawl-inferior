"""Bind record questions against the observed schema, never against answer choices."""
from itertools import product
from math import prod
import re

from logic import NUM
from rulelab.flow.expression import BOUNDS
from rulelab.language.reading import Bound
from world_data import Table, scalar, view, Unknown
from world_program import Plan, parse_question


NUMBER = r'[+-]?\d{1,15}(?:\.\d+)?'
FIELD = r'[^\W\d]\w*(?:\s*\(\w+\))?'
ROW_START = re.compile(r'(?<!\S)[\w-]+\s*,\s*'+NUMBER+r'(?=,|\s|$)')
WORD = re.compile(NUMBER+r'|>=|<=|!=|>|<|=|[\w]+|[^\s,?!.]')
LOCAL = 'input_rows'
# Adjectives constrain the field independently of the ordering relation.
ATTRIBUTES = {'older':'age','younger':'age','old':'age','years':'age',
              'taller':'height','shorter':'height','tall':'height',
              'weigh':'weight','weighs':'weight','weighing':'weight',
              'heavier':'weight','lighter':'weight','heavy':'weight',
              'longer':'length','cheaper':'price','wider':'width'}
LINKS = set('that which are is were was have has having with whose of the a an than where there and do'.split())
GENERIC = set('rows records items entries observations'.split())


def inline(stem):
    """Read a delimited header and repeated label + numeric columns, even if lines collapsed."""
    if stem.count(',')<2:
        return
    match = ROW_START.search(stem)
    if not match:
        return
    header = re.split(r'[:\n]',stem[:match.start()].rstrip())[-1].strip()
    names = [s.strip().casefold() for s in header.split(',')]
    if not 2<=len(names)<=24 or not all(re.fullmatch(FIELD,n) for n in names):
        return
    if len(set(names))!=len(names):
        raise ValueError('Repeated field name.')
    names = [s.replace(' (','_').replace(')','') for s in names]
    if len(set(names))!=len(names):
        raise ValueError('Conflicting columns.')
    pattern = re.compile(r'([\w-]+)'+(r'\s*,\s*('+NUMBER+')')*(len(names)-1)+r'(?=\s|[.;]|$)')
    rows = []
    pos = match.start()
    while m:=pattern.match(stem,pos):
        values = [float(x) if '.' in x else int(x) for x in m.groups()[1:]]
        rows.append(dict(zip(names,[m[1],*values])))
        pos = re.compile(r'[\s;]*').match(stem,m.end()).end()
    if not rows or ROW_START.match(stem,pos):
        raise ValueError('Incomplete record.')
    tail = stem[pos:].lstrip(' .\n')
    # Illustrations of the fields are not additional observations.
    if tail.lower().startswith(('for example:', 'for instance:')):
        tail = tail.partition('. ')[2].strip()
    return Table.observe(LOCAL,rows,'inline'),tail


def schema(table):
    return sorted({k for row in table.rows for k in row})


def operators(grammar):
    """The same learned comparisons and numerical bounds used to bind Flow."""
    known = {k:v[0] for k,v in BOUNDS.items()}
    for form,names in grammar.lexicon.items():
        for name in names:
            if name.startswith('compare '):
                known[form] = name.split()[1]
    known.update({(s,):s for s in ('<','>','<=','>=','=','!=')})
    return sorted(known.items(),key=lambda kv:-len(kv[0]))


def condition(words,columns,ops):
    """Each clause must account for its field, operator and value."""
    for i in range(len(words)):
        for phrase,op in ops:
            j = i+len(phrase)
            if tuple(words[i:j])!=phrase or j>=len(words):
                continue
            if words[j]=='to':
                j += 1
            if j>=len(words):
                continue
            x = words[j]
            if x in NUM:
                value = NUM.index(x)
            elif re.fullmatch(NUMBER,x):
                value = float(x) if '.' in x else int(x)
            else:
                continue
            if not scalar(value):
                raise ValueError('Unsupported threshold.')
            cues = words[:i]+words[j+1:]
            if phrase[0] in ATTRIBUTES:
                cues.append(phrase[0])
            candidates = set(columns)
            for word in cues:
                if word in LINKS:
                    continue
                keys = {word,ATTRIBUTES.get(word,word)}
                candidates &= {c for c in columns if c.casefold() in keys
                               or set(c.casefold().split('_')) & keys}
            if not candidates:
                raise ValueError('Unresolved field or qualifier in '+ ' '.join(words))
            return [(c,'=' if op=='==' else op,value) for c in sorted(candidates)]
    raise ValueError('Unresolved condition in '+ ' '.join(words))


def programs(world,source,table,question,*,local=False):
    grammar = world.relation_grammar()
    words = WORD.findall(question.casefold().strip(' .?!'))
    if len(words)>120:
        raise ValueError('Question exceeds the binding budget.')
    readings = [r for r in grammar.read(tuple(words)) if r.start==0 and r.name=='size']
    if not readings:
        raise ValueError('Missing or unsupported aggregation.')
    words = words[readings[0].stop:]
    if words[:1]==['the']:
        words = words[1:]
    if not words or (not local and words[0]!=source and words[0] not in GENERIC):
        raise ValueError('Unresolved collection.')
    words = words[1:]
    if words[:1]==['in'] and words[1:2]==[source]:
        words = words[2:]
    columns = [k for k in schema(table) if any(type(r.get(k)) in (int,float) for r in table.rows)]
    ops = operators(grammar)
    filters = []
    if words and words!=['are','there']:
        for group in ' '.join(words).split(' and '):
            filters.append(condition(group.split(),columns,ops))
    if len(filters)>8 or prod(map(len,filters))>8:
        raise ValueError('Too many interpretations or filters.')
    return tuple(Plan(source,tuple(combo),'count',None) for combo in product(*filters))


def ground(world,request):
    """Recognized but incomplete requests own the turn. They cannot fall through to ranking."""
    stem = request.stem
    if len(stem)>10000:
        return
    try:
        observation = inline(stem)
        if observation:
            table,question = observation
            world.tables[LOCAL] = table
            return Bound(request,'records',programs(world,LOCAL,table,question,local=True))
        names = set(world.tables)
        words = WORD.findall(stem.casefold())
        named = names.intersection(words)
        if len(words)>=2 and (named or words[0] in ('select','sum','min','max','count')):
            plan = parse_question(stem)
            if plan and (plan.source in names or words[0]=='select' or 'where' in words
                         or 'from' in words or 'in' in words):
                return Bound(request,'records',(plan,))
        if not names or not words:
            return
        if not named and not GENERIC.intersection(words):
            return
        grammar = world.relation_grammar()
        if not any(r.start==0 and r.name=='size' for r in grammar.read(tuple(words))):
            return
        sources = sorted(named or names)
        if len(sources)>8:
            raise ValueError('Specify a collection.')
        plans = []
        for source in sources:
            plans.extend(programs(world,source,view(world,source),stem))
        if len(plans)>8:
            raise ValueError('Too many interpretations.')
        return Bound(request,'records',tuple(plans))
    except (Unknown,ValueError) as exc:
        return Bound(request,'records',reason=str(exc))


def decide(world,bound):
    """Evaluate rival plans independently. Coincident answers cannot resolve a tie."""
    request = bound.request
    trials = [world.compute(plan) for plan in bound.programs]
    if len(trials)!=1:
        return dict(source='world',answer=None,status='ambiguous' if trials else 'unknown',
                    reason=bound.reason or 'Specify the collection or field.',interpretations=trials)
    result, = trials
    if result['status']!='computed' or not request.choices:
        return result
    from rulelab.language.reading import choose
    return choose(request,result.pop('answer'),**result)
