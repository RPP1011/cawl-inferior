"""Bounded Python semantics for projecting values and acting on their keys.

Only framework operations touch prompt literals. Paths contain operation names,
never source text from the request. Rendering happens after an example check.
"""
from dataclasses import dataclass
from itertools import product
import math
from flow.expression import Expr, Flow
from relations.algebra import seq, shape
from rulelab.composition import apply, arguments, compose, item


# Names in the learned ranking vocabulary map to operations in the shared algebra.
TRANSFORMS = {
    'length': ('size',), 'magnitude': ('abs',), 'square': ('square',),
    'sum': ('sum',), 'min': ('low',), 'max': ('high',), 'unique': ('unique','size'),
    'lower': ('lower',), 'upper': ('upper',), 'reverse': ('reverse',),
    'field0': ('first',), 'field1': ('second',), 'field2': ('third',),
    'field3': ('fourth',), 'field-1': ('last',),
}


def kind(v):
    if type(v) in (int,float):
        return "number"
    if type(v) is str:
        return "text"
    if type(v) in (tuple,list):
        return "row"
    return "other"


def keys_for(values):
    """A projection must be defined across the entire observed column."""
    kinds = {kind(v) for v in values}
    if not values or len(kinds)!=1:
        return ()
    domain = kinds.pop()
    if domain=="number":
        return ("magnitude","square")
    if domain not in ("row","text"):
        return ()
    ops = ["length","reverse"]
    if all(all(type(x) in (str,int,float,bool) for x in v) for v in values):
        ops.append("unique")
    if domain=="text":
        ops.extend(("lower","upper"))
    elif all(all(kind(x)=="number" for x in v) for v in values):
        ops.append("sum")
        if all(values):
            ops.extend(("max","min"))
    width = min(map(len,values))
    ops.extend(f"field{i}" for i in range(min(width,4)))
    if width:
        ops.append("field-1")
    return tuple(ops)


def apply_key(name,values):
    source, = arguments((shape(values),))
    key = compose(item(source),TRANSFORMS[name])
    result = apply(source,key,'map').evaluate((values,))
    if any(kind(v)=="number" and (abs(v)>10**30 or not math.isfinite(v)) for v in result):
        raise ValueError("Projection exceeds numeric budget")
    return result


FINISH = dict(ascending='by ascending',descending='by descending',argmax='by high',
              argmin='by low',map='',total='sum',highest='high',lowest='low')


def finish(source,key,name):
    op = FINISH[name]
    if op.startswith('by '):
        return apply(source,key,op)
    values = apply(source,key,'map')
    return apply(values,op) if op else values


def observe_finish(name,items,keys):
    """A finish lesson supplies the projected column independently of the records."""
    args = arguments((shape(items),shape(keys)))
    rows = Expr('align',args)
    selected = finish(rows,apply(item(rows),'second'),name)
    if FINISH[name].startswith('by '):
        selected = apply(selected,'first','map' if selected.type.kind=='sequence' else 'whole')
    return selected.evaluate((items,keys))


@dataclass(frozen=True)
class Program:
    path: tuple
    finish: str

    @property
    def steps(self):
        return (*self.path,self.finish)

    def bind(self,t):
        source, = arguments((t,))
        key = compose(item(source),[op for name in self.path for op in TRANSFORMS[name]])
        return Flow(finish(source,key,self.finish),(t,),self.steps)

    def execute(self,items):
        return self.bind(shape(items)).run(items)

    def body(self):
        return "return "+self.bind(seq()).python('a')


def candidates(examples):
    """Enumerate legal paths of depth one or two without using desired outputs."""
    if not examples or any(len(args)!=1 or type(args[0]) not in (tuple,list) for args,_ in examples):
        return
    values = [v for (items,),_ in examples for v in items]
    if not 1<=len(values)<=256 or sum(len(repr(v)) for v in values)>6000:
        return
    for first in keys_for(values):
        try:
            column = apply_key(first,values)
        except (TypeError,ValueError,ArithmeticError,IndexError):
            continue
        # Learn language for each operation separately and transfer it to new
        # compositions. Exclude repeated transforms and equivalent negations.
        paths = [(first,)]
        paths.extend((first,second) for second in keys_for(column)
                     if second!=first and not {first,second}<={"lower","upper"})
        for path,finish in product(paths,FINISH):
            yield Program(path,finish)
