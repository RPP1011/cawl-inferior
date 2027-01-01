"""Learn expression interventions from paired trials, with no execution of supplied code."""
import ast
from copy import deepcopy
from functools import lru_cache
import operator

from world_branch import variants
from world_constraints import encode, equal
from world_data import Table


class Unsupported(ValueError):
    pass


# Only JSON values, literal syntax and side-effect-free primitive operations.
COMPARE = {ast.Lt:operator.lt, ast.LtE:operator.le, ast.Gt:operator.gt, ast.GtE:operator.ge,
           ast.Eq:operator.eq, ast.NotEq:operator.ne}
BINARY = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Div:operator.truediv,
          ast.FloorDiv:operator.floordiv, ast.Mod:operator.mod, ast.Mult:operator.mul}
ERRORS = (KeyError, IndexError, AttributeError, TypeError, ZeroDivisionError, ValueError)


def bound(value):
    if type(value) not in (int,float,bool,str,list,dict,type(None)) or len(encode(value))>160:
        raise Unsupported("Only small JSON operands are supported.")
    return value


def evaluate(node, env):
    def read(n):
        return bound(evaluate(n,env))

    if isinstance(node,ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node,(ast.Constant,ast.List,ast.Dict)):
        return bound(ast.literal_eval(node))
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Not):
        return not read(node.operand)
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
        return -read(node.operand)
    if isinstance(node,ast.Compare) and len(node.ops)==1:
        a,b=read(node.left),read(node.comparators[0])
        op=type(node.ops[0])
        if op in COMPARE:
            return COMPARE[op](a,b)
        if isinstance(node.comparators[0],ast.Constant) and b is None:
            if op is ast.Is:
                return a is None
            if op is ast.IsNot:
                return a is not None
    if isinstance(node,ast.BoolOp) and len(node.values)==2:
        first=read(node.values[0])
        if isinstance(node.op,ast.And):
            return first and read(node.values[1])
        return first or read(node.values[1])
    if isinstance(node,ast.IfExp):
        return read(node.body if read(node.test) else node.orelse)
    if isinstance(node,ast.BinOp) and type(node.op) in BINARY:
        a,b=read(node.left),read(node.right)
        if type(a) in (int,float,type(None)) and type(b) in (int,float,type(None)):
            return BINARY[type(node.op)](a,b)
    if isinstance(node,ast.Subscript):
        return read(node.value)[read(node.slice)]
    if isinstance(node,ast.Call) and not node.keywords:
        if isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1:
            return len(read(node.args[0]))
        if isinstance(node.func,ast.Attribute) and node.func.attr=="get" and len(node.args)==1:
            data=read(node.func.value)
            if type(data) is dict:
                return data.get(read(node.args[0]))
    raise Unsupported("Expression outside the primitive interpreter.")


def outcome(node, env):
    try:
        return {"value":bound(evaluate(node,env))}
    except Unsupported:
        raise
    except ERRORS as exc:
        return {"error":type(exc).__name__}


class Substitute(ast.NodeTransformer):
    def __init__(self,names):
        self.names=names

    def visit_Name(self,node):
        return ast.copy_location(ast.Name(self.names.get(node.id,node.id),ast.Load()),node)


def parse(text):
    if not isinstance(text,str) or len(text)>200:
        raise ValueError("Expected a short Python expression.")
    try:
        root=ast.parse(text,mode="eval").body
    except (SyntaxError,RecursionError) as exc:
        raise ValueError("Invalid expression.") from exc
    for n in ast.walk(root):
        if not isinstance(n,(ast.expr,ast.Load,ast.boolop,ast.cmpop,ast.operator,ast.unaryop)):
            raise ValueError("Unsupported expression component.")
        if isinstance(n,ast.expr) and not isinstance(n,(ast.Name,ast.Constant,ast.BoolOp,ast.IfExp,
                ast.Compare,ast.BinOp,ast.UnaryOp,ast.Subscript,ast.List,ast.Dict,ast.Call,ast.Attribute)):
            raise ValueError("Unsupported expression.")
        if isinstance(n,ast.Call) and not ((isinstance(n.func,ast.Name) and n.func.id=="len") or
                                           (isinstance(n.func,ast.Attribute) and n.func.attr=="get")):
            raise ValueError("Unsupported call.")
        if isinstance(n,ast.Attribute) and n.attr!="get":
            raise ValueError("Unsupported attribute.")
        if isinstance(n,ast.Constant) and n.value is not None and type(n.value) is not bool:
            raise ValueError("Do not copy literal answers into edits.")
        if isinstance(n,(ast.List,ast.Dict)) and (n.elts if isinstance(n,ast.List) else n.keys):
            raise ValueError("Only empty container literals are allowed.")
    return root


