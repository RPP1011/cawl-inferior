"""Compose the shared grammar's readings into one checked expression."""
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import lru_cache
import json
from pathlib import Path
import re

from flow_expression import (BOUNDS, FILTERS, MAPS, OPS_FLOW, REDUCE, SCANS,
                             Binding, Expr, Flow, Scan)
from relation_algebra import FLAG, NUMBER, UNKNOWN, Program, element
from relation_grammar import HEADS, trained

NUMBER_WORDS = 'zero one two three four five six seven eight nine ten'.split()

@lru_cache(maxsize=2)
def vocabulary(*,stock=False):
    grammar = deepcopy(trained())
    for xs,ys,words in json.loads(Path(__file__).with_name('flow_lessons.json').read_text()):
        grammar.teach(xs,ys,words,operators=OPS_FLOW)
    if not stock:
        from relation_induction import restore
        grammar.retrieval = json.loads(Path(__file__).with_name('retrieved_lessons.json').read_text())
        restore(grammar,grammar.retrieval)
    return grammar


def number(word):
    if word in NUMBER_WORDS:
        return NUMBER_WORDS.index(word)
    if word.isdecimal() and len(word)<=4:
        return int(word)


def measured(words,reading):
    i = reading.start
    n = number(words[i-1]) if i else None
    if n is None:
        return None
    for op in BOUNDS:
        start = i-1-len(op)
        if start>=0 and words[start:i-1]==op:
            return Term(reading.name,' '.join(words[start:reading.stop]),
                          bound=op,limit=n,span=(start,reading.stop))


def comparison_start(words,offsets,text,reading):
    """Skip an optional connector, preserving the sign and decimal boundary."""
    j = reading.stop
    if words[j:j+1]==('to',):
        j += 1
    if (j>=len(words) or text[offsets[j-1].end():offsets[j].start()].strip()
            or re.match(r'[.,]\d',text[offsets[j].end():])):
        return None
    return j


def argument(index,t):
    return Expr('argument',declared=t,value=index)


@dataclass(frozen=True)
class Term:
    """A lexical occurrence before binding. Its consumer determines how it is lifted."""
    op: str
    phrase: str
    span: tuple
    negate: bool = False
    bound: tuple = ()
    limit: int | None = None
    program: Program | Scan | None = None
    evidence: str = ''

    @property
    def predicate(self):
        return self.op in FILTERS or bool(self.bound)

    @property
    def label(self):
        label = 'test '+('not ' if self.negate else '')+self.op
        if self.bound:
            label += ' '+BOUNDS[self.bound][0]+' '+('argument 2' if self.limit is None else str(self.limit))
        return label

    def note(self,label):
        return Binding(label,self.op,self.phrase,self.span,self.evidence,self.program)

    def extent(self):
        return argument(1,NUMBER) if self.limit is None else Expr('literal',value=self.limit)

    def test(self,x):
        y = x if self.op=='identity' else Expr(self.op,(x,))
        if self.bound:
            y = Expr(BOUNDS[self.bound][0],(y,self.extent()))
        return Expr('not',(y,)) if self.negate else y

    def apply(self,x):
        if self.op in ('first','last'):
            return Expr('take' if self.op=='first' else 'tail',(x,self.extent()),
                        binding=self.note('scope '+self.op))
        if self.predicate:
            if x.type.kind!='sequence':
                return replace(self.test(x),binding=self.note(self.label))
            item = Expr('item',declared=element(x.type))
            return Expr('filter',(x,self.test(item)),binding=self.note(self.label))
        if self.op in MAPS and x.type.kind=='sequence':
            item = Expr('item',declared=element(x.type))
            return Expr('map',(x,Expr(self.op,(item,))),binding=self.note('map '+self.op))
        y = Expr(self.op,(x,),program=self.program)
        label = ('state' if y.type.kind=='sequence' else
                 'reduce' if x.type.kind=='sequence' else 'apply')
        return replace(y,binding=self.note(label+' '+self.op))


