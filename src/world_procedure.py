"""Bind procedure prerequisites to the current world, plan and replay a simulation."""
from copy import copy
import json

from procedure_plan import Action, facts, label, plan
from procedure_language import compile_instructions
from world_constraints import equal
from world_data import PROCEDURE, Table, scalar
from world_program import Plan


def observe(world, probes):
    if not isinstance(probes, dict) or len(probes)>32:
        raise ValueError("Supply at most 32 world checks.")
    rows, proofs = [], []
    for name,spec in probes.items():
        if (not isinstance(spec,dict) or set(spec)!={"program","equals"}
                or spec["equals"] is None or not scalar(spec["equals"])):
            raise ValueError("Each check needs a program and a scalar expected value.")
        program = spec["program"]
        query = Plan.parse(world.programs.get(program) if isinstance(program,str) else program)
        if query.source in PROCEDURE:
            raise ValueError("Expected a world query independent of procedure predictions.")
        result = copy(world).compute(query)
        value = result["answer"]
        if isinstance(value,list):
            raise ValueError("Use a scalar query such as count or sum.")
        known = result["status"]=="computed"
        status = ("pass" if equal(value,spec["equals"]) else "fail") if known else "unknown"
        rows.append(dict(fact=label(name), collection=query.source, status=status,
                         expected=spec["equals"], actual=value, revision=world.revision))
        proofs.append(tuple(result["evidence"]) or (f"/world/{world.revision}/{query.source}",))
    table = Table.observe("procedure_inputs",rows,"procedure/check")
    return Table(table.origin,table.rows,tuple(proofs))


def replay(start, actions, sequence, goal):
    state = start
    seen = {fact:0 for fact in state}
    steps,links = [],[]
    for i,name in enumerate(sequence,1):
        action = actions.get(label(name))
        if not action:
            raise ValueError("Unknown action in replay.")
        absent = action.requires-state
        steps.append(dict(step=i, action=name, status="blocked" if absent else "simulated"))
        for fact in sorted(action.requires):
            links.append(dict(step=i, relation="requires", fact=fact, origin=seen.get(fact,-1)))
        if absent:
            return "blocked",steps,links,sorted(absent)
        state = action.apply(state)
        for fact in sorted(action.removes):
            links.append(dict(step=i,relation="removes",fact=fact,origin=seen.pop(fact,-1)))
        for fact in sorted(action.adds):
            links.append(dict(step=i,relation="adds",fact=fact,origin=i))
            seen[fact]=i
    missing = sorted(goal-state)
    return "incomplete" if missing else "validated",steps,links,missing


def prepare(world, data):
    if (not isinstance(data,dict) or data.keys()-{"initial","goal","steps","checks","replay","budget"}
            or len(json.dumps(data))>2_000_000):
        raise ValueError("Supply a bounded procedure with steps and a goal.")
    initial = facts(data.get("initial",[]))
    goal = facts(data.get("goal"),128)
    rules = data.get("steps")
    budget = data.get("budget",4000)
    if (not goal or not isinstance(rules,list) or len(rules)>4096
            or type(budget) is not int or not 1<=budget<=10000):
        raise ValueError("Use a nonempty goal, up to 4096 steps and budget 1 to 10000.")
    actions = [Action.parse(s) for s in rules]
    lookup = {a.name:a for a in actions}
    if len(lookup)!=len(actions):
        raise ValueError("Step names must be unique.")
    probes = data.get("checks",{})
    inputs = observe(world,probes)
    if initial.intersection(probes) or any((a.adds|a.removes).intersection(probes) for a in actions):
        raise ValueError("A procedure cannot assert or change a measured fact.")
    return initial,goal,actions,inputs,budget


def procedure(session, data):
    data,reading=compile_instructions(data,session.world)
    initial,goal,actions,inputs,budget = prepare(session.world,data)
    lookup = {a.name:a for a in actions}
    start = initial | {r["fact"] for r in inputs.rows if r["status"]=="pass"}
    expanded = 0
    if "replay" in data:
        sequence = data["replay"]
        if not isinstance(sequence,list):
            raise ValueError("Replay requires a sequence of step names.")
        status = "replay"
    else:
        sequence,status,expanded,missing = plan(start,goal,actions,budget)
    steps,links = [],[]
    if sequence is not None:
        if len(sequence)>128:
            raise ValueError("Plan exceeds 128 steps.")
        checked,steps,links,missing = replay(start,lookup,sequence,goal)
        if status=="replay":
            status = checked
        elif checked!="validated":
            raise ValueError("Planner produced an invalid transition.")
    tables = dict(procedure_inputs=inputs,
                  procedure_steps=Table.observe("procedure_steps",steps,"procedure/simulation"),
                  procedure_links=Table.observe("procedure_links",links,"procedure/simulation"))
    session.world = session.world.stage(tables=tables)
    return dict(source="procedure",status=status,answer=sequence if not missing else None,
                **({"reading":reading} if reading else {}),
                trace=dict(states=expanded, initial=sorted(start), goal=sorted(goal),
                           missing=missing, inputs=[dict(r) for r in inputs.rows], steps=steps,
                           links=links, revision=session.world.revision))
