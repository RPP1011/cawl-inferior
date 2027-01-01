"""Bounded Python semantics for projecting values and acting on their keys.

Only framework operations touch prompt literals. Paths contain operation names,
never source text from the request. Rendering happens after an example check.
"""
from dataclasses import dataclass
from itertools import product
import math
import operator


@dataclass(frozen=True)
class Transform:
    spelling: str
    apply: object


TRANSFORMS = {
    "length": Transform("len({})", len),
    "magnitude": Transform("abs({})", abs),
    "square": Transform("({})**2", lambda v:v**2),
    "sum": Transform("sum({})", sum),
    "min": Transform("min({})", min),
    "max": Transform("max({})", max),
    "unique": Transform("len(set({}))", lambda v:len(set(v))),
    "lower": Transform("{}.lower()", str.lower),
    "upper": Transform("{}.upper()", str.upper),
    "reverse": Transform("{}[::-1]", lambda v:v[::-1]),
}
for index in (0,1,2,3,-1):
    TRANSFORMS[f"field{index}"] = Transform("{}["+str(index)+"]",operator.itemgetter(index))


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
    fn = TRANSFORMS[name].apply
    result = [fn(x) for x in values]
    if any(kind(v)=="number" and (abs(v)>10**30 or not math.isfinite(v)) for v in result):
        raise ValueError("Projection exceeds numeric budget")
    return result


# Selection and sorting return the original record. Mapping and reduction
# return the derived values. Indices preserve stability on equal keys.
FINISH = {
    "ascending": ("sorted(a, key=lambda x: {})",
                  lambda a,k:[a[i] for i in sorted(range(len(a)),key=k.__getitem__)]),
    "descending": ("sorted(a, key=lambda x: {}, reverse=True)",
                   lambda a,k:[a[i] for i in sorted(range(len(a)),key=k.__getitem__,reverse=True)]),
    "argmax": ("max(a, key=lambda x: {})",lambda a,k:a[max(range(len(a)),key=k.__getitem__)]),
    "argmin": ("min(a, key=lambda x: {})",lambda a,k:a[min(range(len(a)),key=k.__getitem__)]),
    "map": ("[{} for x in a]",lambda a,k:k),
    "total": ("sum({} for x in a)",lambda a,k:sum(k)),
    "highest": ("max({} for x in a)",lambda a,k:max(k)),
    "lowest": ("min({} for x in a)",lambda a,k:min(k)),
}


@dataclass(frozen=True)
class Program:
    path: tuple
    finish: str

    @property
    def steps(self):
        return (*self.path,self.finish)

    def execute(self,items):
        column = items
        for op in self.path:
            column = apply_key(op,column)
        return FINISH[self.finish][1](items,column)

    def body(self):
        expr = "x"
        for op in self.path:
            expr = TRANSFORMS[op].spelling.format(expr)
        return "return "+FINISH[self.finish][0].format(expr)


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
