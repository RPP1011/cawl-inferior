"""Propose changes only after reproducing a failure and checking all visible examples."""
from copy import deepcopy
import json

from source_repair import Site
from source_world import Source
from world_branch import distinct
from world_constraints import contracts, encode, examples, violations
from world_data import Table
from world_execution import Sandbox, validate
from world_induction import remember, scores

BUDGET = 80
UNOBSERVED = {"WorkerFailure", "OutputLimit", "InputLimit", "Timeout", "MemoryError"}


def clip(text, n=120):
    return text if len(text) <= n else text[:n-1]+"…"


def event_rows(site, runs):
    ids = {r["name"]:r["identity"] for r in site.state.tables["identities"].rows
           if r["kind"] == "input" and r["scope"] == site.scope}
    for branch, results in runs:
        for case, result in sorted(results.items()):
            inputs = {}
            for step, (op, line, name, obj, value) in enumerate(result.get("events", [])):
                if op == "bind":
                    inputs[obj] = ids.get(name, "")
                yield dict(branch=branch, case=case, step=step, line=line, op=op, name=clip(name,64),
                           object=obj, identity=clip(inputs.get(obj,"")), value=clip(value))


def record(case, branch, result, errors):
    return dict(case=case, branch=branch, passed=not errors, failure=clip(", ".join(errors)),
                actual=clip(encode(result["value"])) if "value" in result else "")


def choose(state, rows):
    trial = state.stage(tables={"branches":Table.observe("branches", rows, "execution")})
    where = [["status","=","fit"]]
    plan = {"from":"branches", "op":"min", "field":"cost", "where":where}
    cost = trial.compute(plan)["answer"]
    if cost is None:
        return [], [plan]
    select = dict(plan, op="select", field="id", where=where+[["cost","=",cost]])
    return trial.compute(select)["answer"], [plan,select]


def search(site, cases, rules, baseline, box, budget):
    errors = [violations(case,rules,r) for case,r in zip(cases,baseline)]
    failing = [i for i, why in enumerate(errors) if why]
    results = {0:dict(enumerate(baseline))}
    checks = [record(i,0,r,errors[i]) for i,r in enumerate(baseline)]
    rows = [dict(id=0, rule="original", shape="", cost=0, line=site.fn.lineno, edit="",
                 status="failed" if failing else "passed", prior=0.5, tested=encode(list(range(len(cases)))))]
    trace = dict(failing=failing, generated=0, budget=budget, decision=[])
    if not failing:
        return "already_passes", None, rows, checks, results, trace
    if any(r.get("error") in UNOBSERVED for r in baseline):
        return "incomplete_baseline", None, rows, checks, results, trace

    lines = {line for i in failing for line in baseline[i].get("lines",())}
    priors = scores(site.state)
    prior = lambda branch: priors.get((branch.shape, branch.rule), 0.5)
    pool = sorted(distinct(site, baseline, lines), key=lambda b:(b.cost,-prior(b)))
    trace["generated"] = len(pool)
    # Re-test the most recent counterexample first. A fit must still pass every call.
    order = failing+[i for i in range(len(cases)) if not errors[i]]
    for idx, branch in enumerate(pool[:budget],1):
        text = branch.apply(site.source)
        seen = {}
        for i in list(order):
            r = seen[i] = box.call(text,site.scope,cases[i])
            why = violations(cases[i],rules,r)
            if why:
                order.remove(i)
                order.insert(0,i)
                checks.append(record(i,idx,r,why))
                break
        else:
            results[idx] = seen
        start = branch.changes[-1][0]
        rows.append(dict(id=idx, rule=branch.rule, shape=branch.shape, cost=branch.cost,
                         prior=round(prior(branch),5), tested=encode(list(seen)),
                         line=site.source.raw.count(b"\n",0,start)+1,
                         edit=clip(" | ".join(e[2] for e in branch.changes),110),
                         status="fit" if idx in results else "rejected"))
    best, trace["decision"] = choose(site.state,rows)
    if len(best) != 1:
        return "ambiguous" if best else "no_fit", None, rows, checks, results, trace
    chosen = best[0]
    branch = pool[chosen-1]
    if len(pool) > budget and pool[budget].cost <= branch.cost:
        return "budget_tie", None, rows, checks, results, trace
    proposal = site.proposal(branch.rule, branch.changes)
    if not proposal:
        return "no_diff", None, rows, checks, results, trace
    rows[chosen]["status"] = "selected"
    for i,r in results[chosen].items():
        checks.append(record(i,chosen,r,[]))
    trace.update(selected=chosen, patch=proposal[2])
    return "proposed", proposal[1], rows, checks, results, trace