def connector(words,a,b,grammar):
    """Use the direction learned from demonstrations, including nominal articles."""
    gap = words[a.span[1]:b.span[0]]
    forms = tuple(w for w in gap if w not in ('a','an','the','its'))
    votes = grammar.links.get(gap) or grammar.links.get(forms)
    if votes:
        if votes[0]==votes[1]:
            raise ValueError('Conflicting directions')
        return int(votes[1]>votes[0])


def order(terms,words,grammar):
    """Learned links impose dependencies. Keep the defaults for unmarked modifiers."""
    # A sequencing link joins completed expressions, so it also constrains
    # nonadjacent words in the two subexpressions.
    edges = [connector(words,a,b,grammar) for a,b in zip(terms,terms[1:])]
    if 0 in edges:
        i = edges.index(0)+1
        return order(terms[:i],words,grammar)+order(terms[i:],words,grammar)
    # Repetition in descriptions is common. Keep distinct applications
    # when linked, and the final mention of an otherwise repeated reading.
    unique = {}
    for i,t in enumerate(terms):
        key = (t.op,t.negate,t.bound,t.limit)
        if key in unique and all(e==1 for e in edges[unique[key][0]:i]):
            key += (i,)
        unique[key] = (i,t)
    nodes = list(unique.values())
    def preference(t):
        if t.op in ('first','last'):
            return 0
        if t.op in SCANS or isinstance(t.program,Scan):
            return 1
        if t.predicate:
            return 2
        if t.op in MAPS:
            return 3
        return 4
    # Resolve only where syntax supplies an order for noncommuting peers.
    # Multiple predicates over the same item can be conjoined.
    prior = {}
    for i,t in nodes:
        k = preference(t)
        if k in prior and not t.predicate and not all(e==1 for e in edges[prior[k]:i]):
            raise ValueError('Unordered operations')
        prior[k] = i
    result = []
    while nodes:
        waiting = {i-1 for i,_ in nodes if i and edges[i-1]==1}
        chosen = min((p for p in nodes if p[0] not in waiting),key=lambda p:preference(p[1]))
        nodes.remove(chosen)
        result.append(chosen[1])
    return result


def compose(terms,words,grammar,source):
    """A predicate used by a quantifier projects flags instead of removing rows."""
    ordered = order(terms,words,grammar)
    x = source
    for t in ordered:
        if t.op in ('any','all'):
            tests = []
            while x.op=='filter':
                source,pred = x.children
                tests.insert(0,replace(pred,binding=x.binding))
                x = source
            if not tests:
                raise ValueError('Quantifier without a predicate')
            body = tests[0] if len(tests)==1 else Expr('all',(Expr('flags',tuple(tests)),))
            x = Expr('map',(x,body))
        x = t.apply(x)
    return x


def as_term(row,grammar):
    return Term(row.name,row.phrase,(row.start,row.stop),program=grammar.definitions.get(row.name),
                evidence=grammar.evidence.get(row.phrase,''))


