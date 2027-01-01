"""Candidate behavioral requirements inferred from Python structure. No project identifiers."""
import ast

from source_semantics import simple, target, bases
from source_world import FUNCTION, arguments, body_nodes, brief


COMPARISONS = {"__eq__", "__ne__", "__lt__", "__le__", "__gt__", "__ge__"}
EXCEPTIONS = {"TypeError","ValueError","OverflowError","AttributeError","KeyError","IndexError",
              "ZeroDivisionError","NotImplementedError"}


def check(node, kind, subject, observed, expected, **extra):
    return "constraints", node, dict(kind=kind, subject=subject, observed=observed,
                                     expected=expected, **extra)


def inherited_hash(source, scope, cls):
    if not isinstance(source.one(scope+".__eq__"), FUNCTION):
        return
    for n in cls.body:
        if isinstance(n, FUNCTION) and n.name=="__hash__":
            return
        if isinstance(n, (ast.Assign, ast.AnnAssign)) and any(
                simple(t)=="__hash__" for t in (n.targets if isinstance(n,ast.Assign) else [n.target])):
            return
    for parent in bases(source,scope):
        if isinstance(source.one(parent+".__hash__"), FUNCTION):
            yield check(source.one(scope+".__eq__"),"hash",scope,"implicit None",parent+".__hash__")
            return
        if source.one(parent+".__eq__"):
            return


def candidates(source, scope, fn, flow):
    if isinstance(fn, ast.ClassDef):
        yield from inherited_hash(source,scope,fn)
        return
    if not isinstance(fn, FUNCTION):
        return
    args = {a.arg:(a,d) for a,d,mode in arguments(fn) if mode in ("ordinary","keyword","posonly")}
    optional = {key for key,(_,d) in args.items() if isinstance(d,ast.Constant) and d.value is None}
    owner = scope.rpartition(".")[0]
    inputs = {attrs["identity"]:attrs["name"] for relation,_,attrs in flow
              if relation=="identities" and attrs["kind"]=="input"}
    for relation,n,attrs in flow:
        if relation=="flows" and attrs["kind"]=="mutate" and attrs["identity"] in inputs:
            name = inputs[attrs["identity"]]
            if name in args and (source.language != "python" or name not in {"self","cls"}):
                yield check(n,"input",name,attrs["source"],"isolated",identity=attrs["identity"])
    # The rules below assume Python protocols, truthiness and keyword arguments.
    if source.language != "python":
        return
    nodes = list(body_nodes(fn))
    if fn.name in {"__str__", "__repr__"}:
        returns = [n for n in nodes if isinstance(n,ast.Return) and n.value is not None]
        if len(returns)==1 and simple(expr := returns[0].value):
            yield check(expr,"string",fn.name,brief(expr),"str("+brief(expr)+")")
    used = {n.id for n in nodes if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
    unused = set(args) - used - {"cls","self"}
    if fn.name in COMPARISONS and len(args)==2 and "self" in args and owner:
        other = next(k for k in args if k!="self")
        reads = [n for n in nodes if isinstance(n,ast.Attribute) and simple(n.value)==other]
        checks = [n for n in nodes if isinstance(n,ast.Call) and simple(n.func) in ("isinstance","type")
                  and n.args and simple(n.args[0])==other]
        if reads and not checks and "NotImplemented" not in used:
            yield check(reads[0],"comparison",other,brief(reads[0]),"NotImplemented",owner=owner)
        for n in nodes:
            if (isinstance(n,ast.If) and isinstance(n.test,ast.UnaryOp) and isinstance(n.test.op,ast.Not)
                    and n.test.operand in checks and len(n.body)==1 and isinstance(n.body[0],ast.Return)
                    and isinstance(n.body[0].value,ast.Constant) and type(n.body[0].value.value) is bool):
                yield check(n.body[0].value,"comparison",other,brief(n.body[0].value),
                            "NotImplemented",owner=owner)
        if (len(fn.body)>=2 and isinstance(fn.body[-2],ast.If) and fn.body[-2].test in checks
                and not fn.body[-2].orelse and isinstance(fn.body[-2].body[-1],ast.Return)
                and isinstance(fn.body[-1],ast.Return) and isinstance(fn.body[-1].value,ast.Constant)
                and type(fn.body[-1].value.value) is bool):
            value = fn.body[-1].value
            yield check(value,"comparison",other,brief(value),"NotImplemented",owner=owner)
    for n in nodes:
        if isinstance(n,ast.Try) and len(n.handlers)==1:
            handler = n.handlers[0]
            kinds = handler.type.elts if isinstance(handler.type,ast.Tuple) else [handler.type]
            if (all(simple(t) in EXCEPTIONS for t in kinds) and
                    not any(isinstance(x,ast.Raise) for x in ast.walk(handler))):
                yield check(handler.type,"fallback",brief(handler.type),brief(handler.type),
                            "handle reported failure",first=n.body[0].lineno,last=n.body[-1].end_lineno)
        if isinstance(n,(ast.If,ast.IfExp)):
            expr = n.test
            operand = expr.operand if isinstance(expr,ast.UnaryOp) and isinstance(expr.op,ast.Not) else expr
            if (name := simple(operand)) and name in optional:
                yield check(expr,"presence",name,brief(expr),
                            name+(" is None" if operand is not expr else " is not None"))
        if isinstance(n,ast.BoolOp) and isinstance(n.op,ast.Or) and len(n.values)==2:
            first, second = n.values
            if (name := simple(first)) and name in optional:
                yield check(n,"presence",name,brief(n),f"({name} if {name} is not None else {brief(second)})")
        if (isinstance(n,ast.Call) and unused and not any(isinstance(x,ast.Starred) for x in n.args)
                and all(kw.arg for kw in n.keywords) and (callee := target(source, owner, n))
                and scope != callee):
            impl = source.one(callee)
            accepted = {a.arg for a,d,mode in arguments(impl) if mode in ("ordinary","keyword")}
            params = impl.args.posonlyargs + impl.args.args
            if "." in callee and params and params[0].arg in {"self","cls"}:
                params = params[1:]
            present = {kw.arg for kw in n.keywords}|{p.arg for p in params[:len(n.args)]}
            for name in sorted((accepted & unused)-present):
                yield check(n,"forward",name,"unused",name+"="+name,callee=callee)
