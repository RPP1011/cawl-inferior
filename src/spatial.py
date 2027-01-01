"""Ground the existing question grammar and learned rewrites in an explicit 2-D scene."""
import itertools
import json
import math
import re

import language
from scene import DIR, Frame, World, key, singular


INSPECT = {"type": "function", "patterns": [], "function": {
    "name": "inspect_scene", "parameters": {"type": "object",
        "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]}}}


def inspect_asset(session, asset_id, command):
    if not re.fullmatch(r"[\w.-]{1,128}", asset_id) or asset_id in (".", ".."):
        raise ValueError("Expected an opaque asset ID.")
    call = session.tools.plan("/call inspect_scene " + json.dumps({"asset_id": asset_id}), [INSPECT])
    session.scene_command = command
    return call


def request(session, data):
    """An asset ID is opaque. Only a host can turn it into a scene."""
    if (data.keys() - {"scene", "question", "run", "start", "reset"}
            or ("run" in data) == ("question" in data)
            or ("start" in data and "run" not in data)):
        raise ValueError("Use scene with question or with run and an optional start.")
    command = {k: data[k] for k in ("question", "run", "start") if k in data}
    if any(not isinstance(v, str) or not v.strip() or len(v) > 1200 for v in command.values()):
        raise ValueError("Use short nonempty scene commands.")
    scene = data["scene"]
    if isinstance(scene, str):
        return inspect_asset(session, scene, command)
    return answer(scene, session.notebook, **command)


def _pair(value, positive=False):
    if (not isinstance(value, list) or len(value) != 2
            or any(type(v) not in (int, float) or abs(v) > 1_000_000
                   or not math.isfinite(v) or (positive and v <= 0) for v in value)):
        raise ValueError("Expected two finite coordinates or positive dimensions.")
    return value


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 80 or not key(value):
        raise ValueError("Expected a short object name.")
    return key(value)


def _objects(scene):
    if not isinstance(scene, dict) or not isinstance(scene.get("structure", {}), dict):
        raise ValueError("Expected scene geometry.")
    panels = scene.get("structure", {}).get("panels", [])
    instances = scene.get("instances", [])
    if not isinstance(panels, list) or not isinstance(instances, list) or len(panels) + len(instances) > 64:
        raise ValueError("Expected lists of up to 64 objects in total.")
    for group, path, kind in [(panels, "/structure/panels", "panel"),
                              (instances, "/instances", "instance")]:
        for i, row in enumerate(group):
            if not isinstance(row, dict):
                raise ValueError("Expected an object with a position.")
            obj = dict(id=f"{kind}_{i+1}", path=f"{path}/{i}", position=_pair(row.get("position")))
            if kind == "panel":
                obj["size"] = _pair(row.get("size"), positive=True)
                obj["area"] = math.prod(obj["size"])
                obj["name"] = _name(row.get("role", "panel"))
            else:
                obj["name"] = _name(row.get("concept"))
                if "score" in row:
                    if type(row["score"]) not in (int, float) or not 0 <= row["score"] <= 1:
                        raise ValueError("Expected a detection score from 0 to 1.")
                    obj["score"] = row["score"]
                if "color" in row:
                    obj["color"] = _name(row["color"])
            yield obj


def _order(rows, measure, op, relation):
    """Only connect consecutive ranks. World supplies inverses and transitive walks."""
    world = World()
    previous = []
    for _, group in itertools.groupby(sorted(rows, key=measure), measure):
        current = list(group)
        for a, b in itertools.product(previous, current):
            world.apply(Frame(len(world.events)+1, op, (a["id"], b["id"], relation),
                              (a["path"], b["path"])))
        previous = current
    return world


class Grounding:
    def __init__(self, data):
        self.objects = {obj["id"]: obj for obj in _objects(data)}
        objects = self.objects.values()
        self.panels = [obj for obj in objects if "area" in obj]
        # Keep independent axes. A diagonal displacement has two true projections.
        self.axes = [_order(objects, lambda o: o["position"][axis], "dir", rel)
                     for axis, rel in enumerate(("left", "above"))]
        self.size = _order(self.panels, lambda o: -o["area"], "gt", "size")
        self.steps = []

    def resolve(self, world, *query):
        result = world.resolve(*query)
        if result:
            self.steps.append(dict(query=query, answer=result.value, proof=result.proof))
            return result.value

    def matches(self, noun):
        noun = key(noun)
        if noun in self.objects:
            return [self.objects[noun]]
        return [o for o in self.objects.values()
                if noun == o["name"] or (noun == "panel" and "area" in o)]

    def bind(self, noun):
        match = re.fullmatch(r"(larger|bigger|smaller|largest|biggest|smallest) (?:panel|one)", key(noun))
        if match:
            if match[1].endswith("er") and len(self.panels) != 2:
                return None
            sign = "-1" if match[1].startswith("small") else "1"
            return self.resolve(self.size, "winner", "size", sign)
        hits = self.matches(noun)
        if len(hits) == 1:
            return hits[0]["id"]

    def direction(self, reference, subject, direction):
        if not reference or not subject or direction not in DIR or subject == reference:
            return None
        axis = 0 if DIR[direction][0] else 1
        a, b = (self.objects[k]["position"][axis] for k in (reference, subject))
        if a == b:
            return None
        return self.resolve(self.axes[axis], "affect", reference, subject, direction)

    def walk(self, start, path):
        node = self.bind(start)
        if not 1 <= len(path) <= 64 or any(d not in DIR for d in path):
            return None
        for direction in path:
            if not node:
                return None
            node = self.resolve(self.axes[0 if DIR[direction][0] else 1], "neighbour", node, direction)
        return node

    def inventory(self, noun, count):
        # Only positive detections are evidence. Missing detections do not prove absence.
        noun = re.sub(r"^(?:any|a few) ", "", key(noun))
        noun = {"people": "person", "persons": "person"}.get(noun, noun)
        hits = self.matches(noun) or self.matches(singular(noun))
        if not hits:
            return None
        if count:
            world = World()
            for obj in hits:
                world.apply(Frame(1, "take", ("scene", obj["id"]), (obj["path"],)))
            return self.resolve(world, "count", "scene")
        self.steps.append(dict(query=("exists", noun), answer="yes",
                               proof=tuple(obj["path"] for obj in hits)))
        return "yes"

    def ask(self, question):
        text = key(question)
        # For exactly two panels, "on the left" can denote the left member of the pair.
        side = re.fullmatch(r"is (?:the )?(larger|smaller) panel on the (left|right)", text)
        if side and len(self.panels) == 2:
            other = "smaller" if side[1] == "larger" else "larger"
            text = f"is the {side[1]} panel {side[2]} of the {other} panel"
        count = re.fullmatch(r"how many (.+?)(?: are there| are shown| are visible| are| can you see| do you see)?"
                             r"(?: (?:in|on) (?:this |the )?(?:image|picture|photo|scene))?", text)
        if count:
            return self.inventory(count[1], True)
        present = re.fullmatch(r"(?:is there|are there|can you see|do you see) (.+?)"
                               r"(?: (?:in|on) (?:this |the )?(?:image|picture|photo|scene))?", text)
        if present:
            return self.inventory(present[1], False)
        parsed = language.query(text)
        if not parsed:
            return None
        op, *args = parsed
        if op == "affect":
            return self.direction(self.bind(args[0]), self.bind(args[1]), args[2])
        if op == "neighbour":
            return self.walk(args[0], [args[1]])
        if op == "where" and " relative to " in args[0]:
            subject, reference = map(self.bind, args[0].split(" relative to ", 1))
            north = self.direction(reference, subject, "north")
            east = self.direction(reference, subject, "east")
            if north and east:
                return ("North" if north == "yes" else "South") + ("east" if east == "yes" else "west")
        if op in ("winner", "larger") and args[0] == "size":
            if re.search(r"\b(?:wider|widest)\b", text):
                return None
            if op == "winner" and len(args) == 2 and not re.search(r"\bpanels?\b", text):
                return None
            ids = [self.bind(noun) for noun in args[2:]]
            if all(ids):
                return self.resolve(self.size, op, *args[:2], *ids)
        if op == "attribute":
            obj = self.objects.get(self.bind(args[0]))
            if obj and "color" in obj:
                world = World()
                world.apply(Frame(1, "prop", (obj["id"], obj["color"], "color"), (obj["path"],)))
                return self.resolve(world, op, obj["id"], "color")


def answer(scene, notebook, *, question=None, run=None, start=None):
    grammar = notebook.predict(run) if run is not None else None
    if grammar:
        if not grammar["known"]:
            return grammar
        question = grammar["answer"]
    grounding = Grounding(scene)
    value = (grounding.walk(start, question.split()) if start is not None
             else grounding.ask(question))
    result = dict(source="spatial", origin=_name(scene.get("origin", "provided")),
                  answer=value, steps=grounding.steps,
                  objects=list(grounding.objects.values()))
    if grammar:
        result["grammar"] = grammar
    if value is None:
        result["reason"] = "Unsupported question or insufficient unambiguous scene evidence."
    return result
