"""Infer positive STRIPS operators from explicit, isolated transition observations."""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import json

from procedure_plan import facts, label
from world_data import Table, identifier


@dataclass(frozen=True)
class Snapshot:
    present: frozenset
    absent: frozenset
    complete: bool

    def excludes(self, fact):
        return fact not in self.present if self.complete else fact in self.absent


def snapshot(raw, slots):
    """Lists declare a closed snapshot. A partial record never implies absences."""
    def lift(values):
        result=set()
        for fact in facts(values,16384):
            words=fact.split()
            if any(t.startswith("$") for t in words) or fact.startswith("finished "):
                raise ValueError("Use observed ground facts, not template variables or completion marks.")
            result.add(label(" ".join(slots.get(t,t) for t in words)))
        return frozenset(result)

    if isinstance(raw,list):
        return Snapshot(lift(raw),frozenset(),True)
    if not isinstance(raw,dict) or not raw or raw.keys()-{"present","absent"}:
        raise ValueError("Supply a complete list or explicit present and absent facts.")
    pos,neg=lift(raw.get("present",[])),lift(raw.get("absent",[]))
    if pos & neg:
        raise ValueError("A snapshot cannot assert both values for one proposition.")
    return Snapshot(pos,neg,False)


@dataclass(frozen=True)
class Transition:
    id: str
    action: str
    bindings: tuple
    before: Snapshot
    after: Snapshot | None


def overlapping_writes(model, values):
    """An argument overlapping a fixed write can create ambiguous effects."""
    if not values:
        return []
    names=set(values)
    relevant=model["rules"]["adds"]+model["rules"]["removes"]
    return sorted({t for fact in relevant for t in fact.split() if t in names})


def as_observed(fact, slots):
    """Look up a template in a row where a fixed object may itself be bound."""
    return " ".join(slots.get(t,t) for t in fact.split()) if slots else fact


def missing_inputs(candidates,row):
    slots={v:"$"+k for k,v in row.bindings}
    return {f:seen for f in candidates if (seen:=as_observed(f,slots)) not in row.before.present}


def possible_inputs(complete,success):
    if not complete:
        return set()
    first=complete[0]
    possible=set(first.before.present)
    if first.bindings:
        # A constant visible in a later example may have been represented
        # by a slot in the first. Keep it if every success is compatible.
        slots={v:"$"+k for k,v in first.bindings}
        for row in complete[1:]:
            possible.update(f for f in row.before.present-possible
                            if as_observed(f,slots) in first.before.present)
    for row in success:
        slots={v:"$"+k for k,v in row.bindings}
        possible={f for f in possible if not row.before.excludes(as_observed(f,slots))}
    return possible


def partition(state):
    """Keep global flags and relations whose every argument is a bound variable."""
    def local(fact):
        return all(t.startswith("$") for t in fact.split()[1:])
    present=frozenset(filter(local,state.present))
    absent=frozenset(filter(local,state.absent))
    return (Snapshot(present,absent,state.complete),
            Snapshot(state.present-present,state.absent-absent,state.complete))


def parse(row, schemas, *, prediction=False):
    if not isinstance(row,dict) or row.keys()-{"id","action","arguments","before","after","applicable"}:
        raise ValueError("Use an observation ID, action, arguments and snapshots.")
    name=identifier(row.get("action"))
    if name not in schemas:
        raise ValueError("Declare the action signature first.")
    schema=schemas[name]
    if any(schema.get(k) for k in ("requires","adds","removes")):
        raise ValueError("A learned action requires a signature without authored semantics.")
    args=row.get("arguments",{})
    if not isinstance(args,dict) or set(args)!={p["name"] for p in schema.get("parameters",[])}:
        raise ValueError("Bind every declared argument exactly once.")
    if any(label(v).split()!=[v] or v.startswith("$") for v in args.values()) or len(set(args.values()))!=len(args):
        raise ValueError("Use distinct one-token values to identify argument roles.")
    slots={v:"$"+k for k,v in args.items()}
    applicable=row.get("applicable",True)
    if type(applicable) is not bool or applicable!=("after" in row):
        raise ValueError("Supply an after state only for an applicable action.")
    before=snapshot(row.get("before"),slots)
    after=snapshot(row["after"],slots) if applicable else None
    background=Snapshot(frozenset(),frozenset(),False)
    if schema.get("scope") in ("arguments","learned"):
        if any(f.split()[0].startswith("$") for s in (before,after) if s for f in s.present|s.absent):
            raise ValueError("Keep predicate symbols distinct from object names.")
    if schema.get("scope")=="arguments":
        before,background=partition(before)
        if after:
            after,other=partition(after)
            if (any(other.excludes(f) for f in background.present)
                    or any(background.excludes(f) for f in other.present)):
                raise ValueError("A changed fact lies outside the declared action scope.")
    sample=Transition(label(row.get("id")),name,tuple(sorted(args.items())),before,after)
    return (sample,background) if prediction else sample


