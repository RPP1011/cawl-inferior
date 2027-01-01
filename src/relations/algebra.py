"""Typed operations over observations. The evaluator never reads generated code."""
from dataclasses import dataclass
from collections import Counter
from functools import reduce
import math
import operator
import statistics

from relations.domains import Grouping


@dataclass(frozen=True)
class Type:
    kind: str
    fields: tuple = ()

    def __str__(self):
        args = ','.join(map(str,self.fields))
        return self.kind + (f'[{args}]' if args else '')

    def accepts(self, actual):
        if 'unknown' in (self.kind,actual.kind):
            return True
        return (self.kind == actual.kind and (not self.fields or not actual.fields or
                (len(self.fields)==len(actual.fields) and
                 all(x.accepts(y) for x,y in zip(self.fields,actual.fields)))))


UNKNOWN, NUMBER, TEXT, FLAG = map(Type, ('unknown','number','text','flag'))


def seq(item=UNKNOWN):
    return Type('sequence',(item,))


def common(types):
    """A missing observation supplies no constraint. Mixed columns stay open."""
    known = {t for t in types if t != UNKNOWN}
    if not known:
        return UNKNOWN
    if len(known)==1:
        return next(iter(known))
    if len({(t.kind,len(t.fields)) for t in known})>1:
        return UNKNOWN
    return Type(next(iter(known)).kind,tuple(common(col) for col in zip(*(t.fields for t in known))))


def shape(value):
    if type(value) is list:
        return seq(common(shape(x) for x in value))
    if type(value) is tuple:
        return Type('record',tuple(map(shape,value)))
    if type(value) is dict:
        return Type('mapping',(common(map(shape,value)),common(map(shape,value.values()))))
    return {bool:FLAG,int:NUMBER,float:NUMBER,str:TEXT}.get(type(value),UNKNOWN)


def element(t):
    if t.kind=='record':
        return common(t.fields)
    if t.kind=='sequence' and t.fields:
        return t.fields[0]
    if t==TEXT:
        return TEXT
    return UNKNOWN


def signature(xs):
    """Canonical IDs for equivalence classes in order of first occurrence."""
    ids = {}
    return [ids.setdefault(x,len(ids)) for x in xs]


def numeric_product(xs):
    if len(xs)>128 or any(type(x) not in (int,float) for x in xs):
        raise ValueError('Invalid product')
    return math.prod(xs)


@dataclass(frozen=True)
class Operation:
    inputs: tuple
    result: object
    apply: object
    spelling: str

    def infer(self,t):
        if t!=UNKNOWN and t.kind not in self.inputs:
            return None
        return self.result(t) if callable(self.result) else self.result


ROWS = ('record','sequence')
SERIES = ROWS+('text',)
SCALARS = ('number',)


def numeric(t, *, flags=False):
    allowed = (NUMBER,UNKNOWN,FLAG) if flags else (NUMBER,UNKNOWN)
    fields = t.fields if t.kind=='record' else (element(t),)
    return NUMBER if all(x in allowed for x in fields) else None


def flags(t):
    fields = t.fields if t.kind=='record' else (element(t),)
    return FLAG if all(FLAG.accepts(f) for f in fields) else None


def position(index):
    def infer(t):
        if t.kind=='record':
            if not -len(t.fields) <= index < len(t.fields):
                return None
            return t.fields[index]
        return element(t)
    return Operation(SERIES,infer,operator.itemgetter(index),f'(@)[{index}]')


def flatten(t):
    sub = element(t)
    if sub.kind in SERIES or sub==UNKNOWN:
        return seq(element(sub))


def hashable(t):
    return t.kind not in ('sequence','mapping') and all(hashable(f) for f in t.fields)


def grouped(fn):
    return lambda t: fn(t) if hashable(element(t)) else None


