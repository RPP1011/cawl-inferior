"""Evidence-backed obligations for a bounded, one-stream computation."""
from copy import deepcopy
from dataclasses import dataclass, field
from functools import lru_cache
import itertools
import json
import operator
from pathlib import Path
import re

from relation_algebra import (OPS, FLAG, NUMBER, UNKNOWN, SCALARS, Operation, Program,
                              bounded, element, seq)
from relation_grammar import trained

SCANS = {'running_sum':(operator.add,''),
         'running_product':(operator.mul,', operator.mul'),
         'running_high':(max,', max'),'running_low':(min,', min')}
FILTERS = {'even','odd','positive','negative','integer'}
MAPS = {'square','cube','abs'}
REDUCE = {'any','all','sum','mean','product','high','low','size'}
OPS_FLOW = dict(OPS,
    cube=Operation(SCALARS,NUMBER,lambda x:x**3,'(@ ** 3)'),
    digits=Operation(SCALARS,NUMBER,lambda x:len(str(abs(x))),'len(str(abs(@)))'),
    integer=Operation(SCALARS,FLAG,lambda x:type(x) is int,'(type(@) is int)'))
for name,(fn,suffix) in SCANS.items():
    OPS_FLOW[name] = Operation(('sequence',),seq(NUMBER),
        lambda xs,f=fn:list(itertools.accumulate(xs,f)),f'itertools.accumulate(@{suffix})')


@dataclass(frozen=True)
class Scan:
    """Run independent prefix accumulators and project their current states."""
    left: str
    right: str
    combine: str

    def advance(self,state,x):
        def update(name,old):
            if name=='size':
                return 1 if old is None else old+1
            return x if old is None else SCANS[name][0](old,x)
        a,b = state or (None,None)
        state = update(self.left,a),update(self.right,b)
        return state,{'/':operator.truediv,'-':operator.sub,'+':operator.add}[self.combine](*state)

    def run(self,xs):
        state,values = None,[]
        for x in xs:
            state,y = self.advance(state,x)
            if not bounded(state) or not bounded(y):
                raise ValueError('Scan exceeds budget')
            values.append(y)
        return values

    def python(self,names):
        def stream(name):
            if name=='size':
                return f'range(1,len({names[0]})+1)'
            return OPS_FLOW[name].spelling.replace('@',names[0])
        return f'[(u {self.combine} v) for u,v in zip({stream(self.left)},{stream(self.right)})]'

NUMBER_WORDS = 'zero one two three four five six seven eight nine ten'.split()
BOUNDS = {('at','most'):('<=',operator.le),('at','least'):('>=',operator.ge),
          ('less','than'):('<',operator.lt),('more','than'):('>',operator.gt),
          ('fewer','than'):('<',operator.lt),('exactly',):('==',operator.eq)}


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


@dataclass(frozen=True)
class Clause:
    role: str
    op: str
    phrase: str
    negate: bool = False
    bound: tuple = ()
    limit: int | None = None
    # Occurrence in the input, independent of the meaning of this clause.
    span: tuple = field(default=(),compare=False,repr=False)
    program: Program | Scan | None = None
    evidence: str = ''

    @property
    def label(self):
        op = ('not ' if self.negate else '')+self.op
        if self.bound:
            op += ' '+BOUNDS[self.bound][0]+' '+(str(self.limit) if self.limit is not None else 'argument 2')
        return self.role+' '+op

    def test(self,x,argument=None):
        if self.op=='digits' and type(x) is not int:
            raise ValueError('Need integer digits')
        value = x if self.op=='identity' else OPS_FLOW[self.op].apply(x)
        if self.bound:
            value = BOUNDS[self.bound][1](value,argument if self.limit is None else self.limit)
        return bool(value)!=self.negate

    def expression(self,x,argument=None):
        if self.program:
            return self.program.python([x])
        code = x if self.op=='identity' else OPS_FLOW[self.op].spelling.replace('@',x)
        if self.bound:
            limit = argument if self.limit is None else self.limit
            code = f'({code} {BOUNDS[self.bound][0]} {limit})'
        return f'(not {code})' if self.negate else code