def whole_check(words,offsets,text,rows,end,series,params,grammar):
    """Both operands of a comparison may be composed expressions."""
    if not rows:
        return None
    start = rows[0].start
    source = argument(0,series)
    if len(rows)==1 and rows[0].name in OPS_FLOW:
        r = rows[0]
        if r.name not in ('all','any') and OPS_FLOW[r.name].infer(series)==FLAG:
            if set(words[r.stop:end])-HEADS-{'it','is','are'}:
                return None
            return Expr(r.name,(source,),binding=as_term(r,grammar).note('check '+r.name))
    comparisons = [i for i,r in enumerate(rows) if isinstance(grammar.definitions.get(r.name),tuple)]
    if len(comparisons)!=1 or not comparisons[0]:
        return None
    i = comparisons[0]
    cmp = rows[i]
    left,right = rows[:i],rows[i+1:]
    plain = HEADS | {'of','in','its','the','is','are','a','it'}
    if params:
        plain = plain | {params[0].casefold()}
    def measure(group,begin,stop):
        covered = {k for r in group for k in r.positions}
        if (not group or any(words[k] not in plain for k in range(begin,stop) if k not in covered)
                or any(r.name not in REDUCE|MAPS|FILTERS|set(SCANS)
                       and not isinstance(grammar.definitions.get(r.name),(Program,Scan)) for r in group)):
            return None
        expr = compose([as_term(r,grammar) for r in group],words,grammar,source)
        return expr if expr.type==NUMBER else None
    # Distinguish a modifier of the selected items from a test of the total.
    if any(r.name in FILTERS for r in left) and 'is' not in words[left[-1].stop:cmp.start]:
        return None
    lhs = measure(left,start,cmp.start)
    j = comparison_start(words,offsets,text,cmp)
    if lhs is None or j is None or j>=end:
        return None
    arg = tuple(re.findall(r'[^\W_]+',params[1].casefold())) if len(params)==2 else ()
    if arg and end-j>=len(arg) and words[end-len(arg):end]==arg:
        prefix = words[j:end-len(arg)]
        if (len(prefix)>5 or any(not w.isalpha() or w in NUMBER_WORDS for w in prefix)
                or (prefix and prefix[0] not in ('a','an','the','its') and not right)
                or any(text[offsets[k-1].end():offsets[k].start()].strip() not in ('','_')
                       for k in range(j+1,end))
                or set(prefix)&{'of','from','by','with','plus','minus','times','twice','over','divided','is'}
                or (right and (len(right)!=1 or right[0].name not in ('low','high')
                    or right[0].stop>=end-len(arg)))):
            return None
        rhs = argument(1,NUMBER)
        label = 'argument 2'
    elif right:
        rhs = measure(right,j,end)
        if rhs is None:
            return None
        label = rhs.op
    elif j+1==end and (n:=number(words[j])) is not None:
        rhs = Expr('literal',value=n)
        label = str(n)
    else:
        return None
    symbol = BOUNDS[grammar.definitions[cmp.name]][0]
    note = Binding(f'check {lhs.op} {symbol} {label}',lhs.op,' '.join(words[start:end]),
                   (start,end),grammar.evidence.get(cmp.phrase,''))
    return Expr(symbol,(lhs,rhs),binding=note)

def whole_flow(words,offsets,text,rows,inputs,params,grammar):
    """Coordinate independent whole-input predicates using the existing flag reducers."""
    if not rows or len(words)==160:
        return None
    # Keep conjunctions inside a learned comparison intact. Discard any
    # complete introductory sentence before the first meaningful reading.
    start = rows[0].start
    while start and not re.search(r'[.?!]',text[offsets[start-1].end():offsets[start].start()]):
        start -= 1
    if set(words[start:]) & {'not','never','unless','instead','except','ignore','exclude',
                             'excluding','without','only','neither','nor'}:
        return None
    inside = {i for r in rows for i in r.positions}
    links = [i for i in range(start,len(words)) if words[i] in ('and','or') and i not in inside]
    if len(links)>3 or len({words[i] for i in links})>1:
        return None
    checks = []
    for end in [*links,len(words)]:
        group = [r for r in rows if start<=r.start<end]
        clause = whole_check(words,offsets,text,group,end,inputs[0],params,grammar)
        if not clause:
            return None
        checks.append(clause)
        start = end+1
    link = words[links[0]] if links else ''
    op = 'any' if link=='or' else 'all'
    note = Binding('reduce '+op,op,link or 'single condition',(links[0],links[0]+1) if links else ())
    return Expr(op,(Expr('flags',tuple(checks)),),binding=note)


def compile_flow(intent,inputs,result,params=(),*,audit=None):
    """Only expose closed, result-compatible plans to the verifier."""
    try:
        root = bind(intent,inputs,result,params,audit)
        if root is None or not result.accepts(root.type):
            return None
        if {n.value for n in root.walk() if n.op=='argument'}!=set(range(len(inputs))):
            return None
        return Flow(root,tuple(inputs))
    except ValueError:
        return None


