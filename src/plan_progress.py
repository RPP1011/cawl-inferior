"""Track named plans separately from simulations. Never initiate an external effect."""
from copy import deepcopy
from action_grammar import progress_intent
import secrets
import plan_questions

from procedure_plan import Action, plan
from procedure_language import compile_instructions
from world_data import PROGRESS, VIEWS, PROCEDURE, Table, Unknown, identifier
from world_procedure import observe, prepare
from world_program import Plan


def freeze_checks(world, checks, *, verification=False):
    """Resolve saved program names once. Observations themselves must stay live."""
    if not isinstance(checks,dict):
        raise ValueError("Expected a mapping of checks.")
    for spec in checks.values():
        if not isinstance(spec,dict):
            raise ValueError("Invalid observation check.")
        query = spec.get("program")
        parsed = Plan.parse(world.programs.get(query) if isinstance(query,str) else query)
        if parsed.source in PROGRESS or parsed.source in PROCEDURE or parsed.op=="select":
            raise ValueError("Use a scalar check independent of plan state.")
        if verification and parsed.source in VIEWS:
            raise ValueError("Completion checks need a fresh table observation.")
        spec["program"]=parsed.spec()
    observe(world,checks)


def new(world, spec, verify):
    spec=deepcopy(spec)
    raw=spec.pop("questions",{}) if isinstance(spec,dict) else {}
    questions,external=plan_questions.parse(raw)
    spec,reading=compile_instructions(spec,world,external=external)
    if not isinstance(spec,dict) or "replay" in spec:
        raise ValueError("Create a plan from a procedure without replay.")
    verify=deepcopy(verify)
    freeze_checks(world,spec.get("checks",{}))
    freeze_checks(world,verify,verification=True)
    initial,_,actions,_,_=prepare(world,spec)
    if (external.intersection(initial) or external.intersection(spec.get("checks",{}))
            or any(external.intersection(a.adds|a.removes) for a in actions)):
        raise ValueError("Question facts can only come from evidence.")
    if reading and reading.get("grammar"):
        # A learned command describes selected actions, not the whole world. An
        # external input with no producer can be clarified. Never let an answer
        # establish an internal effect, measured fact or ordering link.
        supplied = set(initial) | set(spec.get("checks",{})) | external
        for action in actions:
            supplied.update(action.adds | action.removes)
        gaps = {fact for action in actions for fact in action.requires if fact not in supplied}
        if len(gaps)+len(questions)>32:
            raise ValueError("Too many unresolved prerequisites. Provide more initial evidence.")
        for fact in sorted(gaps):
            questions[fact]=dict(ask=f"Can you confirm “{fact}”?", inferred=True)
    if set(verify)-{a.name for a in actions}:
        raise ValueError("Verification names an unknown action.")
    return dict(spec=spec, reading=reading, verify=verify, questions=questions, answers={},
                facts=sorted(initial), pending=[], completed=[],
                events=[], version=0, active=None, paused=False, failed=False, cancelled=False)


def schedule(world, run):
    spec=run["spec"]
    _,goal,actions,inputs,budget=prepare(world,spec)
    if run.get("questions"):
        rows=plan_questions.read(world,run)
        forecast=plan_questions.forecast(run,rows,inputs,goal,actions,budget)
        if len(forecast["pending"])>128:
            raise ValueError("Plan exceeds 128 steps.")
        run.update(deepcopy(forecast),routing=plan_questions.signature(rows,inputs),failed=False)
        return
    known=frozenset(run["facts"])
    passed={r["fact"] for r in inputs.rows if r["status"]=="pass"}
    path,status,_,missing=plan(known|passed,goal,actions,budget)
    if path is None and passed!=set(spec.get("checks",{})):
        # A conditional route is useful while waiting for a future observation.
        # Assumptions here are never put into the confirmed state.
        path,status,_,missing=plan(known|set(spec["checks"]),goal,actions,budget)
    if path is not None and len(path)>128:
        raise ValueError("Plan exceeds 128 steps.")
    run.update(pending=path or [], reason=status, missing=missing, failed=False)