@dataclass(frozen=True)
class Flow:
    clauses: tuple

    @property
    def labels(self):
        return tuple(c.label for c in self.clauses)

    def obligations(self):
        return [dict(position=i,role=c.role,operation=c.label,phrase=c.phrase[:160],
                     **({'evidence':c.evidence} if c.evidence else {}))
                for i,c in enumerate(self.clauses)]

    def run(self,*args,history=None):
        xs = args[0]
        if not isinstance(xs,(list,tuple)) or len(xs)>2048 or not bounded(xs):
            raise ValueError('Expected a bounded sequence')
        if any(type(v) not in (int,float) for v in xs):
            raise ValueError('Expected numeric observations')
        state = None
        values = []
        for c in self.clauses:
            if c.role=='scope':
                n = c.limit if c.limit is not None else args[1]
                if type(n) is not int or n<0:
                    raise ValueError('Need a nonnegative integer extent')
                xs = xs[:n] if c.op=='first' else (xs[-n:] if n else [])
        reduction = self.clauses[-1].op
        for i,x in enumerate(xs):
            value,kept = x,True
            previous = state
            for c in self.clauses[:-1]:
                if c.role=='state':
                    if c.program:
                        state,value = c.program.advance(state,x)
                    else:
                        state = x if state is None else SCANS[c.op][0](state,x)
                        value = state
                    if not bounded(state) or not bounded(value):
                        raise ValueError('State exceeds budget')
                elif c.role=='test':
                    if not c.test(value,args[1] if len(args)>1 else None):
                        kept = False
                        break
                elif c.role=='map':
                    value = OPS_FLOW[c.op].apply(value)
            if reduction in ('any','all'):
                values.append(kept)
            elif kept:
                values.append(value)
            if history is not None and len(history)<64:
                history.append(dict(position=i,input=repr(x)[:64],before=repr(previous)[:64],
                                    after=repr(state)[:64],kept=kept,value=repr(value)[:64]))
        program = self.clauses[-1].program
        answer = (program.run(values) if program else
                  values if reduction=='collect' else OPS_FLOW[reduction].apply(values))
        if not bounded(answer):
            raise ValueError('Reduction exceeds budget')
        return answer

    def python(self,names):
        source = names[0]
        tests = []
        expr = 'x'
        for c in self.clauses[:-1]:
            if c.role=='scope':
                n = str(c.limit) if c.limit is not None else names[1]
                source = (f'{source}[:{n}]' if c.op=='first'
                          else f'({source}[-{n}:] if {n} else [])')
            elif c.role=='state':
                source = c.expression(source)
            elif c.role=='test':
                tests.append(c.expression('x',names[1] if len(names)>1 else None))
            elif c.role=='map':
                expr = c.expression(expr)
        op = self.clauses[-1].op
        predicate = ' and '.join(tests)
        if op in ('any','all'):
            return f'{op}({predicate or "True"} for x in {source})'
        if op=='size':
            expr,op = '1','sum'
        condition = ' if '+predicate if tests else ''
        gen = f'{expr} for x in {source}'+condition
        if self.clauses[-1].program:
            return self.clauses[-1].expression('['+gen+']')
        if op=='collect':
            return '['+gen+']'
        return OPS_FLOW[op].spelling.replace('@',gen)

    def alternatives(self):
        """One omitted step per rival. No example outputs determine the plan."""
        for i,clause in enumerate(self.clauses[:-1]):
            if clause.role in ('test','map','scope','state'):
                yield clause.label,Flow(self.clauses[:i]+self.clauses[i+1:])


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
            return Clause('test',reading.name,' '.join(words[start:reading.stop]),
                          bound=op,limit=n,span=(start,reading.stop))


