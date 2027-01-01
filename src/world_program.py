"""A small typed query language shared by observations, grammar commands and programs."""
from copy import deepcopy
from dataclasses import dataclass
import json
import operator
import re

from world_data import Unknown, identifier, scalar, view

COMPARE = {"=": operator.eq, "!=": operator.ne, ">": operator.gt, "<": operator.lt,
           ">=": operator.ge, "<=": operator.le}
SPACE = {"left": (0, "<"), "right": (0, ">"), "above": (1, "<"), "below": (1, ">")}
REDUCE = {"count": len, "sum": sum, "min": min, "max": max, "select": list}
NUMBER = (int, float)


def field(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 80:
        raise ValueError("Invalid field.")
    return value


@dataclass(frozen=True)
class Plan:
    source: str
    conditions: tuple
    op: str
    column: str | None

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or data.keys() - {"from", "where", "op", "field"}:
            raise ValueError("Expected a collection, filters and reduction.")
        source = identifier(data.get("from"))
        op = data.get("op")
        if not isinstance(op, str) or op not in REDUCE:
            raise ValueError("Expected count, sum, min, max or select.")
        if (op == "count") == ("field" in data):
            raise ValueError("Use a field for all operations except count.")
        column = None if op == "count" else field(data["field"])
        filters = data.get("where", [])
        if not isinstance(filters, list) or len(filters) > 8:
            raise ValueError("Expected at most eight filters.")
        for item in filters:
            if not isinstance(item, list) or len(item) != 3:
                raise ValueError("Use [field, comparison, value].")
            name, comparison, value = item
            field(name)
            if not isinstance(comparison, str) or comparison not in (*COMPARE, *SPACE):
                raise ValueError("Unknown comparison.")
            if not scalar(value) or value is None or (
                    comparison in SPACE and (not isinstance(value, str) or not value.strip())):
                raise ValueError("Invalid comparison value.")
        return cls(source, tuple(map(tuple, filters)), op, column)

    def spec(self):
        result = {"from": self.source, "where": [list(c) for c in self.conditions], "op": self.op}
        if self.column:
            result["field"] = self.column
        return result


def value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def parse_question(text):
    """Controlled phrases can also be the output of a taught rewrite."""
    text = text.strip().rstrip(".?")
    match = re.fullmatch(r"(?:count|how many) ([a-z]\w*?)(?: where (.+))?", text, re.I)
    if match:
        source, filters = match.groups()
        spec = {"from": source.lower(), "op": "count"}
    else:
        match = re.fullmatch(r"(sum|min|max|select) (\w+) (?:in|from) ([a-z]\w*)(?: where (.+))?", text, re.I)
        if not match:
            return None
        op, column, source, filters = match.groups()
        spec = {"from": source.lower(), "op": op.lower(), "field": column}
    spec["where"] = []
    if filters:
        for part in re.split(r" and ", filters, flags=re.I):
            m = re.fullmatch(r"(\w+)\s*(<=|>=|!=|=|<|>| is (?:left of|right of|above|below))\s*(.+)", part, re.I)
            if not m:
                raise ValueError("Invalid filter syntax.")
            name, op, rhs = m.groups()
            op = op.lower().strip().removeprefix("is ").removesuffix(" of")
            spec["where"].append([name, op, value(rhs.strip())])
    return Plan.parse(spec)


def compare(a, op, b):
    if a is None or b is None:
        raise Unknown("Missing field value.")
    if type(a) is not type(b) and not (type(a) in NUMBER and type(b) in NUMBER):
        raise Unknown("Incompatible comparison types.")
    return COMPARE[op](a, b)


class Execution:
    """Build an inspectable dataflow graph as operators consume observations."""
    def __init__(self, world, plan):
        self.world = world
        self.plan = plan
        self.nodes = []
        self.proof = set()
        self.positions = {}
        self.groundings = {}

    def add(self, op, kind, **fields):
        i = len(self.nodes)
        self.nodes.append(dict(id=i, op=op, inputs=[i-1] if i else [], type=kind, **fields))

    def position(self, name):
        if not isinstance(name, str):
            raise Unknown("Spatial references require entity names.")
        if name not in self.positions:
            self.world.steps = []
            node = self.world.bind(name)
            steps = deepcopy(self.world.steps)
            self.groundings[name] = dict(object=node, steps=steps)
            for step in steps:
                self.proof.update(step["proof"])
            if not node:
                raise Unknown("Unresolved or ambiguous spatial reference.")
            obj = self.world.objects[node]
            self.proof.add(obj["path"])
            self.groundings[name]["path"] = obj["path"]
            self.positions[name] = list(obj["position"])
        return self.positions[name]

    def matches(self, row, condition):
        name, comparison, other = condition
        item = row.get(name)
        if comparison in SPACE:
            axis, op = SPACE[comparison]
            return compare(self.position(item)[axis], op, self.position(other)[axis])
        return compare(item, comparison, other)

    def run(self, table=None):
        plan = self.plan
        self.add("read", "records", collection=plan.source)
        if table is None:
            table = view(self.world, plan.source)
        rows = table.rows
        self.nodes[-1].update(origin=table.origin, observed=len(rows))
        self.proof.update(p for paths in table.proof for p in paths)
        for condition in plan.conditions:
            self.add("filter", "records", predicate=list(condition))
            rows = tuple(row for row in rows if self.matches(row, condition))
            self.nodes[-1]["observed"] = len(rows)
        if table.origin.startswith("python/") and plan.op == "select":
            # Preserve row order and repeated values. The scan evidence also includes
            # rejected rows, so it cannot tell a caller which lines actually matched.
            locations = {id(row): proof[0] for row, proof in zip(table.rows, table.proof)}
            self.nodes[-1]["matched"] = [locations[id(row)] for row in rows]
        values = rows
        if plan.column:
            self.add("project", "values", field=plan.column)
            values = [row.get(plan.column) for row in rows]
            if any(v is None for v in values):
                raise Unknown("Projection requires known values.")
            self.nodes[-1]["observed"] = len(values)
        self.add(plan.op, "values" if plan.op == "select" else "number")
        if plan.op in ("min", "max") and not values:
            raise Unknown("No values for an extremum.")
        if plan.op in ("sum", "min", "max") and any(type(v) not in NUMBER for v in values):
            raise Unknown("A numeric reduction requires numbers.")
        result = REDUCE[plan.op](values)
        self.nodes[-1]["observed"] = result if plan.op != "select" else len(result)
        return result

    def result(self, *, expected=None):
        result = dict(source="world", revision=self.world.revision, program=self.plan.spec(),
                      graph=self.nodes, positions=self.positions, groundings=self.groundings,
                      answer=None, status="unknown")
        try:
            answer = self.run()
            result.update(answer=answer, status="computed")
            if expected is not None:
                passed = type(answer) in NUMBER and answer == expected
                self.add("check", "boolean", expected=expected, observed=passed)
                result["status"] = "passed" if passed else "failed"
        except Unknown as exc:
            self.nodes[-1]["unresolved"] = True
            result["reason"] = str(exc)
        result["evidence"] = sorted(self.proof)
        return result


def render(plan):
    """Emit the plan for validated records and a mapping of resolved entity coordinates."""
    lines = ["def compute(rows, positions):", "    values = []", "    for row in rows:"]
    for name, comparison, other in plan.conditions:
        left, right = f"row[{name!r}]", repr(other)
        if comparison in SPACE:
            axis, comparison = SPACE[comparison]
            left, right = f"positions[{left}][{axis}]", f"positions[{right}][{axis}]"
        op = "==" if comparison == "=" else comparison
        lines.extend([f"        if not ({left} {op} {right}):", "            continue"])
    item = f"row[{plan.column!r}]" if plan.column else "row"
    lines.append(f"        values.append({item})")
    lines.append(f"    return {REDUCE[plan.op].__name__}(values)")
    return "\n".join(lines) + "\n"
