"""Bind record questions against the observed schema, never against answer choices."""
from functools import lru_cache
from itertools import product
from dataclasses import dataclass
from pathlib import Path
import json
from math import prod
import re

from logic import NUM
from rulelab.relational.grammar import Grammar, tokens
from rulelab.flow.expression import BOUNDS
from rulelab.language.reading import Bound
from world_data import Table, scalar, view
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


def inline(stem,source):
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
    def record(row):
        values = [float(x) if '.' in x else int(x) for x in row.groups()[1:]]
        return dict(zip(names,[row[1],*values]))
    rows = []
    pos = match.start()
    separator = re.compile(r'[\s;]*')
    while m:=pattern.match(stem,pos):
        rows.append(record(m))
        pos = separator.match(stem,m.end()).end()
    if not rows or ROW_START.match(stem,pos):
        raise ValueError('Incomplete record.')
    tail = stem[pos:].lstrip(' .\n')
    # Illustrations of the fields are not additional observations.
    if tail.lower().startswith(('for example:', 'for instance:')):
        tail = tail.partition('. ')[2].strip()
    # Apply explicit row insertions in this request's private snapshot.
    # A partial update is never treated as if it had succeeded.
    from rulelab.relations import SYN
    edits = []
    while ':' in tail:
        statement,_,data = tail.partition(':')
        verbs = {SYN.get(w,w) for w in tokens(statement)}
        if not verbs.intersection({'add','insert','append'}) or len(statement)>160:
            break
        data = data.lstrip()
        row = pattern.match(data)
        if not row:
            raise ValueError('Incomplete inserted row.')
        if verbs.intersection({'no','not','never','unless','if'}):
            raise ValueError('Unresolved conditional update.')
        entry = record(row)
        rows.append(entry)
        edits.append(dict(op='insert',row=entry))
        tail = data[row.end():].lstrip(' .\n')
    prefix = stem[:match.start()].rstrip()
    subject = tokens(prefix[:len(prefix)-len(header)].rstrip(' :\n'))
    return Table.observe(source,rows,'inline'),tail,subject[-1] if subject else '',edits


def schema(table):
    return sorted({k for row in table.rows for k in row})


@lru_cache(maxsize=1)
def measurements():
    from rulelab.relational.induction import hypotheses
    comparisons = {name:h.operator for name,h in hypotheses().items() if name.startswith('compare ')}
    examples = json.loads(Path(__file__).with_name('measurements.json').read_text())
    grammar = Grammar()
    for pairs,truth,phrases in examples:
        grammar.teach([tuple(pair) for pair in pairs],truth,phrases,operators=comparisons)
    return {form:next(iter(names)).split()[1] for form,names in grammar.lexicon.items()}


def operators(grammar):
    """The same learned comparisons and numerical bounds used to bind Flow."""
    known = {k:v[0] for k,v in BOUNDS.items()}
    known.update(measurements())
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


@dataclass(frozen=True)
class Extreme:
    measure: Plan
    identity: str

    def run(self,world):
        first = world.compute(self.measure)
        if first['status']!='computed':
            return first
        select = Plan(self.measure.source,((self.measure.column,'=',first['answer']),),
                      'select',self.identity)
        result = world.compute(select)
        result['measurement'] = first
        if result['status']=='computed':
            values = result['answer']
            if len(values)!=1:
                return dict(result,answer=None,status='ambiguous',reason='No unique extremum.')
            result['answer'] = values[0]
        return result


# Adjective forms connect a measurement to an ordinary min or max query.
SCALES = {
    'age':('youngest','oldest'), 'height':('shortest','tallest'),
    'weight':('lightest','heaviest'), 'price':('cheapest','priciest'),
    'temperature':('coldest','hottest'), 'speed':('slowest','fastest'),
    'width':('narrowest','widest'), 'length':('shortest','longest')
}


def extrema(source,table,words,subject,grammar):
    if words[:1] not in (['which'],['who'],['what']):
        return ()
    identity = [c for c in schema(table) if all(isinstance(r.get(c),str) for r in table.rows)]
    if len(identity)!=1:
        return ()
    from rulelab.language.inventory import singular
    cues = [w for w in words[1:] if w not in LINKS and w not in GENERIC
            and w!=identity[0] and singular(w)!=singular(subject)]
    plans = []
    for c in schema(table):
        base = c.split('_')[0]
        if c in identity:
            continue
        for i,op in enumerate(('min','max')):
            forms = SCALES.get(base)
            reducer = ('low','high')[i]
            if ((forms and cues==[forms[i]]) or (len(cues)==2 and cues[1] in (base,c)
                    and reducer in grammar.lexicon.get((cues[0],),()))):
                plans.append(Extreme(Plan(source,(),op,c),identity[0]))
    return tuple(plans)


