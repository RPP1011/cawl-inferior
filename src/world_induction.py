"""Session-local evidence for reusable edit schemas, with no payloads or project names."""
from collections import defaultdict
from hashlib import sha256
from world_constraints import encode
from world_data import Table


def history(world):
    return list(world.tables["patterns"].rows) if "patterns" in world.tables else []


def scores(world):
    counts = defaultdict(lambda: [0, 0])
    for row in history(world):
        pair = counts[row["shape"], row["rule"]]
        pair[0] += row["wins"]
        pair[1] += row["losses"]
    return {key: (1+w)/(2+w+l) for key, (w,l) in counts.items()}


def remember(world, source, cases, rules, trials):
    evidence = sha256(encode([source.text,cases,rules]).encode()).hexdigest()[:24]
    rows = history(world)
    if not any(row["example"] == evidence for row in rows):
        groups = defaultdict(set)
        for row in trials:
            if row["id"]:
                groups[row["shape"], row["rule"]].add(row["status"])
        for (shape, rule), results in groups.items():
            # At most one vote per schema per example set. Unselected fits are inconclusive.
            if "selected" in results or results == {"rejected"}:
                rows.append(dict(example=evidence, shape=shape, rule=rule,
                                 wins=int("selected" in results), losses=int(results == {"rejected"})))
    return Table.observe("patterns", rows[-256:], "execution/examples")

