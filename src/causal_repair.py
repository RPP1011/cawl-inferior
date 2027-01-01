"""Transfer measured interventions to simple Python expressions and replay issue assertions."""
import ast
from collections import defaultdict
from copy import deepcopy
import json
import re

from causal_edits import (Substitute, bound, defaults, features, outcome,
                          parse, shape)
from source_behavior import frames
from source_world import Source, body_nodes, FUNCTION
from world_constraints import encode, equal
from world_data import Table

# A site can suggest where to inspect even if the user supplied no desired behavior.
LIMIT=48


def literal(node):
    return bound(ast.literal_eval(node))


def examples(issue):
    """Only explicit Python assertions state an oracle. Ordinary REPL output may be wrong."""
    groups=defaultdict(list)
    for line,text in enumerate(issue.splitlines(),1):
        text=text.strip().strip(chr(96)).removeprefix(">>> ").strip()
        if not text.startswith("assert ") or len(text)>600:
            continue
        try:
            stmt,=ast.parse(text).body
            if not isinstance(stmt,ast.Assert):
                continue
            test=stmt.test
            if isinstance(test,ast.Compare) and len(test.ops)==1 and isinstance(test.ops[0],(ast.Eq,ast.Is)):
                call=test.left
                expect=literal(test.comparators[0])
            elif isinstance(test,ast.UnaryOp) and isinstance(test.op,ast.Not):
                call,expect=test.operand,False
            else:
                call,expect=test,True
            if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Name) or call.keywords:
                continue
            args=[literal(a) for a in call.args]
            if len(encode(args))<=160:
                groups[call.func.id].append((line,args,expect))
        except (ValueError,TypeError,SyntaxError,OverflowError,RecursionError):
            continue
    return groups


def expression(fn):
    """The local counterfactual must cover the entire undecorated function."""
    if not isinstance(fn,ast.FunctionDef) or fn.decorator_list or fn.args.vararg or fn.args.kwarg or fn.args.kwonlyargs:
        return
    body=fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
    if len(body)==1 and isinstance(body[0],ast.Return) and body[0].value:
        return body[0].value
    if body and isinstance(body[0],ast.If) and len(body[0].body)==1:
        cond=body[0]
        rest=cond.orelse if len(body)==1 else body[1:] if not cond.orelse else []
        if len(rest)==1 and all(isinstance(x,ast.Return) and x.value for x in (cond.body[0],rest[0])):
            return ast.IfExp(cond.test,cond.body[0].value,rest[0].value)


def check(fn,node,replacement,slots,rule,cases):
    expr=expression(fn)
    if expr is None or node not in ast.walk(expr) or len(cases)>12:
        return [],False
    args=[p.arg for p in fn.args.posonlyargs+fn.args.args]
    if "len" in args or set(slots)-set(args):
        return [],False
    # Match by identity, replacing exactly one occurrence in the shadow tree.
    changed=deepcopy(expr,{id(node):replacement})
    checks=[]
    fixed=preserved=False
    for line,values,expect in cases:
        if len(values)!=len(args):
            return [],False
        env=dict(zip(args,values))
        before,after=outcome(expr,env),outcome(changed,env)
        match=rule["condition"] in set(features({v:env[k] for k,v in slots.items()}))
        target={"value":expect}
        good=equal(before,target)
        if not equal(after,target) or (not good and not match):
            status="rejected"
        elif good:
            status="preserved"
            preserved=True
        else:
            status="fixed"
            fixed=True
        checks.append(dict(issue_line=line,inputs=encode(values),expected=encode(expect),
                           before=encode(before),after=encode(after),triggered=match,status=status))
    return checks,fixed and preserved and all(c["status"]!="rejected" for c in checks)