def shape(node):
    names=list(dict.fromkeys(n.id for n in ast.walk(node) if isinstance(n,ast.Name) and n.id!="len"))
    slots={name:"v"+str(i) for i,name in enumerate(names)}
    return ast.unparse(Substitute(slots).visit(deepcopy(node))), slots


def features(env):
    for name,value in env.items():
        if value is None:
            yield name+" is None"
        if not value:
            yield name+" falsy"
        else:
            yield name+" truthy"
        if value is not None and not value:
            yield name+" falsy but present"
        if type(value) in (list,str,dict) and not value:
            yield name+" empty"
    if len(env)==2:
        a,b=env.values()
        if a==b:
            yield "equal operands"
        if type(a) is dict and type(b) is str and b not in a:
            yield "missing key"
        if type(a) in (list,str) and type(b) is int and not -len(a)<=b<len(a):
            yield "out of range"


def induce(record, index, hypotheses):
    """Identify a unique replacement in the existing edit grammar from behavioral examples."""
    expr=parse(record["before"])
    _,names=shape(expr)
    examples=record["examples"]
    if not isinstance(examples,list) or not 3<=len(examples)<=12:
        raise ValueError("Use three to twelve examples.")
    for case in examples:
        if (not isinstance(case,dict) or set(case)!={"inputs","expect"}
                or not isinstance(case["inputs"],dict) or case["inputs"].keys()!=names.keys()):
            raise ValueError("Supply inputs for every variable and one expected value.")
        for value in [*case["inputs"].values(),case["expect"]]:
            bound(value)
    fits=set()
    for label,_,candidate in variants(expr,[]):
        try:
            tree=parse(candidate)
            if shape(tree)[1].keys()!=names.keys():
                continue
            predictions=[outcome(tree,c["inputs"]) for c in examples]
        except (Unsupported,ValueError,OverflowError):
            continue
        failures=[i for i,(result,case) in enumerate(zip(predictions,examples))
                  if not equal(result,{"value":case["expect"]})]
        hypotheses.append(dict(rule=index,operation=label,expression=candidate,
                               failures=len(failures),first_failure=failures[0] if failures else None))
        if not failures:
            fits.add(candidate)
    if len(fits)!=1:
        raise ValueError("Examples do not distinguish a single grammatical edit.")
    return dict(before=record["before"],after=fits.pop(),inputs=[c["inputs"] for c in examples])


def fit(experiments):
    """Infer an exact discriminator for the changed vs invariant outcomes."""
    if not isinstance(experiments,list) or not 1<=len(experiments)<=24:
        raise ValueError("Supply 1 to 24 interventions.")
    rules, trials, known, hypotheses=[],[],set(),[]
    for record in experiments:
        if isinstance(record,dict) and set(record)=={"before","examples"}:
            record=induce(record,len(rules)+1,hypotheses)
        if not isinstance(record,dict) or set(record)!={"before","after","inputs"}:
            raise ValueError("Supply before, after and matched inputs.")
        original,replacement=map(parse,(record["before"],record["after"]))
        before,names=shape(original)
        _,other=shape(replacement)
        if not 1<=len(names)<=3 or set(names)!=set(other):
            raise ValueError("Use the same one to three variables on both sides.")
        after=ast.unparse(Substitute(names).visit(replacement))
        if (before,after) in known:
            raise ValueError("Combine repeated edits in one experiment.")
        known.add((before,after))
        inputs=record["inputs"]
        if not isinstance(inputs,list) or not 3<=len(inputs)<=12:
            raise ValueError("Use three to twelve matched inputs.")
        old,new=parse(before),parse(after)
        rows=[]
        seen=set()
        for values in inputs:
            if not isinstance(values,dict) or values.keys()!=names.keys():
                raise ValueError("Bind every expression variable once.")
            env={slot:bound(values[name]) for name,slot in names.items()}
            if encode(env) in seen:
                raise ValueError("Repeated input is not independent evidence.")
            seen.add(encode(env))
            a,b=outcome(old,env),outcome(new,env)
            rows.append((env,a,b,not equal(a,b),set(features(env))))
        changed=sum(x[3] for x in rows)
        if not changed or changed==len(rows) or any("error" in b for _,_,b,_,_ in rows):
            raise ValueError("An edit needs both a change and a preserved control, without new errors.")
        # A contrast must also vary only one input between a change and a control.
        witnesses=[(i,j) for i,(x,_,_,delta,_) in enumerate(rows) if delta
                   for j,(y,_,_,same,_) in enumerate(rows) if not same
                   and sum(not equal(x[k],y[k]) for k in x)==1]
        candidates=sorted(set.union(*(r[4] for r in rows)))
        guards=[f for f in candidates if all((f in flags)==delta for _,_,_,delta,flags in rows)]
        if not witnesses or len(guards)!=1:
            raise ValueError("Need an isolated contrast and a unique observed effect condition.")
        idx=len(rules)+1
        rules.append(dict(id=idx,before=before,after=after,condition=guards[0],changed=changed,
                          preserved=len(rows)-changed,contrasts=len(witnesses)))
        for j,(env,a,b,delta,_) in enumerate(rows):
            trials.append(dict(rule=idx,case=j,inputs=encode(env),before=encode(a),after=encode(b),
                               changed=delta,control=next((v for u,v in witnesses if u==j),None)))
    return {"causal_rules":Table.observe("causal_rules",rules,"interventions"),
            "causal_hypotheses":Table.observe("causal_hypotheses",hypotheses,"grammar"),
            "causal_trials":Table.observe("causal_trials",trials,"interventions")}


