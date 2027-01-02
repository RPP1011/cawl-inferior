"""Compose the shared grammar's readings into one checked expression."""
from copy import deepcopy
from itertools import groupby, product
from dataclasses import dataclass, replace
from functools import lru_cache
import json
from pathlib import Path
import re

from rulelab.flow.expression import (BOUNDS, FILTERS, MAPS, OPS_FLOW, REDUCE, SCANS,
                             Binding, Expr, Flow, Scan)
from rulelab.flow.definitions import teach
from rulelab.relational.algebra import FLAG, NUMBER, ROWS, Program, element, seq
from rulelab.relational.grammar import CONTEXT, HEADS, trained
from rulelab.composition import apply, arguments, compose, item, compositions, connector, OrderLimit

NUMBER_WORDS = 'zero one two three four five six seven eight nine ten'.split()


@lru_cache(maxsize=2)
def vocabulary(*,stock=False):
    grammar = deepcopy(trained())
    lessons = json.loads(Path(__file__).with_name('flow_lessons.json').read_text())
    for xs,ys,words in lessons['operations']:
        grammar.teach(xs,ys,words,operators=OPS_FLOW)
    learn_order(grammar,lessons['order'])
    teach(grammar,lessons['expressions'])
    from rulelab.flow import infix
    infix.learn(grammar,lessons['infix'])
    if not stock:
        from rulelab.relational.induction import restore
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


def is_predicate(name,definition):
    return name in FILTERS or isinstance(definition,Flow) and definition.root.type==FLAG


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
    slice_input: bool = False
    lift: bool = False
    program: Program | Scan | Flow | None = None
    evidence: str = ''
    links: tuple = ()

    @property
    def predicate(self):
        return bool(self.bound) or is_predicate(self.op,self.program)

    @property
    def label(self):
        label = 'test '+('not ' if self.negate else '')+self.op
        if self.bound:
            label += ' '+BOUNDS[self.bound][0]+' '+('argument 2' if self.limit is None else str(self.limit))
        return label

    def note(self,label):
        return Binding(label,self.op,self.phrase,self.span,self.evidence,self.program,self.links)

    def extent(self):
        return argument(1,NUMBER) if self.limit is None else Expr('literal',value=self.limit)

    def test(self,x):
        y = x if self.op=='identity' else Expr(self.op,(x,))
        if self.bound:
            y = Expr(BOUNDS[self.bound][0],(y,self.extent()))
        return Expr('not',(y,)) if self.negate else y

    def bind(self,x):
        if self.op=='size' and x.op=='map':
            raise ValueError('Counting mapped values discards the projection')
        if self.lift:
            if x.type.kind not in ROWS:
                raise ValueError('Lifting requires rows')
            return apply(x,self.op,'map',binding=self.note('map '+self.op))
        if self.slice_input:
            return Expr('take' if self.op=='first' else 'tail',(x,self.extent()),
                        binding=self.note('scope '+self.op))
        if self.op in ('low','high') and x.type.kind in ROWS and element(x.type).kind in ROWS:
            raise ValueError('A collection of rows needs a comparison key or projection')
        if isinstance(self.program,Flow):
            return self.expand(x)
        if self.predicate:
            if x.type.kind not in ROWS:
                return replace(self.test(x),binding=self.note(self.label))
            return apply(x,self.test(item(x)),'keep',binding=self.note(self.label))
        if isinstance(self.program,Program):
            y = self.program.apply(x)
        elif self.program:
            y = Expr(self.op,(x,),program=self.program)
        else:
            # Prefer the whole operand. Lift a scalar or row operation only
            # when its signature rules out the whole value.
            try:
                y = apply(x,self.op)
            except ValueError:
                if x.type.kind not in ROWS:
                    raise
                return apply(x,self.op,'map',binding=self.note('map '+self.op))
        label = ('state' if y.type.kind=='sequence' else
                 'reduce' if x.type.kind in ROWS else 'apply')
        return replace(y,binding=self.note(label+' '+self.op))

    def expand(self,x):
        template = self.program
        root = apply(template.root,'not') if self.negate else template.root
        if len(template.inputs)>1:
            if x.op!='record' or len(x.children)!=len(template.inputs):
                raise ValueError('Expected an argument list')
            y = root
            for i,arg in enumerate(x.children):
                if arg.op!='argument' or arg.value!=i:
                    raise ValueError('Expected original operands')
                y = y.substitute(i,arg)
        elif template.inputs[0].accepts(x.type):
            y = root.substitute(0,x)
        else:
            # A fresh scope keeps a nested loop's item distinct from its row.
            if x.type.kind not in ROWS:
                raise ValueError('Incompatible expression domain')
            row = item(x)
            local = argument(0,row.type)
            body = Expr('let',(row,root.substitute(0,local)))
            mode = 'keep' if self.predicate else 'map'
            return apply(x,body,mode,binding=self.note(self.label if self.predicate else 'map '+self.op))
        return replace(y,binding=self.note(self.label if self.predicate else 'apply '+self.op))

    def signature(self,source):
        """Only compare learned precedence for compatible signatures."""
        if self.op in ('any','all'):
            source = seq(FLAG)
        try:
            expr = self.bind(argument(0,source))
        except ValueError:
            return None
        if expr.op in ('map','filter'):
            return element(source),expr.children[1].type
        if isinstance(self.program,Flow):
            return (*self.program.inputs,expr.type)
        return tuple(c.type for c in expr.children)+(expr.type,)


