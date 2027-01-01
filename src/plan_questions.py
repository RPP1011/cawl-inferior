"""Evidence for external propositions and bounded, mutually exclusive forecasts."""
from copy import copy
from itertools import product
from functools import lru_cache

from procedure_plan import label, plan
from tool_calls import NAME
from world_data import PROGRESS, PROCEDURE, Unknown, user_name, view
from world_program import Plan


def parse(raw):
    if not isinstance(raw, dict) or len(raw)>32:
        raise ValueError("Use up to 32 questions.")
    questions, names = {}, set()
    for fact, spec in raw.items():
        if isinstance(spec, str):
            spec = {"ask":spec}
        if not isinstance(spec, dict) or spec.keys()-{"ask","otherwise","tool","from","where","field"}:
            raise ValueError("Use a prompt, optional opposite fact and optional boolean source.")
        question = {"ask":label(spec.get("ask"))}
        if "otherwise" in spec:
            question["otherwise"] = label(spec["otherwise"])
        for name in [fact] + ([question["otherwise"]] if "otherwise" in question else []):
            if label(name) in names or name.startswith("finished "):
                raise ValueError("Question facts must be distinct and independent of completion.")
            names.add(name)
        if spec.keys() & {"from","where","field","tool"}:
            query = Plan.parse(dict({"op":"select"}, **{k:spec[k] for k in ("from","where","field") if k in spec}))
            if query.source in PROGRESS or query.source in PROCEDURE:
                raise ValueError("A question cannot use the plan as its own evidence.")
            question["program"] = query.spec()
            if "tool" in spec:
                user_name(query.source)
                if not isinstance(spec["tool"],str) or not NAME.fullmatch(spec["tool"]):
                    raise ValueError("Supply a valid observation tool name.")
                question["tool"] = spec["tool"]
        questions[fact] = question
    return questions, names


def read(world, run):
    rows = []
    for fact, q in sorted(run.get("questions",{}).items()):
        row = dict(fact=fact, ask=q["ask"], otherwise=q.get("otherwise"), tool=q.get("tool"),
                   inferred=q.get("inferred",False),
                   status="unknown", collection=None, origin=None)
        rows.append(row)
        program = q.get("program")
        if not program:
            answer = run["answers"].get(fact)
            if answer is not None:
                row.update(status="yes" if answer["value"] else "no", origin="reported",
                           evidence=answer["evidence"])
            continue
        row["collection"] = program["from"]
        try:
            table = view(world, program["from"])
        except Unknown as exc:
            row["reason"] = str(exc)
            continue
        row["origin"] = table.origin
        if q.get("tool") and not table.origin.startswith("tool/"+q["tool"]+"/"):
            row["reason"] = "Need a matched reply from the declared tool."
            continue
        result = copy(world).compute(program)
        values = result["answer"]
        row["proof"] = result["evidence"]
        if not values or any(type(x) is not bool for x in values):
            row["reason"] = result.get("reason", "Need matching boolean observations.")
        elif all(values):
            row["status"] = "yes"
        elif any(values):
            row["status"] = "conflict"
            row["reason"] = "The observations disagree."
        else:
            row["status"] = "no"
    return rows


def supported(rows):
    return {r["fact"] if r["status"]=="yes" else r["otherwise"] for r in rows
            if r["status"]=="yes" or r["status"]=="no" and r["otherwise"]}


def answer(run, value, note):
    if not isinstance(value,dict) or len(value)!=1 or not note:
        raise ValueError("Answer one question with evidence.")
    fact, reply = next(iter(value.items()))
    question = run.get("questions",{}).get(fact)
    if not question or "program" in question or type(reply) not in (bool,type(None)):
        raise ValueError("Use true, false or null for a manually answerable question.")
    if reply is None:
        run["answers"].pop(fact,None)
    else:
        run["answers"][fact] = dict(value=reply,evidence=note)
    return dict(fact=fact,value=reply)


def gather(session, run, value):
    """Issue only an explicitly requested observation with a host-supplied schema."""
    if not isinstance(value,dict) or set(value)!={"fact","tool","arguments"}:
        raise ValueError("Supply a question fact, tool schema and arguments.")
    fact, tool = value["fact"], value["tool"]
    if not isinstance(fact,str) or not isinstance(tool,dict) or not isinstance(tool.get("function"),dict):
        raise ValueError("Supply an offered function tool.")
    question = run.get("questions",{}).get(fact)
    if (not question or not question.get("tool") or question["tool"]!=tool["function"].get("name")
            or run["cancelled"] or run["paused"]):
        raise ValueError("Use the observation tool declared for an active plan.")
    reply = session.tools.issue(tool, value["arguments"])
    session.pending_table = question["program"]["from"]
    return reply


def signature(rows, checks):
    return {r["fact"]:r["status"] for r in [*rows,*checks.rows]}


def forecast(run, rows, checks, goal, actions, budget):
    # The cache holds immutable inputs and the caller copies the resulting routes.
    known = frozenset(run["facts"]) | supported(rows) | {r["fact"] for r in checks.rows if r["status"]=="pass"}
    unknown = [(r["fact"],r.get("otherwise")) for r in [*rows,*checks.rows]
               if r["status"] in ("unknown","conflict")]
    return solve(known, goal, tuple(actions), tuple(sorted(unknown)), budget)


@lru_cache(maxsize=16)
def solve(known, goal, actions, unknown, budget):
    """Prefer any proven route. Forecast only relevant unanswered questions."""
    path, status, _, missing = plan(known, goal, actions, budget)
    if path is not None or not unknown:
        return dict(pending=path or [], reason=status, missing=missing, needs=[], alternatives=[])
    relevant = set(goal)
    previous = -1
    while len(relevant)!=previous:
        previous = len(relevant)
        for action in actions:
            if action.adds & relevant:
                relevant.update(action.requires)
    pairs = [(a,b) for a,b in unknown if a in relevant or b in relevant]
    if not pairs:
        return dict(pending=[],reason=status,missing=missing,needs=[],alternatives=[])
    names = [a for a,b in pairs]
    if len(pairs)>5:
        # Bound the truth table. Never claim impossibility due to the cap.
        return dict(pending=[],reason="deferred",needs=names,missing=names,alternatives=[])
    outcomes, cases = {}, []
    for values in product((False,True),repeat=len(pairs)):
        branch = {a if bit else b for (a,b),bit in zip(pairs,values) if bit or b}
        path, status, _, _ = plan(known|branch, goal, actions, budget)
        if path is not None and len(path)>128:
            path, status = None, "budget"
        cases.append(dict(when=dict(zip(names,values)),steps=path,status=status))
        outcomes[values] = status,tuple(path or [])
    needs = [name for i,name in enumerate(names)
             if any(result!=outcomes[bits[:i]+(True,)+bits[i+1:]]
                    for bits,result in outcomes.items() if not bits[i])]
    if not any(c["steps"] is not None for c in cases):
        reason = "budget" if any(c["status"]=="budget" for c in cases) else "unreachable"
        return dict(pending=[],reason=reason,missing=missing,needs=[],alternatives=cases)
    # Even if applicable now, a branch-specific action could consume a resource.
    # Only advance steps shared and applicable without assumptions in every case.
    by_name = {a.name:a for a in actions}
    prefix = []
    for choices in zip(*(c["steps"] or [] for c in cases)):
        step = by_name[choices[0]]
        if len(set(choices))!=1 or not step.requires<=known:
            break
        prefix.append(step.name)
        known = step.apply(known)
    return dict(pending=prefix,reason="conditional",missing=needs,needs=needs,alternatives=cases)