def resolve(session,files,issue,trace):
    """Read the world's learned edits, project their conditions and only emit a unique checked diff."""
    from source_repair import Site
    state=session.world
    if "causal_rules" not in state.tables:
        state=state.stage(tables=defaults())
    rules=defaultdict(list)
    for row in state.tables["causal_rules"].rows:
        rules[row["before"]].append(row)
    # A location and a matching experimental failure suggest a diagnostic
    # probe, but supply no desired behavior. Never treat them as assertions.
    failures=defaultdict(list)
    for trial in state.tables["causal_trials"].rows:
        error=json.loads(trial["before"]).get("error")
        if error:
            failures[trial["rule"]].append((error,trial))
    cases=examples(issue)
    words=set(re.findall(r"\w+",issue))
    evidence=[]
    checks=[]
    options={}
    matches=0
    incomplete=False
    for path in trace["ranked"]:
        try:
            src=Source(path,files[path])
        except (ValueError,RecursionError):
            continue
        locations=set(frames(path,issue))
        for scope in src.scopes:
            fn=src.one(scope)
            if not isinstance(fn,FUNCTION):
                continue
            lines={line for line,name in locations if name==fn.name and fn.lineno<=line<=fn.end_lineno}
            relevant=fn.name in words or lines
            for n in body_nodes(fn):
                if not isinstance(n,(ast.Compare,ast.BinOp,ast.BoolOp,ast.Subscript,ast.Call,ast.IfExp,ast.UnaryOp)):
                    continue
                if isinstance(n,ast.Call) and not (isinstance(n.func,ast.Name) and n.func.id=="len"):
                    continue
                if isinstance(n,ast.Subscript) and not isinstance(n.ctx,ast.Load):
                    continue
                if any(i>16 for i,_ in enumerate(ast.walk(n))):
                    continue
                before,slots=shape(n)
                if before not in rules:
                    continue
                matches+=1
                if not relevant:
                    continue
                for rule in rules[before]:
                    if len(evidence)>=LIMIT:
                        incomplete=True
                        continue
                    values=cases.get(scope,[])
                    result=dict(site=len(evidence)+1,path=path,scope=scope[:120],line=n.lineno,
                                rule=rule["id"],frame=n.lineno in lines,condition=rule["condition"],
                                status="no_assertion",bindings=encode(slots)[:160])
                    evidence.append(result)
                    if result["frame"]:
                        for error,trial in failures[rule["id"]]:
                            if error in words:
                                result.update(possible_error=error,example=trial["case"],
                                              simulated_change=trial["after"])
                                break
                    if not values:
                        continue
                    result["status"]="unverified"
                    rename={v:k for k,v in slots.items()}
                    replacement=Substitute(rename).visit(parse(rule["after"]))
                    try:
                        rows,passes=check(fn,n,replacement,slots,rule,values)
                        checks.extend(dict(r,site=result["site"]) for r in rows)
                        if not passes:
                            if rows:
                                result["status"]="insufficient_or_failed"
                            continue
                        a,b=src.span(n)
                        if b"\n" in src.raw[a:b] or b"#" in src.raw[a:b]:
                            continue
                        site=Site(state,src,scope)
                        recorded=set(site.find("parameters","name"))
                        if not recorded.issuperset(slots):
                            continue
                        result["status"]="fits"
                        fix=site.proposal("causal_edit",[(a,b,"("+ast.unparse(replacement)+")")],
                                          intervention=rule["id"],condition=rule["condition"])
                        if fix:
                            options[fix[1]]=fix
                    except (ValueError,TypeError,RecursionError,OverflowError,SyntaxError):
                        continue
    summary=dict(rules=sum(map(len,rules.values())),matched=matches,sites=evidence,
                 assertions=sum(map(len,cases.values())),checks=checks[:48],
                 candidates=len(options),truncated=incomplete or len(checks)>48)
    patch=""
    if len(options)==1 and not summary["truncated"]:
        state,patch,details=next(iter(options.values()))
        trace=dict(trace,**details)
    elif len(options)>1:
        trace=dict(trace,route="ambiguous")
    session.world=state.stage(tables={
        "causal_sites":Table.observe("causal_sites",evidence,"source/causal"),
        "causal_checks":Table.observe("causal_checks",checks[:48],"issue/causal")})
    return patch,dict(trace,causality=summary)
