"""Bounded recurrent verification on the live program and example state.

The transition is shared across passes. Its only targets are supplied examples
and consequences of an explicit caller contract. Predictions are never targets.
"""
from dataclasses import dataclass
from itertools import combinations

from rulelab.discovery.support import equal
from rulelab.discovery.review import UNKNOWN, structure


def consequences(cases,law):
    """Return derived examples, each with its original observed parent(s)."""
    if not law:
        return []
    def small(x):
        return (type(x) in (list,tuple,str) and len(x)<=16 and len(repr(x))<=180
                and all(type(v) is str or type(v) is int and abs(v)<=128 for v in x))
    rows = []
    for i,(args,y) in enumerate(cases):
        if len(args)!=1 or type(args[0]) not in (list,tuple,str):
            continue
        x = args[0]
        if not small(x):
            continue
        if law=='permutation':
            for v in [x[::-1]]+[x[k:]+x[:k] for k in range(1,len(x))]:
                rows.append(((v,),y,str(i)))
        if law=='prefix' and type(y) in (list,tuple,str) and len(y)==len(x):
            for k in range(len(x)-1,-1,-1):
                rows.append(((x[:k],),y[:k],str(i)))
        if law=='additive' and type(y) is int:
            for j,(other,z) in enumerate(cases):
                if (len(other)==1 and type(other[0])==type(x) and small(other[0]) and type(z) is int):
                    rows.append(((x+other[0],),y+z,f'{i},{j}'))
    # An inconsistent contract is never allowed to overrule a given example.
    seen = {repr(a):b for a,b in cases}
    derived = []
    for args,y,parent in rows:
        key = repr(args)
        if key in seen:
            if not equal(seen[key],y):
                return None
        elif len(repr(y))<=200:
            seen[key] = y
            derived.append((args,y,parent))
    return derived[:12]


@dataclass(frozen=True)
class State:
    live: tuple
    unresolved: frozenset
    seen: frozenset = frozenset()


def focus(items,review,live):
    """Park weaker programs reversibly. A finite fingerprint never proves identity."""
    if review.beam is None:
        return live,[]
    active,seen,status = [],{},[]
    certified = review.flow and review.checks and '0' not in review.checks
    for i,item in enumerate(items):
        sig = tuple(None if p is UNKNOWN else (type(p),repr(p)) for p in item.predictions)
        if i not in live:
            reason = 'contradicted'
        elif certified and review.evidence.get(structure(item.body)):
            reason = 'omission'
        elif sig in seen:
            reason = 'same probes'
        elif len(active)>=review.beam:
            reason = 'budget'
        else:
            reason = 'active'
            active.append(i)
            if sum(p is not None for p in sig)>=2:
                seen[sig] = i
        status.append(dict(status=reason,representative=seen.get(sig) if reason=='same probes' else None))
    return tuple(active),status


def advance(state,items,probes,derived,active):
    """Choose one observation for the current unresolved pairs, then update."""
    best = None
    unresolved = [pair for pair in combinations(active,2) if pair in state.unresolved]
    for k in range(len(probes)):
        if k in state.seen:
            continue
        # Proven targets check the reserve too. A narrow beam cannot create
        # false uniqueness or protect a parked program from disproof.
        roles = state.live if k<len(derived) else active
        votes = {i:items[i].predictions[k] for i in roles
                 if items[i].predictions[k] is not UNKNOWN}
        reject = {i for i,v in votes.items() if k<len(derived) and not equal(v,derived[k][1])}
        split = {(a,b) for a,b in unresolved if a in votes and b in votes
                 and not equal(votes[a],votes[b])}
        if not split and not reject:
            continue
        score = (len(reject),len(split),len(votes))
        if best is None or score>best[0]:
            best = score,k,votes,reject,split
    if best is None:
        return state,None
    _,k,votes,reject,split = best
    live = tuple(i for i in state.live if i not in reject)
    pairs = frozenset((a,b) for a,b in state.unresolved-split if a in live and b in live)
    row = dict(step=len(state.seen)+1,inputs=repr(probes[k])[:450],before=len(state.live),
               remaining=len(live),unresolved=len(pairs),separated=len(split),
               rejected=','.join(map(str,sorted(reject))),labeled=k<len(derived),
               expected=repr(derived[k][1]) if k<len(derived) else None,
               parents=derived[k][2] if k<len(derived) else '')
    predictions = [dict(step=row['step'],candidate=i,prediction=repr(v),rejected=i in reject)
                   for i,v in votes.items()]
    return State(live,pairs,state.seen|{k}),(row,predictions)


def refine(items,review):
    live = tuple(range(len(items)))
    state = State(live,frozenset(combinations(live,2)))
    log,votes = [],[]
    reason = 'budget'
    if review.derived is None:
        reason = 'inconsistent contract'
    else:
        for _ in range(review.passes):
            active,_ = focus(items,review,state.live)
            state,change = advance(state,items,review.probes,review.derived,active)
            if not change:
                reason = 'fixed point'
                break
            row,predictions = change
            log.append(row)
            votes.extend(predictions)
            if not state.live:
                reason = 'no survivor'
                break
            if not state.unresolved and not review.derived:
                reason = 'separated'
                break
    result = dict(budget=review.passes,law=review.law,stop=reason,rounds=log,votes=votes,
                  live=list(state.live),unresolved=len(state.unresolved))
    if review.beam:
        active,status = focus(items,review,state.live)
        result.update(beam=review.beam,active=list(active),disposition=status)
    return result