def learn_order(grammar,lessons):
    """Test both readings of each unmarked pair with the regular evaluator."""
    from rulelab.verification import equal
    def term(phrase):
        words = phrase.split()
        row, = grammar.read(tuple(words))
        t = as_term(row,grammar)
        if row.stop<len(words):
            if row.stop+1!=len(words) or number(words[-1]) is None:
                raise ValueError('Incomplete order demonstration')
            t = replace(t,limit=number(words[-1]),slice_input=True)
        return t

    edges = set()
    for left,right,xs,target in lessons:
        a,b = term(left),term(right)
        matches = []
        for first,second in ((a,b),(b,a)):
            try:
                expr = compose(argument(0,seq(NUMBER)),(first,second))
                if equal(expr.evaluate((xs,)),target):
                    matches.append((first.signature(seq(NUMBER)),second.signature(seq(NUMBER))))
            except (ValueError,TypeError,ArithmeticError):
                continue
        if len(matches)!=1:
            raise ValueError('Need a unique order demonstration')
        edges.add(matches[0])
    # Close the observed precedence relation. Never infer an order between
    # equal signatures or override an explicit lexical connector.
    while True:
        more = {(a,d) for a,b in edges for c,d in edges if b==c}-edges
        if not more:
            break
        edges |= more
    if any(a==b for a,b in edges):
        raise ValueError('Conflicting order demonstrations')
    grammar.precedence.update(edges)


def missing_operand(words,readings,grammar,covered):
    """An explicit link must not lose a partially recognized operand."""
    starts = {r.start for r in readings} | covered
    for row in readings:
        for link in grammar.connectors:
            end = row.stop+len(link)
            if words[row.stop:end]!=link:
                continue
            while end<len(words) and words[end] in ('a','an','the','its'):
                end += 1
            if end==len(words):
                return True
            if end not in starts and any(key[0]==words[end] for key in grammar.lexicon):
                return True
    return False


def as_term(row,grammar):
    return Term(row.name,row.phrase,(row.start,row.stop),program=grammar.definitions.get(row.name),
                evidence=grammar.evidence.get(row.phrase,''))