def programs(world,source,table,question,*,local=False,subject=None):
    grammar = world.relation_grammar()
    words = WORD.findall(question.casefold().strip(' .?!'))
    if len(words)>120:
        raise ValueError('Question exceeds the binding budget.')
    readings = [r for r in grammar.read(tuple(words)) if r.start==0 and r.name=='size']
    if not readings:
        choices = extrema(source,table,words,subject or source,grammar)
        if choices:
            return choices
        raise ValueError('Missing or unsupported aggregation.')
    words = words[readings[0].stop:]
    if words[:1]==['the']:
        words = words[1:]
    if not words or words[0] in LINKS or (not local and words[0]!=source and words[0] not in GENERIC):
        raise ValueError('Unresolved collection.')
    if local and subject and subject not in ('table','data') and words[0] not in GENERIC:
        from rulelab.language.inventory import singular
        if singular(subject)!=singular(words[0]):
            raise ValueError('Unresolved subject.')
    words = words[1:]
    if words[:1]==['in'] and words[1:2]==[source]:
        words = words[2:]
    columns = [k for k in schema(table) if any(type(r.get(k)) in (int,float) for r in table.rows)]
    ops = operators(grammar)
    filters = []
    if words[-3:] in (['in','the','table'],['in','the','collection']):
        words = words[:-3]
    if words and words!=['are','there']:
        if words[0]=='and' or words[-1]=='and' or 'or' in words:
            raise ValueError('Incomplete or unsupported conjunction.')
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
        from rulelab.language.inventory import singular
        sources = {}
        changes = []
        question = stem
        while observation:=inline(question,LOCAL+str(len(sources))):
            if len(sources)>=8:
                raise ValueError('Too many input tables.')
            name = LOCAL+str(len(sources))
            table,question,subject,edits = observation
            changes.extend(dict(edit,collection=name) for edit in edits)
            world.tables[name] = table
            sources[name] = subject
        if sources:
            nouns = {singular(w) for w in tokens(question)}
            selected = [k for k,v in sources.items() if singular(v) in nouns]
            if len(sources)>1 and len(selected)!=1:
                raise ValueError('Specify one input table.')
            source = selected[0] if selected else next(iter(sources))
            plans = programs(world,source,world.tables[source],question,local=True,subject=sources[source])
            return Bound(request,'records',plans,changes=tuple(changes))
        names = set(world.tables)
        words = WORD.findall(stem.casefold())
        named = names.intersection(words)
        if len(words)>=2 and (named or words[0] in ('select','sum','min','max','count')):
            try:
                plan = parse_question(stem)
            except ValueError:
                if not named:
                    raise
                plan = None
            if plan and (plan.source in names or words[0]=='select' or 'where' in words
                         or 'from' in words or 'in' in words):
                return Bound(request,'records',(plan,))
        from rulelab.language.perspective import ground_reports
        if not named and (reading:=ground_reports(world,request)):
            return reading
        if not names or not words:
            return
        if not named and not GENERIC.intersection(words):
            return
        if named and words[0] not in ('how','which','who','what','count','select','sum','min','max'):
            if not any(r.start==0 for r in world.relation_grammar().read(tuple(words))):
                return
        from world_data import RESERVED
        sources = sorted(named or names-RESERVED)
        if not sources:
            return
        if len(sources)>8:
            raise ValueError('Specify a collection.')
        plans = []
        for source in sources:
            plans.extend(programs(world,source,view(world,source),stem))
        if len(plans)>8:
            raise ValueError('Too many interpretations.')
        return Bound(request,'records',tuple(plans))
    except ValueError as exc:
        return Bound(request,'records',reason=str(exc))


def decide(world,bound):
    """Evaluate rival plans independently. Coincident answers cannot resolve a tie."""
    request = bound.request
    if any(type(p) is not Plan and not (type(p) is Extreme and type(p.measure) is Plan)
           for p in bound.programs):
        raise ValueError('Expected a record plan.')
    trials = [plan.run(world) if isinstance(plan,Extreme) else world.compute(plan)
              for plan in bound.programs]
    if bound.operation=='union':
        from rulelab.language.inventory import overlap
        return overlap(trials)
    if len(trials)!=1:
        return dict(source='world',answer=None,status='ambiguous' if trials else 'unknown',
                    reason=bound.reason or 'Specify the collection or field.',interpretations=trials)
    result, = trials
    if result['status']=='computed':
        source = result['program']['from']
        result['derivation'] = dict(kind='records',collection=source)
        table = view(world,source) if source=='perspectives' else world.tables.get(source)
        if table and table.origin in ('inline','perspectives'):
            result['derivation']['observations'] = list(table.rows)
    if bound.changes:
        result['changes'] = list(bound.changes)
    if result['status']!='computed' or not request.choices:
        return result
    from rulelab.language.reading import choose
    return choose(request,result.pop('answer'),**result)
