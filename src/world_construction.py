"""Request-local state for constructing expressions from world observations.

A terminal has no successors, so one contradictory observation is conclusive.
An intermediate view may still be consumed by a different operator.
"""
from dataclasses import dataclass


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


def derivation(witness):
    """Keep a bounded account of the selected path, including intermediate values."""
    path = []
    while witness is not None:
        path.append(witness)
        witness = witness.parent
    return [dict(step=i,expression=w.code[:370],observations=repr(w.observed)[:480],
                 support=round(w.priority,4)) for i,w in enumerate(reversed(path))]