# A primitive may consume a whole series or be lifted over its elements.
# Python templates are emitted separately from the local operation.
OPS = {
    'size':Operation(SERIES+('mapping',),NUMBER,len,'len(@)'),
    'sum':Operation(ROWS,lambda t:numeric(t,flags=True),sum,'sum(@)'),
    'xor':Operation(ROWS,numeric,lambda xs:reduce(operator.xor,xs,0),
                    'functools.reduce(operator.xor, @, 0)'),
    'product':Operation(ROWS,numeric,numeric_product,'math.prod(@)'),
    'mean':Operation(ROWS,numeric,statistics.mean,'statistics.mean(@)'),
    'low':Operation(SERIES,element,min,'min(@)'),
    'high':Operation(SERIES,element,max,'max(@)'),
    'agree':Operation(SERIES,FLAG,lambda a:all(x==a[0] for x in a),
                      '(lambda row: all(v == row[0] for v in row))(@)'),
    'distinct':Operation(SERIES,grouped(lambda _:FLAG),lambda a:len(set(a))==len(a),
                         '(lambda row: len(set(row)) == len(row))(@)'),
    'all':Operation(ROWS,flags,all,'all(@)'),
    'any':Operation(ROWS,flags,any,'any(@)'),
    'first':position(0), 'second':position(1), 'third':position(2), 'last':position(-1),
    'reverse':Operation(SERIES,lambda t:Type('record',t.fields[::-1]) if t.kind=='record' else t,
                        lambda a:a[::-1],'(@)[::-1]'),
    'flatten':Operation(ROWS,flatten,lambda a:[v for row in a for v in row],
                        '[v for row in @ for v in row]'),
    'classes':Operation(SERIES,grouped(lambda _:seq(NUMBER)),signature,
                        '(lambda ids: [ids.setdefault(v,len(ids)) for v in @])({})'),
    'groups':Operation(SERIES,grouped(lambda t:Type('mapping',(element(t),NUMBER))),
                       lambda a:dict(Counter(a)),'dict(collections.Counter(@))'),
    'unique':Operation(SERIES,grouped(lambda t:seq(element(t))),lambda a:list(dict.fromkeys(a)),
                       'list(dict.fromkeys(@))'),
    'counts':Operation(SERIES,grouped(lambda _:seq(NUMBER)),
                       lambda a:list(Counter(a).values()),'list(collections.Counter(@).values())'),
    'ascending':Operation(SERIES,lambda t:seq(element(t)),sorted,'sorted(@)'),
    'descending':Operation(SERIES,lambda t:seq(element(t)),lambda a:sorted(a,reverse=True),
                           'sorted(@, reverse=True)'),
    'abs':Operation(SCALARS,NUMBER,abs,'abs(@)'),
    'square':Operation(SCALARS,NUMBER,lambda x:x**2,'(@)**2'),
    'sqrt':Operation(SCALARS,NUMBER,math.sqrt,'math.sqrt(@)'),
    'round':Operation(SCALARS,NUMBER,round,'round(@)'),
    'even':Operation(SCALARS,FLAG,lambda x:x%2==0,'(@ % 2 == 0)'),
    'odd':Operation(SCALARS,FLAG,lambda x:x%2!=0,'(@ % 2 != 0)'),
    'positive':Operation(SCALARS,FLAG,lambda x:x>0,'(@ > 0)'),
    'negative':Operation(SCALARS,FLAG,lambda x:x<0,'(@ < 0)'),
    'lower':Operation(('text',),TEXT,str.lower,'(@).lower()'),
    'upper':Operation(('text',),TEXT,str.upper,'(@).upper()'),
    'words':Operation(('text',),seq(TEXT),str.split,'(@).split()'),
    'join':Operation(ROWS,lambda t:TEXT if TEXT.accepts(element(t)) else None,
                     ''.join,"''.join(@)"),
}


@dataclass(frozen=True)
class Step:
    name: str
    mode: str = 'whole'

    def infer(self,t):
        op = OPS[self.name]
        if self.mode=='whole':
            return op.infer(t)
        if t.kind not in ROWS:
            return None
        if self.mode=='center':
            return seq(NUMBER) if numeric(t) and op.infer(t)==NUMBER else None
        result = op.infer(element(t))
        if result is None:
            return None
        if self.mode=='map':
            return seq(result)
        if self.mode=='keep' and result==FLAG:
            return seq(element(t))

    def run(self,values):
        f = OPS[self.name].apply
        if self.mode=='center':
            reference = f(values)
            return [x-reference for x in values]
        if self.mode=='map':
            return [f(x) for x in values]
        if self.mode=='keep':
            return [x for x in values if f(x)]
        return f(values)

    def emit(self,values):
        token = OPS[self.name].spelling
        if self.mode=='center':
            ref = token.replace('@','row')
            return f'(lambda row: [v-base for base in [{ref}] for v in row])({values})'
        if self.mode=='whole':
            return token.replace('@',values)
        expr = token.replace('@','item')
        if self.mode=='keep':
            return f'[item for item in {values} if {expr}]'
        return f'[{expr} for item in {values}]'

    def __str__(self):
        return self.name if self.mode=='whole' else f'{self.mode} {self.name}'