def infer(observations):
    """Identify necessary inputs by contrast and effects by witnessed changes."""
    success=[r for r in observations if r.after is not None]
    rejected=[r for r in observations if r.after is None]
    evidence=defaultdict(lambda:defaultdict(list))
    conflicts, probes = [],[]
    complete=[r for r in success if r.before.complete and r.after.complete]
    if not complete:
        probes.append(dict(kind="complete_success"))
    if success:
        for slot,_ in success[0].bindings:
            bindings={dict(r.bindings)[slot] for r in complete}
            if len(bindings)<2:
                probes.append(dict(kind="vary_argument",parameter=slot))
    possible=possible_inputs(complete,success)
    for r in success:
        for f in r.after.present:
            if r.before.excludes(f):
                evidence["adds"][f].append(r.id)
        for f in r.before.present:
            if r.after.excludes(f):
                evidence["removes"][f].append(r.id)
    for r in success:
        for f in evidence["adds"]:
            if r.after.excludes(f):
                conflicts.append(dict(id=r.id,fact=f,reason="missing predicted addition"))
        for f in evidence["removes"]:
            if f in r.after.present:
                conflicts.append(dict(id=r.id,fact=f,reason="predicted removal still present"))
    if complete:
        for r in rejected:
            # All other possible prerequisites must be known true. An unobserved
            # value cannot isolate which condition caused a rejection.
            missing=missing_inputs(possible,r)
            if not missing:
                conflicts.append(dict(id=r.id,reason="rejected with all candidate inputs present"))
            elif len(missing)==1:
                f=next(iter(missing))
                if r.before.excludes(missing[f]):
                    evidence["requires"][f].append(r.id)
        for f in sorted(possible-evidence["requires"].keys()):
            probes.append(dict(kind="vary_prerequisite",fact=f,
                               instruction="Test with only this candidate absent."))
    status="conflict" if conflicts else "needs_data" if probes else "learned"
    rules={k:sorted(evidence[k]) for k in ("requires","adds","removes")}
    witnesses={k:{f:evidence[k][f] for f in rules[k]} for k in rules}
    return dict(status=status,successes=len(success),rejections=len(rejected),
                candidates=sorted(possible),rules=rules,witnesses=witnesses,
                probes=probes,conflicts=conflicts)


def update(state, batch):
    from world_actions import register

    if not isinstance(batch,list) or not 1<=len(batch)<=512 or len(json.dumps(batch))>8_000_000:
        raise ValueError("Supply 1 to 512 bounded observations.")
    observations=state.transitions.copy()
    for row in batch:
        sample=parse(row,state.actions)
        if sample.id in observations or len(observations)>=512:
            raise ValueError("Use distinct transition IDs and at most 512 observations.")
        observations[sample.id]=sample
    groups=defaultdict(list)
    for t in observations.values():
        groups[t.action].append(t)
    models={name:infer(rows) for name,rows in groups.items()}
    effective=deepcopy(state.actions)
    summaries=[]
    for name,model in models.items():
        summary=dict(action=name,status=model["status"],successes=model["successes"],
                     rejections=model["rejections"],unresolved=len(model["probes"]),
                     conflicts=len(model["conflicts"]))
        if state.actions[name].get("scope")=="learned":
            from action_scope import infer as infer_scope
            relevance=model["relevance"]=infer_scope(groups[name],model)
            reads=relevance["reads"]
            summary.update(scope="learned",required_reads=len(reads["required"]),
                           possible_reads=None if reads["possible"] is None else len(reads["possible"]),
                           excluded_reads=len(reads["excluded"]),
                           writes=sum(len(changes) for changes in relevance["writes"].values()),
                           persistent_patterns=len(relevance["persistence"]))
        if model["status"]=="learned":
            effective[name].update(model["rules"])
        summaries.append(summary)
    _,rules=register(effective)
    # Keep the observations session-local. The public log contains evidence IDs,
    # applicability and scope. A transition never asserts a new current world state.
    log=[dict(id=t.id,action=t.action,applicable=t.after is not None,
              complete=t.before.complete and (t.after is None or t.after.complete))
         for t in observations.values()]
    state.tables.update(action_rules=rules,action_models=Table.observe("action_models",summaries,"learner"),
                        action_evidence=Table.observe("action_evidence",log,"learner"))
    state.transitions=observations
    state.models=models


def schema(world, name):
    """Keep unproved and contradictory observations out of executable rules."""
    from world_actions import Clarify
    if name not in world.actions:
        raise Clarify("Declare the action signature.",missing=[name])
    model=world.models.get(name)
    if model is None:
        if name in world.watches or world.actions[name].get("scope")=="learned":
            raise Clarify("No matched observations for this action yet.",action=name)
        return world.actions[name]
    if model["status"]!="learned":
        raise Clarify("Action semantics need more evidence.",action=name,model=deepcopy(model))
    return dict(world.actions[name],**model["rules"])
