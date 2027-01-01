"""Small enumerative search with explicit feedback over successive world revisions."""
from copy import deepcopy
from dataclasses import dataclass
from itertools import combinations

from world_data import identifier, scalar
from world_program import Execution, Plan, field


@dataclass(frozen=True)
class Search:
    plans: tuple
    feedback: tuple = ()

    @classmethod
    def start(cls, data):
        if not isinstance(data, dict) or data.keys() - {"from", "where", "fields"}:
            raise ValueError("Supply a collection, optional candidate filters and numeric fields.")
        source = identifier(data.get("from"))
        if source == "feedback":
            raise ValueError("A search cannot train on its own feedback.")
        fields = data.get("fields", [])
        filters = data.get("where", [])
        if (not isinstance(filters, list) or len(filters) > 4 or not isinstance(fields, list)
                or len(fields) > 3 or len({field(f) for f in fields}) != len(fields)):
            raise ValueError("Use up to four filters and three distinct fields.")
        base = Plan.parse({"from": source, "op": "count", "where": filters})
        plans = []
        for length in range(len(filters)+1):
            for subset in combinations(base.conditions, length):
                plans.append(Plan(source, subset, "count", None))
                plans.extend(Plan(source, subset, "sum", f) for f in fields)
        # Distinguish boolean and numeric predicates even though True == 1 in Python.
        return cls(tuple({repr(plan): plan for plan in plans}.values()))


def learn(world, data, name=None, expected=None):
    if isinstance(data, str):
        if name is not None or identifier(data) not in world.searches:
            raise ValueError("Resume an existing search by name.")
        name = data
        search = world.searches[name]
    else:
        if identifier(name) in world.programs or name in world.searches:
            raise ValueError("Choose a new program name.")
        if len(world.searches) >= 8 or len(world.programs.keys() | world.searches.keys()) >= 32:
            raise ValueError("World search capacity reached.")
        search = Search.start(data)
    if expected is not None and (type(expected) not in (int, float) or not scalar(expected)):
        raise ValueError("Feedback must be a finite number.")
    if expected is not None and len(search.feedback) >= 16:
        raise ValueError("Search has reached the feedback limit.")

    checks = []
    for plan in search.plans:
        trial = Execution(world, plan).result(expected=expected)
        checks.append(dict(program=plan.spec(), answer=trial["answer"], status=trial["status"]))
    out = dict(source="world", search=name, revision=world.revision, tried=len(checks),
               checks=checks, remaining=len(checks), answer=None)
    if any(check["status"] == "unknown" for check in checks):
        # Missing observations cannot refute a hypothesis or justify promotion.
        return dict(out, status="unknown")
    if expected is None:
        out["status"] = "probe"
    else:
        keep = tuple(plan for plan, check in zip(search.plans, checks) if check["status"] == "passed")
        if not keep:
            return dict(out, status="conflict")
        record = dict(name=name, revision=world.revision, expected=expected,
                      tested=len(checks), remaining=len(keep))
        search = Search(keep, search.feedback + (record,))
        out.update(remaining=len(keep), status="ambiguous")
        if len(keep) == 1:
            out.update(status="identified", program=keep[0].spec())
            world.programs[name] = keep[0].spec()
    world.searches[name] = search
    world.last = deepcopy(out)
    return out
