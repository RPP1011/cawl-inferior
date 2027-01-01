"""Empirical read/write boundaries for positive conjunctive action models.

A variable in the action signature stays bound. Other tokens in argument
positions are anonymous objects. A pattern records their equality structure.
Nothing is projected out before inference.
"""
from copy import deepcopy

from action_semantics import missing_inputs
from world_data import identifier


def pattern(fact):
    head,*args=fact.split()
    names={}
    def role(token):
        if token.startswith("$"):
            return token
        return names.setdefault(token,f"?{len(names)}")
    return " ".join([head,*map(role,args)])


def minimum(rows, complete, required):
    """When the individually proved reads explain all failures, they are
    the unique smallest consistent conjunction. Supersets may still be true.
    """
    if not required or len({r.before.present for r in complete})<2:
        return None
    reasons={}
    for row in rows:
        if row.after is not None:
            continue
        missing=missing_inputs(required,row)
        reasons[row.id]=sorted(f for f,seen in missing.items() if row.before.excludes(seen))
        if not reasons[row.id]:
            return None
    return dict(requires=sorted(required),rejections=reasons)


def infer(rows, model):
    """Record counterexamples to necessity, changes, and evidence for copying."""
    demonstrated=[r for r in rows if r.after is not None]
    complete=[r for r in demonstrated if r.before.complete and r.after.complete]
    reads=model["candidates"] if complete else None
    witnesses=model["witnesses"]
    writes={key:witnesses[key] for key in ("adds","removes")}
    blocked={}
    for changes in writes.values():
        for fact,ids in changes.items():
            blocked.setdefault(pattern(fact),dict(fact=fact,evidence=ids[0]))

    # A single unchanged example is compatible with a constant output.
    # Require one specific relation to persist in both truth states. A
    # change anywhere in its pattern vetoes transfer, even on partial data.
    stable={}
    excluded={}
    universe=set()
    for r in rows:
        for snapshot in (r.before,r.after):
            if snapshot is not None:
                universe.update(snapshot.present,snapshot.absent)
    for fact in sorted(universe):
        # A fact with a literal argument cannot be tested as background
        # in a row where that object was lifted to a parameter. Its absence
        # from the lifted set need not mean absence from the observation.
        tokens=set(fact.split()[1:])
        def excludes(r):
            return r.before.excludes(fact) and not any(v in tokens for _,v in r.bindings)
        absent=next((r.id for r in demonstrated if excludes(r)),None)
        if absent is not None:
            excluded[fact]=absent
        key=pattern(fact)
        if key in blocked or key in stable or absent is None:
            continue
        on=next((r.id for r in complete if fact in r.before.present),None)
        off=next((r.id for r in complete if excludes(r)),None)
        if on is not None and off is not None:
            stable[key]=dict(fact=fact,present=on,absent=off)
    smallest=None if model["conflicts"] else minimum(rows,complete,witnesses["requires"])
    return dict(complete_successes=len(complete),
                reads=dict(possible=reads,required=witnesses["requires"],excluded=excluded,
                           minimum=smallest),
                writes=writes,persistence=stable,changed_patterns=blocked)


def describe(world, name):
    schema=world.actions.get(identifier(name))
    if not schema or schema.get("scope")!="learned":
        raise ValueError("Declare an action with learned scope.")
    model=world.models.get(name)
    result=dict(source="action_scope",action=name,status=model["status"] if model else "no_examples",
                evidence=[r.id for r in world.transitions.values() if r.action==name])
    if model:
        result.update(deepcopy(model["relevance"]))
        if model["conflicts"]:
            result["conflicts"]=deepcopy(model["conflicts"])
    return result


def estimate(relevance, state, positives, uncertain, bind):
    """Return a separate estimate. Never upgrade a tentative fact to certain."""
    if not state.complete or not uncertain:
        return {}
    assumptions=[]
    for fact in uncertain:
        key=pattern(fact)
        witness=relevance["persistence"].get(key)
        if witness is None:
            return {}
        assumptions.append(dict(fact=bind([fact])[0],pattern=key,present=fact in state.present,
                                witness=dict(witness)))
    carried=state.present.intersection(uncertain)
    return dict(estimated_after=bind(set(positives)|carried),assumptions=assumptions)
