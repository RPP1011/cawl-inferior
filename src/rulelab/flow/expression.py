"""Checked expressions over the shared relation algebra and its learned definitions."""
from dataclasses import dataclass, field, replace
import itertools
import math
import operator
import statistics
import re

from rulelab.relational.algebra import (OPS, FLAG, NUMBER, TEXT, UNKNOWN, SCALARS, SERIES, ROWS, Operation,
                              Program, Type, bounded, common, element, numeric, position, seq, shape)
from rulelab.relational.domains import Grouping, LAYOUTS

SCANS = {'running_sum':(operator.add,''),
         'running_product':(operator.mul,', operator.mul'),
         'running_high':(max,', max'),'running_low':(min,', min')}
FILTERS = {'even','odd','positive','negative','integer'}
MAPS = {'square','cube','abs'}
REDUCE = {'any','all','sum','mean','product','high','low','size'}
OPS_FLOW = dict(OPS, fourth=position(3),
    cube=Operation(SCALARS,NUMBER,lambda x:x**3,'(@ ** 3)'),
    digits=Operation(SCALARS,NUMBER,lambda x:len(str(abs(x))),'len(str(abs(@)))'),
    truncate=Operation(SCALARS,NUMBER,int,'int(@)'),
    negate=Operation(SCALARS,NUMBER,operator.neg,'(-@)'),
    stringify=Operation(SCALARS+('text',),TEXT,str,'str(@)'),
    decimal=Operation(('text',),NUMBER,int,'int(@)'),
    ordinal=Operation(('text',),NUMBER,ord,'ord(@)'),
    character=Operation(SCALARS,TEXT,chr,'chr(@)'),
    bit_length=Operation(SCALARS,NUMBER,int.bit_length,'(@).bit_length()'),
    binary=Operation(SCALARS,TEXT,bin,'bin(@)'),
    hexadecimal=Operation(SCALARS,TEXT,hex,'hex(@)'),
    isqrt=Operation(SCALARS,NUMBER,math.isqrt,'math.isqrt(@)'),
    first_or_missing=Operation(SERIES,element,lambda xs:next(iter(xs),None),
                               'next(iter(@), None)'),
    median=Operation(ROWS,numeric,statistics.median,'statistics.median(@)'),
    integer=Operation(SCALARS,FLAG,lambda x:type(x) is int,'(type(@) is int)'))
for name in ('isupper','islower','isdigit','isalpha','isalnum','casefold','swapcase','strip'):
    OPS_FLOW[name] = Operation(('text',),FLAG if name.startswith('is') else TEXT,
                               getattr(str,name),f'(@).{name}()')
for name,(fn,suffix) in SCANS.items():
    OPS_FLOW[name] = Operation(('sequence',),seq(NUMBER),
        lambda xs,f=fn:list(itertools.accumulate(xs,f)),f'itertools.accumulate(@{suffix})')


def invariant(transform):
    """Lift a type-preserving transformation to a property of its input."""
    return Operation(('sequence',),lambda t:FLAG if transform.infer(t)==t else None,
                     lambda xs:xs==transform.apply(xs),'(@ == '+transform.spelling+')')


INVARIANTS = {'unchanged by '+name:OPS[name] for name in ('reverse','ascending','descending','unique')}
for name,transform in INVARIANTS.items():
    OPS_FLOW[name] = invariant(transform)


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

BOUNDS = {('at','most'):('<=',operator.le),('at','least'):('>=',operator.ge),
          ('less','than'):('<',operator.lt),('more','than'):('>',operator.gt),
          ('fewer','than'):('<',operator.lt),('exactly',):('==',operator.eq)}


COMPARISONS = dict(BOUNDS.values())
def bounded_power(x,n):
    if type(n) is float and 0<n<=1 and x>=0:
        return x**n
    if type(n) is not int or not 0<=n<=128:
        raise ValueError('Exponent exceeds budget')
    return x**n


ARITHMETIC = {'+':operator.add,'-':operator.sub,'*':operator.mul,'/':operator.truediv,
              '//':operator.floordiv,'%':operator.mod,'**':bounded_power}
KEYS = {'by low':min,'by high':max,'by ascending':sorted,'by descending':sorted}


