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
    mismatch: int = 0
    resumed: int = 0
    dominated: int = 0
    complete_flow: int = 0

    def summary(self):
        return vars(self).copy()


def derivation(witness,text):
    """Keep a bounded account of the selected path, including intermediate values."""
    path = []
    while witness is not None:
        path.append(witness)
        witness = witness.parent
    return [dict(step=i,expression=w.code[:370],observations=repr(w.observed)[:480],
                 cue=' | '.join(m[0] for m in re.finditer(w.cue,text,re.I))[:200] if w.cue else '',
                 support=round(w.priority,4)) for i,w in enumerate(reversed(path))]