def whole_check(words,offsets,text,rows,end,source,params,grammar,*,scalar=1):
    """Both operands of a comparison may be composed expressions."""
    if not rows:
        return None
    start = rows[0].start
    series = source.type
    if len(rows)==1 and rows[0].name in OPS_FLOW:
        r = rows[0]
        if r.name not in ('all','any') and OPS_FLOW[r.name].infer(series)==FLAG:
            if set(words[r.stop:end])-HEADS-{'it','is','are'}:
                return None
            return Expr(r.name,(source,),binding=as_term(r,grammar).note('check '+r.name))
    # A measured property can apply to one whole input or to each bound item.
    # Use the same type check in both positions, including non-numeric reductions.
    if len(rows)==2:
        for test,measure in (rows,rows[::-1]):
            if (test.name in FILTERS and measure.name in OPS_FLOW
                    and OPS_FLOW[measure.name].infer(series)==NUMBER):
                return compose(source,(as_term(measure,grammar),as_term(test,grammar)))
    comparisons = [i for i,r in enumerate(rows) if isinstance(grammar.definitions.get(r.name),tuple)
                   or (r.name=='agree' and words[r.stop:r.stop+1]==('to',))]
    if len(comparisons)!=1 or not comparisons[0]:
        return None
    i = comparisons[0]
    cmp = rows[i]
    left,right = rows[:i],rows[i+1:]
    plain = HEADS | {'of','in','its','the','is','are','a','it'}
    if params:
        plain = plain | {params[0].casefold()}
    def measure(group,begin,stop):
        if not group or any(r.name not in REDUCE|MAPS|FILTERS|set(SCANS)
                            and not isinstance(grammar.definitions.get(r.name),(Program,Scan,Flow)) for r in group):
            return None
        # Check the words before attempting a scalar interpretation. The clause
        # may instead quantify over individual items, which bind() tries next.
        terms = [as_term(r,grammar) for r in group]
        covered = {k for r in group for k in r.positions}
        for a,b in zip(terms,terms[1:]):
            if connector(words,a,b,grammar):
                covered.update(range(a.span[1],b.span[0]))
        if any(words[k] not in plain for k in range(begin,stop) if k not in covered):
            return None
        expr, = compositions(terms,words,grammar,source)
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
        rhs = argument(scalar,NUMBER)
        label = 'argument '+str(scalar+1)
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
    symbol = '==' if cmp.name=='agree' else BOUNDS[grammar.definitions[cmp.name]][0]
    stop = end if rhs.op in ('argument','literal') else j
    note = Binding(f'check {lhs.op} {symbol} {label}',cmp.name,' '.join(words[cmp.start:stop]),
                   (cmp.start,stop),grammar.evidence.get(cmp.phrase,''))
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
    if len({words[i] for i in links})>1:
        return None
    checks = []
    for end in [*links,len(words)]:
        group = [r for r in rows if start<=r.start<end]
        clause = whole_check(words,offsets,text,group,end,argument(0,inputs[0]),params,grammar)
        if not clause:
            return None
        checks.append(clause)
        start = end+1
    link = words[links[0]] if links else ''
    op = 'any' if link=='or' else 'all'
    note = Binding('reduce '+op,op,link or 'single condition',(links[0],links[0]+1) if links else ())
    return Expr(op,(Expr('flags',tuple(checks)),),binding=note)


def compile_flow(intent,inputs,result,params=(),*,audit=None,grammar=None):
    """Callers requesting a single expression cannot break a tie."""
    try:
        flow, = compile_flows(intent,inputs,result,params,audit=audit,grammar=grammar)
        return flow
    except ValueError:
        return None


def compile_flows(intent,inputs,result,params=(),*,audit=None,grammar=None):
    """Only expose closed, result-compatible plans to the verifier."""
    if audit is None:
        audit = {}
    try:
        roots = bind(intent,inputs,result,params,audit,grammar or vocabulary()) or ()
        unique = {}
        for root in roots:
            if not result.accepts(root.type):
                continue
            if {n.value for n in root.walk(free_only=True) if n.op=='argument'}!=set(range(len(inputs))):
                continue
            # Distinct phrase spans may describe exactly the same program.
            unique.setdefault(root.describe(),Flow(root,tuple(inputs)))
        if audit.get('unread') and len(unique)>1:
            audit['route'] = 'incomplete flow'
            return ()
        return tuple(unique.values())
    except OrderLimit:
        raise
    except ValueError:
        return ()


def gaps(words,readings,grammar,params):
    """Positions that need evidence before a lexical proposal can close a reading."""
    covered = {i for r in readings for i in r.positions}
    context = HEADS | CONTEXT | {'python'} | {p.casefold() for p in params}
    for left,right in zip(readings,readings[1:]):
        if left.stop<=right.start and words[left.stop:right.start] in grammar.connectors:
            covered.update(range(left.stop,right.start))
    return {i for i,w in enumerate(words) if i not in covered and w not in context and number(w) is None}


