"""Independent numerical checks. Only generated local inputs and fixed arithmetic are executed."""
import argparse
from hashlib import sha256
import itertools
import json
import operator
from pathlib import Path

from checked_run import ROOT,setup

OPS={"+":operator.add,"-":operator.sub,"*":operator.mul}


def cases():
    """Four existing operand layouts, both operand orders and three arithmetic operations."""
    for i,(layout,sign,reverse) in enumerate(itertools.product(range(4),OPS,(False,True))):
        suffix=sha256(str(i).encode()).hexdigest()[:7]
        f,large,small=[name+suffix for name in ("combine","grid","offset")]
        thin=(3,2) if layout in (2,3) else (3,)
        padded=thin+(1,)*(layout!=3)
        control=thin+(4,)*(layout!=3)
        failing=control+(5,7)
        indexed=small+("[:, None]",".reshape(-1, 1)","[:, :, None]","")[layout]
        lhs,rhs=(indexed,large) if reverse else (large,indexed)
        a,b=(padded,failing) if reverse else (failing,padded)
        stmt=f"return {lhs} {sign} {rhs}"
        source=f"def {f}({large}, {small}):\n    {stmt}\n"
        issue=f"""series = np.ones({thin})
x = np.zeros({control})
y = np.zeros({failing})
{f}(x,series) # passes
{f}(y,series) # fails
File "/code/ops.py", line 70, in {f}
    {stmt}
ValueError: operands could not be broadcast together with shapes {a} {b}"""
        yield source,issue,layout,sign,reverse,large,small


def check(case):
    import numpy as np
    from solve import Session
    source,issue,layout,sign,reverse,large,small=case
    def ask(report):
        return Session().submit({"repair":dict(files={"ops.py":source},issue=report,discover=True,causal=True)})
    result=ask(issue)
    row=dict(proposed=bool(result["answer"]),verified=False,
             no_control_declined=not ask(issue.replace("# passes",""))["answer"],
             wrong_site_declined=not ask(issue.replace("ops.py","unrelated.py"))["answer"])
    if not result["answer"]:
        return row
    edit,=result["trace"]["changes"]
    # Restrict evaluation to one locally constructed expression. Never run a model's diff.
    known=f"{small}.reshape({small}.shape + (1,) * ({large}.ndim - {small}.ndim))"
    if edit["inserted"]!=known:
        return row
    fixed=source[:edit["start"]]+known+source[edit["end"]:]
    namespace={"__builtins__":{}}
    exec(compile(fixed,"<generated-only>","exec"),namespace)
    fn=namespace[result["trace"]["scope"]]
    # Values, axis lengths and ranks below were withheld from the solver.
    for rank in (1,2,3,4):
        shape=(2,5) if layout in (2,3) else (4,)
        grid=shape+(3,)*rank
        x=np.arange(np.prod(grid)).reshape(grid)
        y=np.arange(np.prod(shape)).reshape(shape)+2
        expected=np.empty_like(x)
        for idx in np.ndindex(grid):
            a,b=x[idx],y[idx[:len(shape)]]
            expected[idx]=OPS[sign](b,a) if reverse else OPS[sign](a,b)
        if not np.array_equal(fn(x,y),expected):
            return row
    row["verified"]=True
    return row


def verify():
    import numpy as np
    from array_world import broadcast
    shapes=[x for n in range(5) for x in itertools.product(range(3),repeat=n)]
    for a,b in itertools.product(shapes,repeat=2):
        try:
            expected=np.broadcast_shapes(a,b)
        except ValueError:
            expected=None
        if expected!=broadcast(a,b):
            raise ValueError("Mismatch against NumPy.")
    return len(shapes)**2


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--engine",type=Path,default=ROOT)
    args=cli.parse_args()
    setup(args.engine.resolve())
    rows=[check(c) for c in cases()]
    stats={key:sum(r[key] for r in rows) for key in rows[0]}
    stats.update(tasks=len(rows),extra_inputs_per_task=4)
    if (args.engine/"src/array_world.py").exists():
        stats["numpy_pairs"]=verify()
    print(json.dumps(stats,sort_keys=True,indent=2))