def refresh(world,run):
    """Recompute a stale suffix without writing during a read or replacing an open attempt."""
    if not run.get("questions") or run["active"] or run["failed"] or run["paused"] or run["cancelled"]:
        return run
    checks=observe(world,run["spec"].get("checks",{}))
    signature=plan_questions.signature(plan_questions.read(world,run),checks)
    if run.get("routing")!=signature:
        run=run.copy()
        schedule(world,run)
    return run


def current(world, name, run):
    checks=observe(world,run["spec"].get("checks",{}))
    rows=plan_questions.read(world,run)
    effective=set(run["facts"]) | plan_questions.supported(rows) | {r["fact"] for r in checks.rows if r["status"]=="pass"}
    pending=run["pending"]
    first=pending[0] if pending else None
    if first:
        action=next(a for a in map(Action.parse,run["spec"]["steps"]) if a.name==first)
        missing=sorted(action.requires-effective)
        # A frozen plan cannot claim effects from a withdrawn or refuted model.
        for verb,expected in (run.get("reading") or {}).get("contracts",{}).items():
            model=world.models.get(verb)
            if (not model or model["status"]!="learned" or
                    dict(world.actions[verb],**model["rules"])!=expected):
                missing.append("valid model for "+verb)
        if run.get("questions") and (run["active"] or run["failed"]):
            live=plan_questions.signature(rows,checks)
            changed={k for k,v in run["routing"].items() if v in ("yes","no","pass") and live[k]!=v}
            missing=sorted(set(missing)|changed)
    elif run["reason"] in ("conditional","deferred"):
        missing=run["needs"]
    else:
        missing=sorted(set(run["spec"]["goal"])-effective)
    if run["cancelled"]:
        status="cancelled"
    elif run["paused"]:
        status="paused"
    elif run["active"]:
        status="running" if not missing else "blocked"
    elif not pending:
        status="complete" if not missing else (run["reason"] if run["reason"] in ("unreachable","budget") else "blocked")
    elif missing:
        status="blocked"
    elif run["failed"]:
        status="failed"
    else:
        status="ready"
    done=len(run["completed"])
    uncertain=run["reason"] in ("conditional","deferred")
    result=dict(name=name,status=status,done=done,total=None if uncertain else done+len(pending),
                current=first,attempt=run["active"],missing=missing,version=run["version"])
    return result,checks


def verification(world,name,run):
    action=run["pending"][0]
    spec=run["verify"][action]
    collection=spec["program"]["from"]
    observed=observe(world,{action:spec})
    table=world.tables.get(collection)
    fresh=table is not None and table is not world.plan_fences.get(name)
    return dict(observed.rows[0],fresh=fresh,origin=table.origin if table else None,
                proof=list(observed.proof[0]))


def describe(world,name,run,history=False):
    run=refresh(world,run)
    result,checks=current(world,name,run)
    result.update(source="plan",completed=run["completed"],remaining=run["pending"],
                  checks=list(checks.rows),confirmed=run["facts"],goal=run["spec"]["goal"],
                  last_event=run["events"][-1] if run["events"] else None)
    if run["active"] and result["current"] in run["verify"]:
        result["verification"]=verification(world,name,run)
    if run.get("reading"):
        result["reading"]=run["reading"]
        node=next((n for n in run["reading"]["nodes"] if n["name"]==result["current"]),None)
        if node and node.get("tool") and result["status"] in ("ready","running"):
            result["proposed_tool"]=dict(name=node["tool"],arguments=node["arguments"])
    if run.get("questions"):
        rows=plan_questions.read(world,run)
        needs=run.get("needs",[])
        condition=next((r for r in rows if r["fact"] in needs and r["status"] in ("unknown","conflict")),None)
        result.update(questions=rows,needs=needs,alternatives=run["alternatives"],
                      next_question=condition,route_status=run["reason"],
                      supported=sorted(plan_questions.supported(rows)))
    if history:
        result["events"]=run["events"]
    return deepcopy(result)


