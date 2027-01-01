"""Bounded array semantics. Shapes are tuples, never allocated arrays."""
from itertools import zip_longest

from world_constraints import encode
from world_data import Table


def shape(value):
    if (type(value) not in (list,tuple) or len(value)>16 or
            any(type(n) is not int or not 0<=n<=10**9 for n in value)):
        raise ValueError("Expected at most 16 nonnegative array extents.")
    return tuple(value)


def broadcast(left,right):
    """Right align dimensions. A singleton can expand even to size zero."""
    out=[]
    for a,b in zip_longest(reversed(shape(left)),reversed(shape(right)),fillvalue=1):
        if a!=b and a!=1 and b!=1:
            return None
        out.append(b if a==1 else a)
    return tuple(reversed(out))


def observe(inputs):
    if not isinstance(inputs,list) or not 1<=len(inputs)<=64:
        raise ValueError("Supply one to 64 pairs of shapes.")
    rows=[]
    for case in inputs:
        if not isinstance(case,dict) or set(case)!={"left","right"}:
            raise ValueError("Supply left and right shapes.")
        left,right=shape(case["left"]),shape(case["right"])
        result=broadcast(left,right)
        rows.append(dict(left=encode(left),right=encode(right),left_rank=len(left),right_rank=len(right),
                         compatible=result is not None,result=encode(result) if result is not None else None))
    return Table.observe("broadcasts",rows,"arrays")


def expand(dims,rank,side):
    """Pad the specified end to a target rank without changing element order."""
    dims=shape(dims)
    if type(rank) is not int or rank<len(dims) or rank>16 or side not in ("leading","trailing"):
        raise ValueError("Invalid alignment.")
    pad=(1,)*(rank-len(dims))
    return dims+pad if side=="trailing" else pad+dims


def reshape_expression(smaller,larger,side):
    """Compile the same rank rule to an array method. No example sizes are copied."""
    if not smaller.isidentifier() or not larger.isidentifier() or side not in ("leading","trailing"):
        raise ValueError("Invalid array binding.")
    pad=f"(1,) * ({larger}.ndim - {smaller}.ndim)"
    dims=f"{smaller}.shape"
    pieces=(dims,pad) if side=="trailing" else (pad,dims)
    return smaller+".reshape("+" + ".join(pieces)+")"