@dataclass(frozen=True)
class Binding:
    """A source annotation. Labels have no execution semantics."""
    label: str
    op: str
    phrase: str
    span: tuple = ()
    evidence: str = ''
    program: 'Program | Scan | Flow | None' = None
    links: tuple = ()


@dataclass(frozen=True)
class Primitive:
    """A fixed local operand function. Only internal rules supply its spelling."""
    inputs: tuple
    output: Type
    fn: object
    spelling: str
    statements: bool = False

    def python(self,args):
        # Substitute once. Neither values nor emitted strings are parsed as rules.
        return re.sub(r'@@|@(\d+)',lambda m:args[int(m[1])] if m[1] else '@',self.spelling)


@dataclass(frozen=True)
class Expr:
    op: str
    children: tuple = ()
    # Only leaves can introduce types. Other types are inferred bottom up.
    declared: Type | None = None
    value: int | str | bool | None = None
    program: Scan | None = None
    binding: Binding | None = None
    primitive: Primitive | None = None
    type: Type = field(init=False)

    def __post_init__(self):
        if any(c.primitive and c.primitive.statements for c in self.children):
            raise ValueError('A statement block can only finish a program')
        result = self.infer()
        if result is None:
            types = ', '.join(str(x.type) for x in self.children)
            raise ValueError(f'Invalid expression {self.op}({types})')
        object.__setattr__(self,'type',result)

    def infer(self):
        op = self.op
        ts = tuple(c.type for c in self.children)
        if self.primitive:
            spec = self.primitive
            if (self.declared is None and self.value is None and self.program is None
                    and len(ts)==len(spec.inputs) and all(t.accepts(a) for t,a in zip(spec.inputs,ts))):
                return spec.output
            return None
        if not ts:
            if op=='boolean' and type(self.value) is bool:
                return FLAG
            if op=='string' and type(self.value) is str and len(self.value)<=64:
                return TEXT
            if op=='missing' and self.value is None:
                return UNKNOWN
            if op=='literal' and type(self.value) is int and 0<=self.value<=9999:
                return NUMBER
            if op=='item' or (op=='argument' and type(self.value) is int and self.value>=0):
                return self.declared
            return None
        if self.declared is not None or self.value is not None:
            return None
        t = ts[0]
        if op in LAYOUTS:
            if t.kind not in SERIES or ts[1:] not in ((NUMBER,),(NUMBER,NUMBER)):
                return None
            width = self.children[1]
            if width.op=='literal' and 2<=width.value<=8:
                return seq(Type('record',(element(t),)*width.value))
            return None
        if op=='let' and len(ts)==2:
            # The body sees only the bound value. It cannot capture an
            # unrelated argument or the enclosing iteration's item.
            Flow(self.children[1],(t,))
            return ts[1]
        if op=='if':
            return common(ts[1:]) if len(ts)==3 and ts[0]==FLAG else None
        if op in ARITHMETIC:
            return NUMBER if ts==(NUMBER,NUMBER) else None
        if op=='round_to':
            return NUMBER if ts==(NUMBER,NUMBER) else None
        if op=='range':
            return seq(NUMBER) if ts==(NUMBER,NUMBER) else None
        if op=='replace':
            return TEXT if ts==(TEXT,TEXT,TEXT) else None
        if op=='join_by':
            return TEXT if t.kind in SERIES and TEXT.accepts(element(t)) and ts[1:]==(TEXT,) else None
        if op in ('index','contains','count'):
            if t.kind not in SERIES or len(ts)!=2 or not element(t).accepts(ts[1]):
                return None
            return FLAG if op=='contains' else NUMBER
        if op in ('before','after'):
            if t.kind in SERIES and ts[1:]==(NUMBER,):
                return t if t.kind!='record' else Type('record')
            return None
        if op=='roll' and len(ts)==3 and t.kind=='sequence' and ts[1]==NUMBER:
            step = self.children[2]
            if element(t).accepts(step.type) and step.accepts_item(t):
                return t
            return None
        if op=='segments':
            return seq(t) if t.kind in ('text','sequence') and ts[1:]==(seq(FLAG),) else None
        if op=='concat':
            if len(ts)==2 and t.kind in SERIES and t.kind==ts[1].kind:
                return Type('record',t.fields+ts[1].fields) if t.kind=='record' else common(ts)
            return None
        if op=='record':
            return Type('record',ts)
        if op=='stack':
            return seq(common(ts))
        if op=='align':
            return seq(Type('record',tuple(map(element,ts)))) if all(v.kind in SERIES for v in ts) else None
        if op=='==' and len(ts)==2:
            return FLAG if t.accepts(ts[1]) else None
        if op=='flags':
            return seq(FLAG) if all(v==FLAG for v in ts) else None
        if op in COMPARISONS:
            return FLAG if ts in ((NUMBER,NUMBER),(TEXT,TEXT)) else None
        if op in ('take','tail'):
            return t if t.kind=='sequence' and ts[1:]==(NUMBER,) else None
        if op in ('map','filter') or op in KEYS:
            if t.kind not in SERIES or len(ts)!=2:
                return None
            body = self.children[1]
            if not body.accepts_item(element(t)):
                return None
            if op=='map':
                return seq(body.type)
            if op in KEYS:
                return element(t) if KEYS[op]!=sorted else seq(element(t))
            return seq(element(t)) if body.type==FLAG else None
        if len(ts)!=1:
            return None
        if op=='not':
            return FLAG if t==FLAG else None
        if op=='collect':
            return t if t.kind=='sequence' else None
        if op.startswith('center '):
            reducer = OPS[op[7:]]
            return seq(NUMBER) if numeric(t) and reducer.infer(t)==NUMBER else None
        if isinstance(self.program,Scan) or op in SCANS:
            return seq(NUMBER) if seq(NUMBER).accepts(t) and t.kind=='sequence' else None
        if op in OPS_FLOW:
            return OPS_FLOW[op].infer(t)

    def accepts_item(self,t):
        if self.op=='item':
            return self.type==t
        children = self.children[:1] if self.op in ('map','filter') or self.op in KEYS else self.children
        if self.op=='roll':
            children = self.children[:2]
        return all(c.accepts_item(t) for c in children)

    def substitute(self,index,operand):
        """Bind a typed argument to a prefix without rendering or evaluating it."""
        if self.op=='argument' and self.value==index:
            if not self.type.accepts(operand.type):
                raise ValueError('Incompatible substitution')
            return operand
        if not self.children:
            return self
        if self.op=='let':
            source,body = self.children
            return replace(self,children=(source.substitute(index,operand),body))
        children = tuple(c.substitute(index,operand) for c in self.children)
        return replace(self,children=children)

    def walk(self,*,free_only=False):
        children = self.children[:1] if free_only and self.op=='let' else self.children
        for child in children:
            yield from child.walk(free_only=free_only)
        yield self

    def describe(self):
        if self.op=='argument':
            return f'arg{self.value+1}'
        if self.op in ('literal','string','missing','boolean'):
            return repr(self.value)
        if self.op=='item':
            return 'item'
        return self.op+'('+', '.join(c.describe() for c in self.children)+')'

    def evaluate(self,args,history=None,item=None):
        op = self.op
        if self.primitive:
            values = [c.evaluate(args,history,item) for c in self.children]
            result = self.primitive.fn(*values)
            if not bounded(result):
                raise ValueError('Primitive exceeds budget')
            return result
        if op=='let':
            source,body = self.children
            return body.evaluate((source.evaluate(args,history,item),),history)
        if op=='if':
            condition,yes,no = self.children
            return (yes if condition.evaluate(args,history,item) else no).evaluate(args,history,item)
        if op=='argument':
            x = args[self.value]
            if history is not None and self.type.kind in SERIES:
                history.start(x)
            return x
        if op in ('literal','string','missing','boolean'):
            return self.value
        if op=='item':
            return item
        if op=='roll':
            seed,limit,step = self.children
            values = list(seed.evaluate(args,history,item))
            n = limit.evaluate(args,history,item)
            width = len(values)
            if not width or type(n) is not int or not 0<=n<=1001:
                raise ValueError('Invalid rolling extent or empty seed')
            if history is not None:
                history.start(values[:n]+[None]*max(0,min(64,n)-width))
            while len(values)<n:
                previous = values[-width:]
                value = step.evaluate(args,None,previous)
                if not bounded(value):
                    raise ValueError('Rolling state exceeds budget')
                values.append(value)
                if history is not None:
                    history.update(len(values)-1,before=repr(previous)[:64],value=repr(value)[:64])
            return values[:n]
        if op in KEYS:
            source,key = self.children
            values = source.evaluate(args,history,item)
            kw = {'reverse':True} if op=='by descending' else {}
            return KEYS[op](values,key=lambda v:key.evaluate(args,None,v),**kw)
        if op in ('map','filter'):
            source,body = self.children
            xs = source.evaluate(args,history,item)
            if history is not None and not history.positions:
                history.start(xs)
            kept,values = [],[]
            for i,x in enumerate(xs):
                y = body.evaluate(args,None,x)
                keep = op=='map' or y
                if keep:
                    kept.append(i)
                    values.append(y if op=='map' else x)
                if history is not None:
                    history.update(i,kept=keep,value=repr(y if op=='map' else x)[:64])
            if history is not None:
                history.select(kept)
            return values
        operands = [c.evaluate(args,history,item) for c in self.children]
        x = operands[0]
        if op in LAYOUTS:
            domain = Grouping(op,operands[1],extent=2 if len(operands)==3 else None)
            values = domain.run(operands)
            if history is not None:
                history.start(values)
            return values
        if op=='record':
            return tuple(operands)
        if op=='align':
            return list(zip(*operands))
        if op in ('flags','stack'):
            return operands
        if op in ('take','tail'):
            n = operands[1]
            if type(n) is not int or n<0:
                raise ValueError('Need a nonnegative integer extent')
            values = x[:n] if op=='take' else (x[-n:] if n else [])
            if history is not None:
                history.start(values)
            return values
        if op in SCANS or isinstance(self.program,Scan):
            state,values = None,[]
            for i,value in enumerate(x):
                previous = state
                if self.program:
                    state,y = self.program.advance(state,value)
                else:
                    state = y = value if state is None else SCANS[op][0](state,value)
                if not bounded(state) or not bounded(y):
                    raise ValueError('State exceeds budget')
                values.append(y)
                if history is not None:
                    history.update(i,before=repr(previous)[:64],after=repr(state)[:64],value=repr(y)[:64])
            return values
        if op=='round_to':
            result = round(*operands)
        elif op=='range':
            values = range(*operands)
            if len(values)>2048:
                raise ValueError('Range exceeds budget')
            result = list(values)
        elif op=='replace':
            _,old,new = operands
            if len(x)+x.count(old)*(len(new)-len(old))>4096:
                raise ValueError('Replacement exceeds budget')
            result = x.replace(old,new)
        elif op=='join_by':
            result = operands[1].join(x)
        elif op=='index':
            result = x.index(operands[1])
        elif op=='contains':
            result = operands[1] in x
        elif op=='count':
            result = x.count(operands[1])
        elif op=='before':
            result = x[:operands[1]]
        elif op=='after':
            result = x[operands[1]:]
        elif op=='segments':
            # An aligned true flag completes a segment, including that row.
            start,result = 0,[]
            for end,done in enumerate(operands[1][:len(x)],1):
                if done:
                    result.append(x[start:end])
                    start = end
        elif op=='concat':
            result = x+operands[1]
        elif op in ARITHMETIC:
            result = ARITHMETIC[op](*operands)
        elif op in COMPARISONS:
            result = COMPARISONS[op](*operands)
        elif op=='not':
            result = not x
        elif op=='collect':
            result = list(x)
        elif op.startswith('center '):
            base = OPS[op[7:]].apply(x)
            result = [v-base for v in x]
        else:
            if op=='digits' and type(x) is not int:
                raise ValueError('Need integer digits')
            result = OPS_FLOW[op].apply(x)
        if not bounded(result):
            raise ValueError('Expression exceeds budget')
        if history is not None and self.type==FLAG and self.binding:
            if op in INVARIANTS:
                operands.append(INVARIANTS[op].apply(x))
            if op not in ('any','all'):
                history.check(args[0],self.binding.label,operands,result)
        return result

    def iteration(self,names):
        """Fuse a map over filters without commuting any operations."""
        term,tests,base = 'x',[],self
        if base.op=='map':
            base,body = base.children
            term = body.python(names)
        while base.op=='filter':
            base,condition = base.children
            tests.insert(0,condition.python(names))
        return term,base.python(names,stream=True),tests

    def python(self,names,*,stream=False):
        op = self.op
        if self.primitive:
            return self.primitive.python([c.python(names) for c in self.children])
        if op=='let':
            source,body = self.children
            return f'(lambda value: {body.python(["value"])})({source.python(names)})'
        if op=='if':
            condition,yes,no = (c.python(names) for c in self.children)
            if self.children[0].op in COMPARISONS:
                condition = condition[1:-1]
            return f'({yes} if {condition} else {no})'
        if op=='argument':
            return names[self.value]
        if op in ('literal','string','missing','boolean'):
            return repr(self.value)
        if op=='item':
            return 'x'
        if op in LAYOUTS:
            domain = Grouping(op,self.children[1].value,extent=2 if len(self.children)==3 else None)
            rows = domain.python([c.python(names) for c in self.children])
            return rows if stream else f'list({rows})'
        if op=='align':
            rows = 'zip('+', '.join(c.python(names) for c in self.children)+')'
            return rows if stream else f'list({rows})'
        if op=='record':
            return '('+', '.join(c.python(names) for c in self.children)+',)'
        if op in ('flags','stack'):
            return '['+', '.join(c.python(names) for c in self.children)+']'
        child = self.children[0]
        if op in KEYS:
            suffix = ', reverse=True' if op=='by descending' else ''
            key = self.children[1].python(names)
            return f'{KEYS[op].__name__}({child.python(names)}, key=lambda x: {key}{suffix})'
        if op=='size' and child.op in LAYOUTS:
            source,width,*extent = child.children
            n = extent[0].python(names) if extent else f'len({source.python(names)})'
            if child.op=='windows':
                return f'max(0, {n} - {width.value-1})'
            fn = 'comb' if child.op=='combinations' else 'perm'
            return f'math.{fn}({n}, {width.value})'
        if op in ('map','filter','collect') or (op in REDUCE|{'ascending','join'} and child.op in ('map','filter')):
            node = self if op in ('map','filter') else child
            expr,source,tests = node.iteration(names)
            condition = ' if '+' and '.join(tests) if tests else ''
            if op=='size' and node.op=='filter':
                expr,op = '1','sum'
            gen = f'{expr} for x in {source}'+condition
            if op in ('map','filter','collect'):
                return '['+gen+']'
            if op=='size':
                return 'len(['+gen+'])'
            return OPS_FLOW[op].spelling.replace('@',gen)
        if op in ('all','any') and child.op=='flags' and len(child.children)==1:
            return child.children[0].python(names)
        x = child.python(names)
        if op=='round_to':
            return f'round({x}, {self.children[1].python(names)})'
        if op=='range':
            values = f'range({x}, {self.children[1].python(names)})'
            return values if stream else f'list({values})'
        if op=='replace':
            return f'{x}.replace({self.children[1].python(names)}, {self.children[2].python(names)})'
        if op=='join_by':
            return f'{self.children[1].python(names)}.join({x})'
        if op in ('index','count'):
            return f'{x}.{op}({self.children[1].python(names)})'
        if op=='contains':
            return f'({self.children[1].python(names)} in {x})'
        if op=='before':
            return f'{x}[:{self.children[1].python(names)}]'
        if op=='after':
            return f'{x}[{self.children[1].python(names)}:]'
        if op=='roll':
            limit,step = (node.python(names) for node in self.children[1:])
            return (f'(lambda n, vals = {x}: vals[:n] + [row[-1] for row in itertools.islice('
                    f'itertools.accumulate(range(n-len(vals)), lambda x,_: x[1:] + [{step}], '
                    f'initial=vals), 1, None)])({limit})')
        if op=='segments':
            mask = self.children[1].python(names)
            return (f'(lambda data, mask: (lambda ends: [data[i:j] for i,j in zip([0]+ends,ends)])'
                    f'([i for i,done in enumerate(mask[:len(data)],1) if done]))({x}, {mask})')
        if op=='concat':
            return f'({x} + {self.children[1].python(names)})'
        if op in COMPARISONS or op in ARITHMETIC:
            return f'({x} {op} {self.children[1].python(names)})'
        if op in ('take','tail'):
            n = self.children[1].python(names)
            return f'{x}[:{n}]' if op=='take' else f'({x}[-{n}:] if {n} else [])'
        if op=='not':
            return f'(not {x})'
        if op.startswith('center '):
            ref = OPS[op[7:]].spelling.replace('@','row')
            return f'(lambda row: [v-base for base in [{ref}] for v in row])({x})'
        if isinstance(self.program,Scan) and child.op!='argument':
            # A derived scan reads its input twice. Bind a computed operand
            # once to keep nested scans linear in the size of the expression.
            return f'(lambda data: {self.program.python(["data"])})({x})'
        if self.program:
            return self.program.python([x])
        pattern = OPS_FLOW[op].spelling
        if x.isidentifier():
            pattern = pattern.replace('(@)[','@[')
        code = pattern.replace('@',x)
        return f'list({code})' if op in SCANS and not stream else code


