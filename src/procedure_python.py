"""Treat the literal parts of a Python reproduction as a procedure, never as host code."""
import ast
from copy import copy
from pathlib import PurePosixPath

from issue_examples import literal
from source_world import observe
from world_data import PROCEDURE
from world_procedure import procedure
from world_search import experiment


def read(script, source):
    if not isinstance(script,str) or len(script)>16000:
        raise ValueError("Supply a small reproduction script.")
    try:
        statements=ast.parse(script).body
    except (SyntaxError,RecursionError) as exc:
        raise ValueError("Invalid Python reproduction.") from exc
    if len(statements)>48:
        raise ValueError("At most 48 reproduction steps.")
    module=".".join(PurePosixPath(source["path"]).with_suffix("").parts).removesuffix(".__init__")
    function=source["focus"]
    aliases={function:"target"}
    steps,operations,goals=[],{},[]
    fixtures=set()

    def add(stmt,verb,item,needs,action):
        label=f"L{stmt.lineno} {verb} {item}"
        if label in operations:
            raise ValueError("Use one action per line.")
        steps.append(dict(name=label,requires=sorted(set(needs)),adds=[item]))
        operations[label]=action

    def reference(value):
        if isinstance(value,ast.Name):
            if value.id not in fixtures:
                raise ValueError("Missing earlier fixture "+value.id)
            return ("fixture",value.id)
        return ("literal",literal(value))

    for stmt in statements:
        if isinstance(stmt,ast.ImportFrom):
            if (stmt.level or stmt.module!=module or len(stmt.names)!=1
                    or stmt.names[0].name!=function):
                raise ValueError("Import only the supplied target.")
            alias=stmt.names[0].asname or function
            if alias in fixtures or aliases.get(alias,"target")!="target":
                raise ValueError("Ambiguous import binding.")
            aliases[alias]="bound "+alias
            add(stmt,"resolve",aliases[alias],["target"],("import",alias))
        elif isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
            name=stmt.targets[0].id
            if name in fixtures or name in aliases:
                raise ValueError("Use unique, immutable fixture names.")
            value=literal(stmt.value)
            fixtures.add(name)
            add(stmt,"prepare","fixture "+name,[],("fixture",name,value))
        elif isinstance(stmt,ast.Assert) and isinstance(stmt.test,ast.Compare) and stmt.msg is None:
            test=stmt.test
            call=test.left
            if (len(test.ops)!=1 or not isinstance(test.ops[0],ast.Eq)
                    or not isinstance(call,ast.Call) or not isinstance(call.func,ast.Name)
                    or call.func.id not in aliases):
                raise ValueError("Use assert target(arguments) == expected.")
            args=[reference(arg) for arg in call.args]
            kwargs={kw.arg:reference(kw.value) for kw in call.keywords}
            if None in kwargs or len(kwargs)!=len(call.keywords):
                raise ValueError("Use unique, named keywords.")
            expected=reference(test.comparators[0])
            keys=[v for kind,v in [*args,*kwargs.values()] if kind=="fixture"]
            if len(set(keys))!=len(keys):
                raise ValueError("The JSON runner does not preserve aliasing between arguments.")
            needs=[aliases[call.func.id]]+["fixture "+key for key in keys]
            if expected[0]=="fixture":
                needs.append("fixture "+expected[1])
            item=f"case {len(goals)}"
            add(stmt,"assemble",item,needs,("case",len(goals),args,kwargs,expected))
            goals.append(item)
        else:
            raise ValueError("Allowed setup includes target imports, literal assignments and assertions.")
    if not 2<=len(goals)<=16:
        raise ValueError("Supply 2 to 16 assertions.")
    checks={"target":{"program":{"from":"symbols","op":"count","where":[
        ["scope","=",function],["kind_name","=","FunctionDef"]]},"equals":1}}
    return dict(steps=steps,goal=goals,checks=checks),operations


def assemble(plan, operations):
    fixtures,cases={},{}
    def value(ref):
        return fixtures[ref[1]] if ref[0]=="fixture" else ref[1]
    for step in plan:
        op=operations[step]
        if op[0]=="fixture":
            fixtures[op[1]]=op[2]
        elif op[0]=="case":
            _,idx,args,kwargs,expect=op
            cases[idx]=dict(args=list(map(value,args)),kwargs={k:value(r) for k,r in kwargs.items()},
                            expect=value(expect))
    return [cases[i] for i in range(len(cases))]


def reproduce(session,task):
    if (not isinstance(task,dict) or task.keys()-{"source","script","issue","learn","budget"}
            or not isinstance(task.get("source"),dict) or set(task["source"])!={"text","path","focus"}):
        raise ValueError("Supply source, setup script and optional experiment controls.")
    work=copy(session)
    work.world=session.world.stage(tables=observe(task["source"]))
    spec,operations=read(task.get("script"),task["source"])
    setup=procedure(work,spec)
    if not setup["answer"]:
        raise ValueError("Could not establish the target and assemble all fixtures.")
    tables={key:work.world.tables[key] for key in PROCEDURE}
    cases=assemble(setup["answer"],operations)
    request={k:v for k,v in task.items() if k!="script"}
    result=experiment(work,dict(request,cases=cases))
    session.world=work.world.stage(tables=tables)
    result["trace"]["setup"]=setup["trace"]
    result["source"]="reproduce"
    return result