def experiment(session, task):
    if (not isinstance(task,dict) or task.keys()-{"source","issue","cases","learn","budget","causal"}
            or any(type(task.get(k,False)) is not bool for k in ("learn","causal"))):
        raise ValueError("Supply source, cases and optional issue, learn, causal or budget.")
    src = task.get("source")
    if not isinstance(src,dict) or set(src) != {"path","focus","text"}:
        raise ValueError("Specify a source path, text and focus.")
    budget = task.get("budget", BUDGET)
    if type(budget) is not int or not 1 <= budget <= BUDGET:
        raise ValueError(f"Budget must be 1 to {BUDGET}.")
    cases = examples(task.get("cases"))
    validate(src["text"],src["focus"])
    source = Source(src["path"],src["text"])
    site = Site(session.world,source,src["focus"])
    with Sandbox() as box:
        baseline = [box.call(source.text,site.scope,c) for c in cases]
        bindings = [encode(r["before"]) for r in baseline if "before" in r]
        if len(set(bindings)) != len(bindings):
            raise ValueError("Two calls bind the same inputs.")
        rules = contracts(task.get("issue",""),site.find("parameters","name"),baseline)
        status, patch, rows, checks, results, trace = search(site,cases,rules,baseline,box,budget)
    # Preserve the actual input syntax alongside call-local object and static binding IDs.
    inputs = [dict(case=i, args=clip(encode(case["args"]),450),
                   kwargs=clip(encode(case.get("kwargs",{})),450), expect=clip(encode(case["expect"]),450))
              for i,case in enumerate(cases)]
    chosen = trace.get("selected")
    runs = [(i,results[i]) for i in (0,chosen) if i is not None]
    events, size = [], 0
    for event in event_rows(site,runs):
        size += len(json.dumps(event).encode())+2
        if size > 63000:
            trace["event_limit"] = True
            break
        events.append(event)
    data = dict(cases=inputs, contracts=rules, executions=events, branches=rows, checks=checks)
    tables = {k:Table.observe(k,v,"execution/"+source.path) for k,v in data.items()}
    tables.update(sources=None, repairs=site.state.tables.get("repairs") if patch else None)
    if task.get("learn") and len(rows)>1:
        tables["patterns"] = remember(site.state,source,cases,rules,rows)
    if task.get("causal"):
        from causal_edits import transfer
        edits=trace.get("patch",{}).get("changes",[])
        trace["transfer"]=dict(status="skipped",reason="Need a single selected edit.")
        if chosen is not None and len(edits)==1:
            try:
                tables.update(transfer(site,edits[0],baseline,results[chosen]))
                trace["transfer"]=dict(status="learned",rule=len(tables["causal_rules"].rows))
            except (ValueError,TypeError,OverflowError,RecursionError) as exc:
                trace["transfer"]=dict(status="skipped",reason=str(exc))
    session.world = site.state.stage(tables=tables)
    trace.update(status=status, tested=len(rows)-1, scope=site.scope, path=source.path,
                 checks=checks, branches=rows, contracts=rules, queries=site.queries)
    return dict(source="experiment",answer=patch, trace=deepcopy(trace))