def laboratory():
    """Probe existing comparison edits and a few common Python expression alternatives."""
    experiments=[]
    for symbol in ("<","<=",">",">="):
        before="a "+symbol+" b"
        for _,_,after in variants(parse(before),[]):
            if all(evaluate(parse(before),dict(a=a,b=b))==evaluate(parse(after),dict(a=a,b=b))
                   for a,b in [(1,2),(2,1)]):
                experiments.append(dict(before=before,after=after,
                    inputs=[dict(a=a,b=b) for a,b in ((1,1),(2,2),(1,2),(2,1))]))
    for before,after,inputs in [
        ("a or b","a if a is not None else b",[(0,7),("",7),(None,7),(5,7),(False,7)]),
        ("a[b]","a.get(b)",[({}, "k"),({"x":4},"k"),({"k":2},"k"),({"x":4},"x")]),
        ("len(a)","len(a if a is not None else [])",[(None,),([],),(["z"],),("",)]),
        ("a / b","a / b if b else None",[(6,0),(6,3),(2,0),(2,1),(0,1),(6,None)]),
    ]:
        experiments.append(dict(before=before,after=after,
                                inputs=[dict(zip("ab",v)) for v in inputs]))
    return experiments


@lru_cache(maxsize=1)
def defaults():
    return fit(laboratory())


def transfer(site, change, baseline, selected):
    """Promote one real sandbox edit only when the primitive model reproduces both runs."""
    fn=site.fn
    body=fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
    if len(body)!=1 or not isinstance(body[0],ast.Return) or not body[0].value or fn.decorator_list:
        raise Unsupported("Expected an isolated return expression.")
    start,stop=site.source.span(body[0].value)
    if not (start==change["start"] and stop==change["end"]) or len(change["inserted"])>=240:
        raise Unsupported("Only an observed whole-expression edit can transfer.")
    before=ast.unparse(body[0].value)
    after=change["inserted"]
    old,new=parse(before),parse(after)
    _,names=shape(old)
    inputs=[]
    for i,original in enumerate(baseline):
        target=selected[i]
        env=target.get("before",{})
        if not set(names)<=env.keys():
            raise Unsupported("Missing parameter binding.")
        values={k:env[k] for k in names}
        for result,node in ((original,old),(target,new)):
            observed={k:result[k] for k in ("value","error") if k in result}
            if not equal(observed,outcome(node,values)) or ("after" in result and
                    (not equal(result["after"],env) or not equal(result.get("before"),env))):
                raise Unsupported("Local expression does not reproduce sandbox behavior.")
        inputs.append(values)
    learned=fit([dict(before=before,after=after,inputs=inputs)])
    rule,=learned["causal_rules"].rows
    previous=site.state.tables
    existing=list(previous["causal_rules"].rows) if "causal_rules" in previous else []
    if any(r["before"]==rule["before"] and r["after"]==rule["after"] for r in existing):
        raise Unsupported("This transformation has already been observed.")
    key=len(existing)+1
    old_trials=list(previous["causal_trials"].rows) if existing else []
    trials=[dict(t,rule=key) for t in learned["causal_trials"].rows]
    row=dict(rule,id=key,source=site.source.path,scope=site.scope)
    return dict(causal_rules=Table.observe("causal_rules",existing+[row],"interventions"),
                causal_trials=Table.observe("causal_trials",old_trials+trials,"interventions"),
                causal_sites=None,causal_checks=None)
