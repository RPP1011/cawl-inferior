"""Read-only predictions from the set of compatible positive-conjunctive operators."""
from dataclasses import dataclass
from itertools import combinations

from action_semantics import as_observed, missing_inputs, overlapping_writes, parse
from world_data import identifier

ENUMERATE_LIMIT = 10


@dataclass(frozen=True)
class Requirements:
    candidates: frozenset
    clauses: tuple

    def for_binding(self, bindings):
        # Two candidate reads may refer to the same fact in this call.
        slots={v:"$"+k for k,v in bindings}
        def local(facts):
            return frozenset(as_observed(f,slots) for f in facts)
        return Requirements(local(self.candidates),tuple((e,local(m)) for e,m in self.clauses))

    def allows(self, required):
        return all(required & missing for _, missing in self.clauses)

    def assignments(self):
        if len(self.candidates) > ENUMERATE_LIMIT:
            return None
        names = sorted(self.candidates)
        return [frozenset(items) for n in range(len(names)+1) for items in combinations(names,n)
                if self.allows(frozenset(items))]

    def describe(self):
        models = self.assignments()
        forced = {next(iter(m)) for _,m in self.clauses if len(m)==1}
        possible = sorted(self.candidates-forced)
        distinguishing = None
        if possible:
            def imbalance(fact):
                return abs(2*sum(fact in m for m in models)-len(models))
            pivot = min(possible,key=imbalance) if models else possible[0]
            distinguishing = dict(unknown=pivot, present=sorted(self.candidates-{pivot}),
                                   absent=[pivot], question="Was the action applicable in this situation?")
            if models:
                no = sum(pivot in m for m in models)
                distinguishing.update(accepting=len(models)-no,rejecting=no)
        return dict(candidates=sorted(self.candidates),necessary=sorted(forced),
                    constraints=[dict(evidence=e,at_least_one=sorted(m)) for e,m in self.clauses],
                    count=len(models) if models is not None else None,
                    examples=[sorted(m) for m in models[:8]] if models else [],
                    distinguishing=distinguishing)


def collect(world, name):
    identifier(name)
    if name not in world.actions:
        raise ValueError("Declare an action signature first.")
    rows=[r for r in world.transitions.values() if r.action==name]
    model=world.models.get(name)
    if not model or model["status"]=="conflict" or not any(
            r.before.complete and r.after is not None and r.after.complete for r in rows):
        return rows,model,None
    candidates=frozenset(model["candidates"])
    # Rejection of A+B when C,D are missing establishes C OR D. Do not
    # turn a disjunction into two individually necessary prerequisites.
    clauses=[]
    for r in rows:
        if r.after is not None:
            continue
        missing=missing_inputs(candidates,r)
        if missing and all(r.before.excludes(f) for f in missing.values()):
            clauses.append((r.id,frozenset(missing)))
    return rows,model,Requirements(candidates,tuple(clauses))


def hypotheses(world,name):
    rows,model,req=collect(world,name)
    result=dict(source="hypotheses",action=name,status=model["status"] if model else "no_examples",
                evidence=[r.id for r in rows], count=None)
    if req is not None:
        result.update(req.describe())
    return result


def effects(rows, state, bindings=()):
    """Agree only on values shared by identity, constant true and constant false effects."""
    success=[r for r in rows if r.after is not None]
    universe=set(state.present|state.absent)
    for r in success:
        universe.update(r.before.present,r.before.absent,r.after.present,r.after.absent)
    # An object bound in this call appears in the lifted input only as a
    # variable. A literal occurrence from an older call would count it twice.
    bound=set(bindings)
    positives,negatives,uncertain=[],[],[]
    for fact in sorted(universe):
        if bound and bound.intersection(fact.split()):
            continue
        outcomes=set()
        if not any(r.after.excludes(fact) for r in success):
            outcomes.add(True)
        if not any(fact in r.after.present for r in success):
            outcomes.add(False)
        changed=any((fact in r.before.present and r.after.excludes(fact)) or
                    (r.before.excludes(fact) and fact in r.after.present) for r in success)
        if not changed:
            if not state.excludes(fact):
                outcomes.add(True)
            if fact not in state.present:
                outcomes.add(False)
        if outcomes=={True}:
            positives.append(fact)
        elif outcomes=={False}:
            negatives.append(fact)
        else:
            uncertain.append(fact)
    return positives,negatives,uncertain