class History:
    """Keep original row identities across nested filters and scans."""
    def __init__(self):
        self.checks = []
        self.start([])

    def start(self,xs):
        self.rows = [dict(position=i,input=repr(x)[:64],before='None',after='None',
                          kept=True,value=repr(x)[:64]) for i,x in enumerate(xs[:64])]
        self.positions = list(range(len(self.rows)))

    def update(self,i,**fields):
        if i<len(self.positions):
            self.rows[self.positions[i]].update(fields)

    def select(self,indices):
        self.positions = [self.positions[i] for i in indices if i<len(self.positions)]

    def check(self,x,label,operands,result):
        self.checks.append(dict(position=len(self.checks),input=repr(x)[:120],operation=label,
                                left=repr(operands[0])[:96],
                                right=repr(operands[1])[:96] if len(operands)>1 else '',
                                value=repr(result)))


@dataclass(frozen=True)
class Flow:
    root: Expr
    inputs: tuple
    path: tuple = ()

    def __post_init__(self):
        if not self.root.accepts_item(None):
            raise ValueError('Free item outside a sequence operation')
        for node in self.root.walk(free_only=True):
            if node.op=='argument' and (node.value>=len(self.inputs) or self.inputs[node.value]!=node.type):
                raise ValueError('Unbound argument')

    @property
    def clauses(self):
        """Compatibility view for vocabulary reporting, derived from the tree."""
        return tuple(n.binding for n in self.root.walk() if n.binding)

    @property
    def readings(self):
        return tuple(row for c in self.clauses for row in (c,*c.links))

    @property
    def labels(self):
        return self.path or tuple(c.label for c in self.clauses)

    @property
    def steps(self):
        """Compatibility view of the operations after the relation source."""
        return self.labels[1:]

    def obligations(self):
        rows = []
        for n in self.root.walk():
            c = n.binding
            if c:
                rows.append(dict(position=len(rows),role=c.label.split()[0],operation=c.label,
                                 phrase=c.phrase[:160],expression=n.describe()[:512],
                                 result_type=str(n.type),operand_types=', '.join(str(x.type) for x in n.children),
                                 rewrite=' | '.join(link.label for link in c.links)[:240],
                                 **({'evidence':c.evidence} if c.evidence else {})))
        return rows

    def run(self,*args,history=None):
        if len(args)!=len(self.inputs):
            raise ValueError('Wrong argument count')
        for t,x in zip(self.inputs,args):
            if not bounded(x):
                raise ValueError('Input exceeds budget')
            if t.kind=='sequence':
                if not isinstance(x,(list,tuple)) or any(not element(t).accepts(shape(v)) for v in x):
                    raise ValueError('Expected a compatible sequence')
            elif not t.accepts(shape(x)):
                raise ValueError('Unexpected argument type')
        trace = History() if history is not None else None
        result = self.root.evaluate(args,trace)
        if history is not None:
            history.extend((trace.checks or trace.rows)[:max(0,64-len(history))])
        return result

    def python(self,names):
        return self.root.python(names)

    def body(self,names='abcd'):
        spelling = self.python(names)
        if self.root.primitive and self.root.primitive.statements:
            return spelling
        return 'return '+spelling

    def alternatives(self):
        """Remove a subexpression only when its consumers remain well typed."""
        def omit(node):
            if node.op=='flags' and len(node.children)>1:
                for i,c in enumerate(node.children):
                    if c.binding:
                        yield c.binding.label,replace(node,children=node.children[:i]+node.children[i+1:])
            if node.binding and node.children and node.children[0].type==node.type:
                if node.op!='collect' and node.op!='not':
                    yield node.binding.label,node.children[0]
            for i,c in enumerate(node.children):
                for label,other in omit(c):
                    yield label,replace(node,children=(*node.children[:i],other,*node.children[i+1:]))
        for label,root in omit(self.root):
            yield label,Flow(root,self.inputs)