def progress_question(world,text,*,match=None):
    """Read-only dialogue. Ambiguous questions never choose a plan on the user's behalf."""
    match=match or progress_intent(world,text)
    if not match:
        return
    intent,name,grammar=match
    if not name and len(world.plans)==1:
        name=next(iter(world.plans))
    if name not in world.plans:
        return dict(source="plan",status="clarify",answer="Choose a plan by name.",
                    plans=sorted(world.plans))
    result=describe(world,name,world.plans[name])
    status,action=result["status"],result["current"]
    result["question_grammar"]=grammar
    answer=f"{name} has {result['done']} of {result['total']} steps complete."
    if result["total"] is None or status in ("unreachable","budget") or status=="blocked" and not action:
        unit="step" if result["done"]==1 else "steps"
        answer=f"{name} has completed {result['done']} {unit}."
    if intent=="completed" and result["completed"]:
        answer+=" We completed “"+"” → “".join(result["completed"])+"”."
    listing=intent=="remaining"
    if listing and result["remaining"] and status!="cancelled":
        answer+=" Remaining steps are "+" → ".join(result["remaining"])+"."
    if status=="ready":
        if not listing:
            answer+=f" The next step is “{action}”."
    elif status=="running":
        answer+=f" “{action}” is in progress."
    elif status=="blocked" and not result.get("next_question"):
        subject=f"“{action}”" if action else "The goal"
        missing=", ".join(f"“{fact}”" for fact in result["missing"])
        answer+=f" {subject} is blocked until we confirm {missing}."
        if result["attempt"]:
            answer+=" The current attempt is still open."
    elif status=="failed":
        failure=next(e for e in reversed(world.plans[name]["events"]) if e["op"]=="fail")
        answer+=f" {action} failed. The recorded reason was “{failure['evidence']}”."
    elif status=="paused" and action:
        answer+=f" The plan is paused before {action}."
    elif status=="unreachable":
        answer+=" No available sequence reaches the goal."
    elif status=="budget":
        answer+=" The search reached its limit without finding a plan."
    elif status=="blocked":
        answer+=" The route depends on an unanswered question."
    elif status!="complete":
        answer+=f" Current status is {status}."
    if status not in ("cancelled","complete","paused") and (q:=result.get("next_question")):
        if q["status"]=="conflict":
            answer+=" The observations disagree."
        answer+=" "+q["ask"]
    return dict(result,answer=answer)


def projection(world,collection):
    if not world.plans:
        raise Unknown("No named plans.")
    rows,proof=[],[]
    for name,run in world.plans.items():
        run=refresh(world,run)
        info,_=current(world,name,run)
        if collection=="plans":
            records=[dict(info,missing=", ".join(info["missing"])[:512])]
        elif collection=="plan_steps":
            path=run["completed"]+run["pending"]
            phrases={r["name"]:r["phrase"] for r in (run.get("reading") or {}).get("nodes",[])}
            records=[dict(name=name,step=i+1,action=a,
                          phrase=phrases.get(a,""),
                          status="done" if i<info["done"] else
                          info["status"] if i==info["done"] else "pending") for i,a in enumerate(path)]
        elif collection=="plan_dependencies":
            records=[dict(name=name,**link) for link in (run.get("reading") or {}).get("links",[])]
        elif collection=="plan_questions":
            records=[dict(name=name,needed=q["fact"] in run["needs"],
                          **{k:v for k,v in q.items() if k!="proof"})
                     for q in plan_questions.read(world,run)]
        elif collection=="plan_rules":
            tools={r["name"]:r.get("tool") for r in (run.get("reading") or {}).get("nodes",[])}
            records=[dict(name=name,action=step.name,relation=relation,fact=fact,tool=tools.get(step.name))
                     for step in map(Action.parse,run["spec"]["steps"])
                     for relation in ("requires","adds","removes")
                     for fact in sorted(getattr(step,relation))]
        else:
            records=[dict(name=name,**{k:v for k,v in event.items() if k!="verification"})
                     for event in run["events"]]
        rows.extend(records)
        proof.extend((f"/plans/{name}/{collection}/{i}",) for i in range(len(records)))
    return Table("progress",tuple(rows),tuple(proof))