def predict(world, data):
    if not isinstance(data,dict) or data.keys()-{"action","before","arguments"}:
        raise ValueError("Predict from an action, its arguments and a before state.")
    query,background=parse(dict(data,id="query",applicable=False),world.actions,prediction=True)
    rows,model,req=collect(world,query.action)
    state=query.before
    slots={"$"+k:v for k,v in query.bindings}
    def bind(facts):
        return sorted(" ".join(slots.get(t,t) for t in f.split()) for f in facts)
    result=dict(source="action_prediction",action=query.action,status="unknown",applicable=None,
                after=None,evidence=[r.id for r in rows],revision=world.revision)
    if model and model["status"]=="conflict":
        return dict(result,status="conflict",reason="Conflicting observations.")
    if not rows:
        return dict(result,reason="No demonstrations for this action.")
    if overlap:=overlapping_writes(model,slots.values()):
        return dict(result,reason="An argument overlaps a fixed object in the learned rule.",
                    overlapping=overlap)
    transfer=bool(query.bindings) and not any(r.bindings==query.bindings for r in rows if r.after is not None)
    identified=req is not None and not any(p["kind"]=="vary_argument" for p in model["probes"])
    # Monotonicity: a subset of a rejected input cannot add a missing prerequisite.
    if state.complete:
        for r in rows:
            if (r.after is None and r.bindings==query.bindings
                    and state.present<=r.before.present):
                return dict(result,status="rejected",applicable=False,witness=r.id)
    if transfer and not identified:
        return dict(result,reason="Need successful examples with different argument values.")
    if req is None:
        return dict(result,reason="Need a complete successful observation.")
    if query.bindings:
        req=req.for_binding(query.bindings)
    for witness,missing in req.clauses:
        if all(state.excludes(f) for f in missing):
            return dict(result,status="rejected",applicable=False,witness=witness,
                        missing_alternatives=bind(missing))
    possible=req.candidates-state.present
    if possible:
        # The largest hypothesis rejects when any candidate is missing. A
        # second witness accepts if it can satisfy each rejection constraint.
        compatible=req.candidates-{f for f in possible if state.excludes(f)}
        unknown={f for f in possible if not state.excludes(f)}
        result.update(reason="The evidence does not decide applicability.",
                      check=bind(unknown),unresolved=bind(possible),
                      alternatives=dict(accept_if_present=bind(compatible),
                                        reject_if_any_absent=bind(req.candidates)))
        # An extra conditional forecast never changes the strict decision.
        relevance=model.get("relevance")
        if state.complete and relevance and (minimum:=relevance["reads"]["minimum"]):
            if set(bind(minimum["requires"]))<=set(bind(state.present)):
                from action_scope import estimate
                pos,_,uncertain=effects(rows,state,slots.values())
                extrapolation=estimate(relevance,state,pos,uncertain,bind)
                result["minimal_forecast"]=dict(
                    applicable=True,requires=bind(minimum["requires"]),unverified=bind(possible),
                    after=extrapolation.get("estimated_after") if uncertain else bind(pos),
                    assumptions=extrapolation.get("assumptions",[]),uncertain=bind(uncertain))
        return result
    pos,neg,uncertain=effects(rows,state,slots.values())
    if "relevance" in model:
        from action_scope import estimate
        result.update(estimate(model["relevance"],state,pos,uncertain,bind))
    pos.extend(background.present)
    neg.extend(background.absent)
    return dict(result,status="applicable",applicable=True,
                scope=world.actions[query.action].get("scope","full"),
                after=bind(pos) if state.complete and not uncertain else None,
                certain=dict(present=bind(pos),absent=bind(neg)),uncertain=bind(uncertain))