def bind(intent,inputs,result,params,audit):
    if (not inputs or len(inputs)>2 or inputs[0].kind!='sequence'
            or (len(inputs)==2 and inputs[1]!=NUMBER)
            or (result!=FLAG and element(inputs[0]) not in (NUMBER,UNKNOWN))):
        return None
    normalized = intent.casefold()
    offsets = list(re.finditer(r'[^\W_]+',normalized))[:160]
    words = tuple(m[0] for m in offsets)
    grammar = vocabulary()
    readings = list(grammar.read(words))
    if audit is not None:
        from world_construction import spans
        audit['route'] = 'unbound flow'
        audit['readings'] = list(spans(words,readings))
    # A comparator may itself contain a superlative or a quantifier.
    used = {i for r in readings if r.name=='digits' and (test:=measured(words,r))
            for i in range(r.start-1-len(test.bound),r.start)}
    readings = [r for r in readings if not r.positions & used]
    if len(words)==160 or len(readings)>32:
        return None
    names = {r.name for r in readings}
    if result==FLAG:
        whole = whole_flow(words,offsets,normalized,readings,inputs,params,grammar)
        if whole:
            return whole
        if element(inputs[0]) not in (NUMBER,UNKNOWN):
            return None
    if not names.intersection(FILTERS|MAPS|set(SCANS)|{'digits'}|grammar.definitions.keys()):
        return None
    # A shorter reading must not silently absorb a rejected qualifier.
    # Provenance never determines eligibility for the numeric planner.
    for r in readings:
        for phrase in grammar.unresolved:
            if len(phrase)>r.stop-r.start and any(words[i:i+len(phrase)]==phrase
                    for i in range(max(0,r.stop-len(phrase)),r.start+1)):
                return None
    # Scope, filtering and projection do not commute. Avoid inventing an
    # order when the text describes a different domain or a disjunction.
    if set(words) & {'index','indices','positions','position','except','unless','instead'}:
        return None
    exclude = next((i for i,w in enumerate(words) if w in ('exclude','excluding','ignore','skip')),len(words))
    inside = {i for r in readings if isinstance(grammar.definitions.get(r.name),tuple)
              for i in r.positions}
    if any(i not in inside and w==('or' if i<exclude else 'and') for i,w in enumerate(words)):
        return None
    terms = []
    for r in readings:
        op = r.name
        definition = grammar.definitions.get(op)
        if isinstance(definition,tuple):
            j = comparison_start(words,offsets,normalized,r)
            if j is None:
                return None
            limit = number(words[j])
            if limit is None and not (len(params)==2 and params[1].casefold()==words[j]):
                return None
            if (r.start and words[r.start-1] in ('not','never')) or r.start>exclude:
                return None
            term = Term('identity',' '.join(words[r.start:j+1]),(r.start,j+1),
                        bound=definition,limit=limit,evidence=grammar.evidence.get(r.phrase,''))
        elif op in ('first','last'):
            if r.stop>=len(words):
                return None
            arg = words[r.stop]
            n = number(arg)
            if n is None and not (len(params)==2 and params[1].casefold()==arg):
                return None
            term = Term(op,r.phrase+' '+arg,(r.start,r.stop+1),limit=n)
        elif op in FILTERS:
            local_not = r.start>0 and words[r.start-1]=='not'
            if op=='integer' and r.start<exclude and not local_not:
                continue
            term = Term(op,r.phrase,(r.start-local_not,r.stop),negate=(r.start>exclude)!=local_not)
        elif op=='digits':
            term = measured(words,r)
            if not term:
                return None
        elif op in MAPS|REDUCE|set(SCANS) or isinstance(definition,(Program,Scan)):
            if op=='sum' and r.phrase in ('number of','how many','count','number'):
                continue
            if op in ('any','all') and result!=FLAG:
                continue
            term = as_term(r,grammar)
        else:
            return None
        terms.append(term)
    if not terms or len(terms)>16 or not any(t.predicate or t.op in MAPS|set(SCANS) or t.program for t in terms):
        return None
    x = compose(terms,words,grammar,argument(0,inputs[0]))
    if x.type.kind=='sequence' and result.kind=='sequence':
        return Expr('collect',(x,),binding=Binding('reduce collect','collect','sequence result'))
    return x