def compile_flow(intent,inputs,result,params=(),*,audit=None):
    """Bind learned operations to semantic roles, without target values."""
    if (not inputs or len(inputs)>2 or inputs[0].kind!='sequence'
            or element(inputs[0]) not in (NUMBER,UNKNOWN)
            or (len(inputs)==2 and inputs[1]!=NUMBER)):
        return None
    words = tuple(re.findall(r'[^\W_]+',intent.casefold()))[:160]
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
    names = {r.name for r in readings}
    grounded = {r.phrase for r in readings if r.phrase in grammar.evidence}
    if grounded:
        # A shorter accepted phrase must not silently absorb a rejected
        # qualifier, e.g. a statistic with an incompatible normalization.
        for r in readings:
            if r.phrase not in grounded:
                continue
            for phrase in grammar.unresolved:
                if any(words[i:i+len(phrase)]==phrase
                       for i in range(max(0,r.stop-len(phrase)),r.start+1)):
                    return None
    if not grounded and not names.intersection(FILTERS|MAPS|set(SCANS)|{'digits'}):
        return None
    # Scope, filtering and projection do not commute. Avoid inventing an
    # order when the text describes a different domain or a disjunction.
    if set(words) & {'index','indices','positions','position','except','unless','instead'}:
        return None
    exclude = next((i for i,w in enumerate(words) if w in ('exclude','excluding','ignore','skip')),len(words))
    inside = {i for r in readings if r.phrase in grounded for i in r.positions}
    if any(i not in inside and w==('or' if i<exclude else 'and') for i,w in enumerate(words)):
        return None
    scope,scan,tests,maps,reductions = {},{},{},{},{}
    for r in readings:
        op = r.name
        span = (r.start,r.stop)
        evidence = grammar.evidence.get(r.phrase,'')
        definition = grammar.definitions.get(op)
        if isinstance(definition,tuple):
            j = r.stop
            if words[j:j+1]==('to',):
                j += 1
            if j>=len(words):
                return None
            # The word lexer discards signs and decimal points. Decline a
            # complex threshold instead of changing its numeric value.
            normalized = intent.casefold()
            offsets = list(re.finditer(r'[^\W_]+',normalized))
            if (normalized[offsets[j-1].end():offsets[j].start()].strip()
                    or re.match(r'[.,]\d',normalized[offsets[j].end():])):
                return None
            limit = number(words[j])
            if limit is None and not (len(params)==2 and params[1].casefold()==words[j]):
                return None
            if (r.start and words[r.start-1] in ('not','never')) or r.start>exclude:
                return None
            tests[op,limit] = Clause('test','identity',' '.join(words[r.start:j+1]),
                                     bound=definition,limit=limit,span=(r.start,j+1),evidence=evidence)
        elif isinstance(definition,Program):
            reductions[op] = Clause('reduce',op,r.phrase,span=span,program=definition,evidence=evidence)
        elif isinstance(definition,Scan):
            scan[op] = Clause('state',op,r.phrase,span=span,program=definition,evidence=evidence)
        elif op in ('first','last'):
            if r.stop>=len(words):
                return None
            arg = words[r.stop]
            n = number(arg)
            if n is None and not (len(params)==2 and params[1].casefold()==arg):
                return None
            scope[op] = Clause('scope',op,r.phrase+' '+arg,limit=n,span=(r.start,r.stop+1))
        elif op in SCANS:
            scan[op] = Clause('state',op,r.phrase,span=span,evidence=evidence)
        elif op in FILTERS:
            if op=='integer' and r.start<exclude and words[max(0,r.start-1):r.start]!=('not',):
                continue
            local_not = r.start>0 and words[r.start-1]=='not'
            negate = (r.start>exclude) != local_not
            tests[op,negate] = Clause('test',op,r.phrase,negate,span=(r.start-local_not,r.stop))
        elif op in MAPS:
            maps[op] = Clause('map',op,r.phrase,span=span)
        elif op=='digits':
            test = measured(words,r)
            if not test:
                return None
            tests[op,test.bound] = test
        elif op in REDUCE:
            if op=='sum' and 'size' in names and r.phrase in ('number of','how many','count'):
                continue
            if op=='sum' and r.phrase=='number':
                continue
            if op in ('any','all') and result!=FLAG:
                continue
            reductions[op] = Clause('reduce',op,r.phrase,span=span,evidence=evidence)
        else:
            return None
    if len(inputs)==2 and not (any(c.limit is None for c in scope.values())
            or any(c.bound and c.limit is None for c in tests.values())):
        return None
    if not reductions and result.kind=='sequence':
        reductions['collect'] = Clause('reduce','collect','sequence result')
    if len(reductions)!=1 or max(map(len,(scope,scan,maps)))>1 or len(tests)>4:
        return None
    final = next(iter(reductions))
    if final in ('any','all') and (not tests or maps):
        return None
    if final=='size' and (maps or not tests):
        return None
    if final!='collect' and (FLAG if final in ('any','all') else NUMBER)!=result:
        return None
    if maps and any(r.name in maps and r.stop<len(words) and words[r.stop]=='of'
                    and any(s.name==final and s.start>=r.stop for s in readings) for r in readings):
        return None
    if not scan and not tests and not maps and not any(c.evidence for c in reductions.values()):
        return None
    return Flow(tuple(c for group in (scope,scan,tests,maps,reductions) for c in group.values()))