def source_type(source,inputs):
    if isinstance(source,Grouping):
        return seq(Type('record',(element(inputs[source.column]),)*source.width))
    if source=='input' and len(inputs)==1:
        return inputs[0]
    if source=='stack':
        return seq(common(inputs))
    if source=='align' and all(t.kind in SERIES for t in inputs):
        return seq(Type('record',tuple(element(t) for t in inputs)))


def bounded(value):
    if type(value) is int:
        return value.bit_length() <= 1024
    if type(value) is float:
        return math.isfinite(value)
    if type(value) in (list,tuple,dict):
        return len(value)<=2048 and all(bounded(v) for v in value)
    return type(value) is not str or len(value)<=4096


@dataclass(frozen=True)
class Program:
    source: str | Grouping
    steps: tuple
    # Optionally apply the same relation to every input before aligning.
    prepare: str = ''
    # With a projection, a reduction may return the original item instead.
    by_key: bool = False

    @property
    def labels(self):
        prefix = ('each column '+self.prepare,) if self.prepare else ()
        return (*prefix,str(self.source),*map(str,self.steps),*(('return records',) if self.by_key else ()))

    def run(self,*args):
        if self.prepare:
            args = tuple(OPS[self.prepare].apply(x) for x in args)
        if isinstance(self.source,Grouping):
            value = self.source.run(args)
        elif self.source=='align':
            value = list(zip(*args))
        elif self.source=='stack':
            value = list(args)
        else:
            value = args[0]
        original = value
        for step in (self.steps[:-1] if self.by_key else self.steps):
            value = step.run(value)
            if not bounded(value):
                raise ValueError('Observation exceeds budget')
        if self.by_key:
            last = self.steps[-1].name
            if last in ('ascending','descending'):
                order = sorted(range(len(value)),key=value.__getitem__,reverse=last=='descending')
                return [original[i] for i in order]
            pick = max if last=='high' else min
            return original[pick(range(len(value)),key=value.__getitem__)]
        return value

    def python(self, names):
        if self.prepare:
            names = [Step(self.prepare).emit(x) for x in names]
        joined = ', '.join(names)
        if isinstance(self.source,Grouping):
            expr = self.source.python(names)
            if self.steps==(Step('size'),) and not self.by_key:
                domain = self.source
                n = f'len({names[domain.column]})'
                if domain.extent is not None:
                    n = names[domain.extent]
                if domain.layout=='windows':
                    return f'max(0, {n} - {domain.width-1})'
                op = 'comb' if domain.layout=='combinations' else 'perm'
                return f'math.{op}({n}, {domain.width})'
            # Consume predicate flags lazily, without building a quadratic
            # (or larger) list in the rendered program.
            if (len(self.steps)>=2 and all(s.mode=='map' for s in self.steps[:-1]) and
                    self.steps[-1] in (Step('sum'),Step('any'),Step('all')) and not self.by_key):
                test = 'item'
                for step in self.steps[:-1]:
                    test = Step(step.name).emit(test)
                return f'{self.steps[-1].name}({test} for item in {expr})'
            if not self.steps or self.steps[0].mode=='whole' or self.by_key:
                expr = f'list({expr})'
        elif self.source=='align':
            expr = 'list(zip('+joined+'))'
        elif self.source=='stack':
            expr = '['+joined+']'
        else:
            expr = names[0]
        if self.by_key:
            key = 'item'
            for step in self.steps[:-1]:
                key = Step(step.name).emit(key)
            last = self.steps[-1].name
            op = {'high':'max','low':'min'}.get(last,'sorted')
            suffix = ', reverse=True' if last=='descending' else ''
            return f'{op}({expr}, key=lambda item: {key}{suffix})'
        for step in self.steps:
            expr = step.emit(expr)
        return expr