def bind(intent,inputs,result,params,audit,grammar):
    if not inputs:
        return ()
    normalized = intent.casefold()
    offsets = list(re.finditer(r'[^\W_]+',normalized))[:160]
    words = tuple(m[0] for m in offsets)
    readings = list(grammar.read(words))
    if audit is not None:
        from rulelab.construction import spans
        audit['route'] = 'unbound flow'
        audit['readings'] = list(spans(words,readings))
    # A comparator may itself contain a superlative or a quantifier.
    measures = {(r.start,r.stop):test for r in readings if r.name=='digits'
                and (test:=measured(words,r))}
    used = {i for (start,_),test in measures.items() for i in range(test.span[0],start)}
    readings = [r for r in readings if not r.positions & used
                and ((r.start,r.stop) not in measures or r.name=='digits')]
    if len(words)==160 or len(readings)>32 or missing_operand(words,readings,grammar,used):
        return None
    from rulelab.flow import infix
    linked = infix.read(normalized,words,offsets,inputs,result,params,grammar,audit)
    if linked is not None:
        return linked
    # A span with several learned meanings contributes one at a time.
    # Never silently prefer the first meaning or apply all of them in turn.
    spans_of_readings = [tuple(group) for _,group in groupby(readings,key=lambda r:(r.start,r.stop))]
    missing = [words[i] for i in sorted(gaps(words,readings,grammar,params))]
    if audit is not None:
        audit['unread'] = ' '.join(missing[:16])[:192]
    roots = []
    try:
        for i,choice in enumerate(product(*spans_of_readings)):
            if i>=8:
                raise OrderLimit('Too many lexical readings')
            try:
                for root in bind_readings(words,offsets,normalized,choice,inputs,result,params,grammar) or ():
                    if root not in roots:
                        roots.append(root)
            except OrderLimit:
                raise
            except ValueError:
                continue
    except OrderLimit:
        if not missing:
            raise
        # A partial reading is insufficient to require the user to pick
        # an order. Preserve its spans and let bounded discovery continue.
        if audit is not None:
            audit['route'] = 'incomplete flow'
        return ()
    return roots


def bind_readings(words,offsets,normalized,readings,inputs,result,params,grammar):
    if not readings:
        return ()
    if result==FLAG and (len(inputs)==1 or tuple(inputs[1:])==(NUMBER,)):
        try:
            whole = whole_flow(words,offsets,normalized,readings,inputs,params,grammar)
        except OrderLimit:
            raise
        except ValueError:
            whole = None
        if whole and (len(inputs)==1 or any(
                n.op=='argument' and n.value==1 for n in whole.walk(free_only=True))):
            return (whole,)
    if any(w in ('not','never','neither','nor','without') and not any(
            is_predicate(r.name,grammar.definitions.get(r.name)) and r.start==i+1 and w=='not' or i in r.positions
            for r in readings) for i,w in enumerate(words)):
        return None
    # A shorter reading must not silently absorb a rejected qualifier.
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
            arg = words[r.stop] if r.stop<len(words) else ''
            n = number(arg)
            if n is not None or (len(params)==2 and params[1].casefold()==arg):
                term = Term(op,r.phrase+' '+arg,(r.start,r.stop+1),limit=n,slice_input=True)
            else:
                term = as_term(r,grammar)
        elif is_predicate(op,definition):
            local_not = r.start>0 and words[r.start-1]=='not'
            if op=='integer' and len(readings)>1 and r.start<exclude and not local_not:
                continue
            term = replace(as_term(r,grammar),span=(r.start-local_not,r.stop),
                           negate=(r.start>exclude)!=local_not)
        elif op=='digits':
            term = measured(words,r) or as_term(r,grammar)
        elif op in OPS_FLOW or isinstance(definition,(Program,Scan,Flow)):
            if op=='sum' and r.phrase in ('number of','how many','count','number'):
                continue
            if op in ('any','all') and result!=FLAG:
                continue
            term = as_term(r,grammar)
        else:
            return None
        if not term.evidence and r.phrase in grammar.evidence:
            term = replace(term,evidence=grammar.evidence[r.phrase])
        terms.append(term)
    if not terms or len(terms)>16:
        return None
    args = arguments(inputs)
    source = args[0]
    dynamic = any((t.bound or t.slice_input) and t.limit is None for t in terms)
    if dynamic:
        if tuple(inputs[1:])!=(NUMBER,):
            return None
    elif len(args)>1 and any(isinstance(t.program,Flow) and len(t.program.inputs)>1 for t in terms):
        source = Expr('record',args)
    elif len(args)>1:
        # Only aggregate homogeneous operands. An unrelated extra parameter
        # cannot be made relevant by packing it and taking the first element.
        if len(set(inputs))!=1 or not any(t.op in REDUCE-{'size'}|{'agree','distinct','join','median','flatten','xor'} for t in terms):
            return None
        source = Expr('stack',args)
    roots = []
    for x in compositions(terms,words,grammar,source,target=result):
        if x.type.kind=='sequence' and result.kind=='sequence':
            x = Expr('collect',(x,),binding=Binding('reduce collect','collect','sequence result'))
        roots.append(x)
    return roots
