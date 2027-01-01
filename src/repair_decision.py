"""Decide among old, induced and array edits using shared observations and replays."""
import ast
from itertools import islice

from array_repair import operations, proposals
from causal_edits import outcome
from causal_repair import collect,expression,group
from repair_observations import assertions,frame_rows,reproductions,READ_ERRORS,LIMIT
from source_world import Source
from world_constraints import encode,equal
from world_data import REPAIR,Table


def legacy_checks(src,proposal,cases):
    """A discharged syntax constraint is not a behavior check. Replay the actual diff."""
    _,_,details=proposal
    scope=details["scope"]
    if not cases or len(cases)>12:
        return []
    fn=src.one(scope)
    before=expression(fn)
    if before is None:
        return []
    raw=src.raw
    for edit in sorted(details["changes"],key=lambda e:-e["start"]):
        a,b=edit["start"],edit["end"]
        if (edit["scope"]!=scope or raw[a:b].decode()!=edit["removed"]
                or len(edit["inserted"])>=240):
            return []
        raw=raw[:a]+edit["inserted"].encode()+raw[b:]
    changed=Source(src.path,raw.decode()).one(scope)
    after=expression(changed)
    if after is None or ast.dump(changed.args)!=ast.dump(fn.args):
        return []
    names=[p.arg for p in fn.args.posonlyargs+fn.args.args]
    if "len" in names or ("." in scope and names[:1]!=["self"]):
        return []
    rows=[]
    for line,values,wanted in cases:
        if len(values)!=len(names):
            return []
        env=dict(zip(names,values))
        old,new=outcome(before,env),outcome(after,env)
        status="rejected"
        if equal(new,{"value":wanted}):
            status="preserved" if equal(old,new) else "fixed"
        rows.append(dict(issue_line=line,inputs=encode(values),before=encode(old),
                         after=encode(new),expected=encode(wanted),status=status))
    return rows


def evaluate(state,proposals,incomplete):
    """Every candidate needs linked evidence, a fix and a preserved independent case."""
    hypotheses,links,checks=[],[],[]
    accepted={}
    cases={r["line"]:r for r in state.tables["repair_cases"].rows}
    frames=state.tables["repair_frames"].rows
    for key,(result,rows) in enumerate(proposals,1):
        _,patch,detail=result
        path,scope=detail["path"],detail["scope"]
        if key>LIMIT or len(checks)+len(rows)>48:
            incomplete=True
            break
        related=[f for f in frames if f["path"]==path and f["scope"] in (scope,scope.split(".")[-1])]
        aligned=detail["route"]=="align_axes"
        if aligned:
            related=[f for f in related if f["report_line"]==detail["bindings"]["frame"]]
        for f in related[:4]:
            links.append(dict(hypothesis=key,relation="frame",issue_line=f["report_line"],scope=scope[:120]))
        expected=[r for r in cases.values() if
                  (aligned and r.get("pair")==detail["bindings"]["pair"]) or
                  (not aligned and r["kind"]=="assertion" and r["callee"]==scope)]
        for row in expected:
            links.append(dict(hypothesis=key,relation=row["kind"],issue_line=row["line"],scope=scope[:120]))
        checks.extend(dict(c,hypothesis=key) for c in rows)
        statuses={c["status"] for c in rows}
        if not related and (frames or not expected):
            reason="unlinked_scope"
        elif aligned and not related:
            reason="unlinked_operation"
        elif not rows or {c["issue_line"] for c in rows}!={r["line"] for r in expected}:
            reason="missing_replay"
        elif "rejected" in statuses:
            reason="contradiction"
        elif statuses!={"fixed","preserved"}:
            reason="missing_contrast"
        else:
            reason="supported"
            accepted.setdefault(patch,result)
        first=detail["changes"][0]
        hypotheses.append(dict(id=key,rule=detail["route"],path=path[:200],scope=scope[:120],
            line=first["line"],before=first["removed"][:160],after=first["inserted"][:160],
            status=reason,checks=len(rows),selected=False))
    if len(links)>256:
        incomplete=True
    if incomplete:
        route="incomplete_evidence"
    elif len(accepted)>1:
        route="ambiguous"
    elif not accepted:
        route="no_supported_edit"
    else:
        route="selected"
    chosen=next(iter(accepted.values())) if route=="selected" else None
    if chosen:
        for h,(result,_) in zip(hypotheses,proposals):
            if result is chosen:
                h["selected"]=True
                break
    return chosen,route,dict(repair_hypotheses=hypotheses,repair_links=links[:256],repair_checks=checks)


def observe(state,sources,issue):
    frames=list(islice(frame_rows(issue,sources),LIMIT+1))
    cases=list(islice(assertions(issue),LIMIT+1))+list(islice(reproductions(issue),LIMIT+1))
    evidence=dict(repair_frames=frames[:LIMIT],repair_cases=cases[:LIMIT])
    state=state.stage(tables={k:Table.observe(k,v,"issue") for k,v in evidence.items()})
    ops=[]
    records=[]
    for frame in state.tables["repair_frames"].rows:
        for fn,node,op in operations(sources[frame["path"]],frame):
            ops.append((fn,node))
            records.append(dict(op,id=len(ops)))
    evidence["array_operations"]=records
    state=state.stage(tables={"array_operations":Table.observe("array_operations",records,"source/array")})
    return state,evidence,ops,len(frames)>LIMIT or len(cases)>LIMIT


def decide(session,world,sources,issue,trace,options):
    """Gather all routes before selecting a patch. Publish the complete decision with one revision."""
    state,evidence,ops,truncated=observe(world,sources,issue)
    state,causal,induced=collect(state,sources,issue)
    cases=group(state.tables["repair_cases"].rows)
    candidates=[]
    for result in islice(options.values(),LIMIT+1):
        d=result[2]
        try:
            rows=legacy_checks(sources[d["path"]],result,cases.get(d["scope"]))
        except READ_ERRORS:
            rows=[]
        candidates.append((result,rows))
    candidates.extend(induced)
    candidates.extend(islice(proposals(state,sources,ops),LIMIT+1))
    chosen,route,verdict=evaluate(state,candidates,truncated or causal["truncated"])
    trace.update(causality=causal,decision={**evidence,**verdict},route=route,
                 legacy_candidates=len(options),candidates=len(candidates))
    tables={k:Table.observe(k,v,"repair") for k,v in verdict.items()}
    patch=""
    if chosen:
        selected,patch,details=chosen
        trace.update(details)
        # Source staging intentionally clears stale proofs. Carry only this run's evidence.
        tables.update({k:state.tables[k] for k in state.tables if k in REPAIR or k.startswith("causal_")})
        state=selected
    session.world=state.stage(tables=tables)
    return patch,trace