def transition(world,name,run,op,value,note):
    info,_=current(world,name,run)
    action,token=info["current"],run["active"]
    if run["cancelled"]:
        raise ValueError("This plan has been cancelled.")
    if token and op not in {"complete","fail","answer"}:
        raise ValueError("Resolve the in-flight attempt before changing this plan.")
    if run["paused"] and op not in {"resume","cancel"}:
        raise ValueError("Resume the plan first.")
    event=dict(op=op,action=action,attempt=token,evidence=note,revision=world.revision)
    if op=="answer":
        event.update(plan_questions.answer(run,value,note))
    elif op=="begin":
        if not action or value!=action or info["missing"]:
            raise ValueError("Begin the current action only after its prerequisites pass.")
        run["active"]=event["attempt"]=secrets.token_hex(12)
        run["failed"]=False
        if action in run["verify"]:
            collection=run["verify"][action]["program"]["from"]
            world.plan_fences[name]=world.tables.get(collection)
    elif op in {"complete","fail"}:
        if not token or token!=value:
            raise ValueError("No matching active attempt. Check the current plan.")
        if op=="complete":
            if info["missing"]:
                raise ValueError("A required fact is missing. The attempt remains open.")
            if action in run["verify"]:
                check=verification(world,name,run)
                if not check["fresh"] or check["status"]!="pass":
                    raise ValueError("Need a fresh passing observation for this attempt.")
                event["verification"]=check
                event["basis"]="observed"
            elif not note:
                raise ValueError("Supply evidence for a manual completion.")
            else:
                event["basis"]="reported"
            step=next(a for a in map(Action.parse,run["spec"]["steps"]) if a.name==action)
            run["facts"]=sorted((set(run["facts"])-step.removes)|step.adds)
            run["completed"].append(run["pending"].pop(0))
            for case in run.get("alternatives",[]):
                case["steps"].pop(0)
        else:
            if not note:
                raise ValueError("Record why the action failed.")
            run["failed"]=True
        run["active"]=None
        world.plan_fences.pop(name,None)
    elif value is not True:
        raise ValueError("Supply true for this plan command.")
    elif op=="replan":
        schedule(world,run)
    elif op=="pause" and info["status"]!="complete":
        run["paused"]=True
    elif op=="resume" and run["paused"]:
        run["paused"]=False
    elif op=="cancel" and info["status"]!="complete":
        run["cancelled"]=True
    else:
        raise ValueError("Invalid plan transition.")
    return event


def request(session,data):
    if isinstance(data,str):
        data={"name":data}
    if not isinstance(data,dict):
        raise ValueError("Supply a plan name and one command.")
    name=identifier(data.get("name"))
    ops=data.keys()-{"name","evidence","verify"}
    if len(ops)>1 or "verify" in data and "create" not in ops:
        raise ValueError("Use one command and specify verification at creation.")
    op=next(iter(ops),"status")
    value=data.get(op,True)
    note=data.get("evidence","")
    if not isinstance(note,str) or len(note)>320:
        raise ValueError("Use a short evidence reference.")
    old=session.world
    if name not in old.plans and op!="create":
        raise ValueError("No plan with this name.")
    if op in ("status","history") and value is True:
        return describe(old,name,old.plans[name],op=="history")
    if op=="gather":
        return plan_questions.gather(session,old.plans[name],value)
    world=old.stage()
    if op=="create":
        if name in world.plans or len(world.plans)>=16:
            raise ValueError("Use an unused plan name. Up to 16 plans per session.")
        run=new(world,value,data.get("verify",{}))
        schedule(world,run)
        event=dict(op="create",action=None,attempt=None,evidence=note.strip(),revision=world.revision)
    else:
        run=deepcopy(refresh(world,world.plans[name]))
        event=transition(world,name,run,op,value,note.strip())
        run=refresh(world,run)
    run["version"]+=1
    run["events"].append(dict(event,version=run["version"]))
    world.plans[name]=run
    reply=describe(world,name,run)
    if session.plan_store:
        session.plan_store.write(name,run)
    session.world=world
    return reply
