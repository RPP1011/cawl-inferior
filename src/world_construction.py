"""Request-local state for constructing expressions from world observations.

A terminal has no successors, so one contradictory observation is conclusive.
An intermediate view may still be consumed by a different operator.
"""
from dataclasses import dataclass
import re


def encode(intent,params,inputs,result,goal):
    return dict(instruction=intent.strip()[:512],
                arguments=', '.join(f'{p}={t}' for p,t in zip(params,inputs))[:512],
                target=str(result)[:180],
                route='relation' if goal else 'outside flow types')


def spans(words,readings):
    """Preserve the lexer's readings, including stretches it could not bind.

    A reading is a possible meaning, never itself a verified obligation.
    Offsets are zero-based token ranges in the normalized instruction.
    """
    end = 0
    def row(i,j,op):
        return dict(start=i,stop=j,phrase=' '.join(words[i:j])[:192],operation=op)
    for r in readings:
        if r.start>end:
            yield row(end,r.start,None)
        yield row(r.start,r.stop,r.name)
        end = max(end,r.stop)
    if end<len(words):
        yield row(end,len(words),None)


@dataclass
class Construction:
    attempted: int = 0
    type_conflict: int = 0
    missing_operand: int = 0
    repeated: int = 0
    equivalent: int = 0
    grouped: int = 0
    reserved: int = 0
    reopened: int = 0
    bound_pruned: int = 0
    mismatch: int = 0
    resumed: int = 0
    dominated: int = 0
    complete_flow: int = 0

    def summary(self):
        return vars(self).copy()


def admit(frontier,seen,items,stats):
    """Stream one representative per full observation vector to the next layer.

    The caller checks the witness as a possible terminal before offering it.
    repr preserves list vs tuple, bool vs int and order in the literal domain.
    """
    for w in items:
        if not w or not all(type(v) in (list,tuple,str) for v in w.observed):
            continue
        if max(map(len,w.observed))>512 or sum(map(len,w.observed))>1200:
            continue
        digest = repr(w.observed)
        if len(digest)>15000:
            continue
        if digest in seen:
            stats.grouped += 1
            continue
        old = frontier.get(digest)
        if old is not None:
            stats.grouped += 1
            if old.priority>=w.priority:
                continue
        frontier[digest] = w


def promising(prefix,remaining,best):
    """Admissible upper bound for descendants of a single-output expression.

    Each operation can gain at most 1.8 times the sum of a text hit (1)
    and a name hit (0.35). Ignore length and all other nonpositive penalties.
    Keep ties and a margin for floating point noise.
    """
    ceiling = prefix.reward - .72*prefix.depth + remaining*(1.8*1.35-.72)
    return best is None or ceiling+1e-9>=best.priority


def derivation(witness,text):
    """Keep a bounded account of the selected path, including intermediate values."""
    path = []
    while witness is not None:
        path.append(witness)
        witness = witness.parent
    return [dict(step=i,expression=w.code[:370],observations=repr(w.observed)[:480],
                 cue=' | '.join(m[0] for m in re.finditer(w.cue,text,re.I))[:200] if w.cue else '',
                 support=round(w.priority,4)) for i,w in enumerate(reversed(path))]
