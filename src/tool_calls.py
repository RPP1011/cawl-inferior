"""Opt-in, single-call function routing. Only the host can execute a function."""

import json
import math
import re
from uuid import uuid4

from tool_intent import infer

NAME = re.compile(r"[a-zA-Z_][a-zA-Z_0-9-]{0,63}")
TYPES = {"string": (str,), "integer": (int,), "number": (int, float), "boolean": (bool,)}


def _check_type(value, kind):
    # In Python bool is an int subclass. A JSON boolean is never a number.
    return type(value) in TYPES[kind] and (type(value) is not float or math.isfinite(value))


def _check_field(key, spec, allow_array=True):
    if not isinstance(spec, dict) or not isinstance(spec.get("type"), str):
        raise ValueError(f"Invalid parameter definition for {key}.")
    if allow_array and spec["type"] == "array":
        if spec.keys() - {"type", "items", "description"}:
            raise ValueError(f"Unsupported array constraint on {key}.")
        _check_field(key, spec.get("items"), allow_array=False)
        return
    if spec["type"] not in TYPES or spec.keys() - {"type", "description", "enum"}:
        raise ValueError(f"Unsupported type or constraint on {key}.")
    if "enum" in spec:
        values = spec["enum"]
        if not isinstance(values, list) or not values or not all(_check_type(v, spec["type"]) for v in values):
            raise ValueError(f"Invalid enum for {key}.")


def _schema(tool):
    if not isinstance(tool, dict) or tool.get("type") != "function":
        raise ValueError("Expected a function tool.")
    fn = tool.get("function")
    if not isinstance(fn, dict) or not isinstance(fn.get("name"), str) or not NAME.fullmatch(fn["name"]):
        raise ValueError("Invalid function name.")
    if not isinstance(fn.get("description", ""), str):
        raise ValueError("Expected a string description.")
    schema = fn.get("parameters", {"type": "object"})
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError("Expected object parameters.")
    if (schema.keys() - {"type", "properties", "required", "additionalProperties", "description"}
            or schema.get("additionalProperties", False) is not False):
        raise ValueError("Only closed, flat parameter schemas are supported.")
    fields = schema.get("properties", {})
    required = schema.get("required", [])
    if not isinstance(fields, dict) or len(fields) > 32:
        raise ValueError("Expected at most 32 parameters.")
    if (not isinstance(required, list)
            or any(not isinstance(k, str) or k not in fields for k in required)
            or len(set(required)) != len(required)):
        raise ValueError("Required parameters must be distinct names from properties.")
    for key, spec in fields.items():
        if not isinstance(key, str) or not NAME.fullmatch(key):
            raise ValueError("Invalid parameter name.")
        _check_field(key, spec)
    return fn["name"], fields, required


def _arguments(fields, required, args, from_text):
    if not isinstance(args, dict) or args.keys() - fields.keys():
        raise ValueError("Supply a JSON object using only declared arguments.")
    missing = [k for k in required if k not in args]
    if missing:
        raise ValueError("Please supply " + ", ".join(missing) + ".")
    result = {}
    for key, value in args.items():
        spec = fields[key]
        kind = spec["type"]
        if from_text and kind != "string":
            try:
                value = json.loads(value.lower() if kind == "boolean" else value)
            except ValueError:
                raise ValueError(f"Expected a {kind} for {key}.") from None
        if kind == "array" and not isinstance(value, list):
            raise ValueError(f"Expected an array for {key}.")
        item, items = (spec["items"], value) if kind == "array" else (spec, [value])
        for v in items:
            if not _check_type(v, item["type"]):
                raise ValueError(f"Expected {item['type']} values for {key}.")
            if "enum" in item and v not in item["enum"]:
                raise ValueError(f"Choose {key} from {item['enum']}.")
        result[key] = value
    return result


def _defaults(name, fields):
    if name in ("weather", "get_weather"):
        location = "city" if "city" in fields else "location"
        if location in fields:
            slot = "{" + location + "}"
            return ["weather", "what's the weather", "what is the weather",
                    "weather in " + slot, "what is the weather in " + slot,
                    "what's the weather in " + slot, "get the weather in " + slot]
    if name in ("calculator", "calculate") and "expression" in fields:
        return ["calculate {expression}", "compute {expression}"]
    if name in ("search", "web_search") and "query" in fields:
        return ["search for {query}", "look up {query}"]
    return []


def _match(pattern, fields, text):
    """Literal phrases with at most two named slots. No user-defined regex."""
    if not isinstance(pattern, str) or not 1 <= len(pattern) <= 256:
        raise ValueError("Expected a short phrase pattern.")
    parts = re.split(r"\{([^{}]+)\}", " ".join(pattern.split()))
    slots, literals = parts[1::2], parts[::2]
    if (not literals[0] or any("{" in s or "}" in s for s in literals)
            or len(slots) > 2 or len(set(slots)) != len(slots)
            or any(k not in fields for k in slots) or not all(literals[1:-1])):
        raise ValueError("Use a literal prefix and up to two distinct {parameter} slots.")
    match = re.fullmatch("(.+?)".join(map(re.escape, literals)), text, re.I)
    if match:
        return dict(zip(slots, match.groups()))


def _clarify(message):
    return {"answer": message, "source": "clarify-tool"}


def _select(text, tools):
    if not isinstance(tools, list) or len(tools) > 32:
        raise ValueError("Expected a list of at most 32 tools.")
    if not isinstance(text, str) or len(text) > 10000:
        raise ValueError("Expected text of at most 10000 characters.")
    explicit = text.strip().split(maxsplit=2)
    direct = explicit[:1] == ["/call"]
    phrase = " ".join(text.split()).rstrip("?!").strip()
    candidates = []
    unpatterned = []
    catalog = {}
    for tool in tools:
        name, fields, required = _schema(tool)
        if name in catalog:
            raise ValueError(f"Duplicate tool {name}.")
        catalog[name] = (fields, required)
        patterns = tool["patterns"] if "patterns" in tool else _defaults(name, fields)
        if not isinstance(patterns, list) or len(patterns) > 16:
            raise ValueError("Supply at most 16 phrase patterns per tool.")
        if not patterns and "patterns" not in tool:
            unpatterned.append(tool["function"])
        for pattern in patterns:
            args = _match(pattern, fields, "" if direct else phrase)
            if args is not None and (name, args) not in candidates:
                candidates.append((name, args))
    # Only phrase captures need conversion. JSON and inferred arguments are typed.
    from_text = bool(candidates)
    if direct:
        if len(explicit) < 2 or explicit[1] not in catalog:
            return _clarify("Please name one of the offered tools.")
        try:
            args = json.loads(explicit[2]) if len(explicit) == 3 else {}
        except ValueError:
            return _clarify("Supply arguments as a JSON object.")
        name = explicit[1]
    else:
        if not candidates:
            candidates = infer(phrase, unpatterned)
        if not candidates:
            return None
        if len(candidates) != 1:
            return _clarify("Several interpretations match. Use /call NAME with JSON arguments.")
        name, args = candidates[0]
    try:
        args = _arguments(*catalog[name], args, from_text=from_text)
    except ValueError as exc:
        return _clarify(str(exc))
    return {"name": name, "arguments": json.dumps(args, ensure_ascii=False, allow_nan=False)}


class ToolCalls:
    """Keep only the identity of the outstanding call, scoped to this session."""

    def __init__(self):
        self.pending = None

    def plan(self, text, tools):
        plan = _select(text, tools)
        if plan is None or "answer" in plan:
            return plan
        return self._issue(plan)

    def issue(self, tool, arguments):
        """Validate already typed calls without formatting them as user text."""
        name, fields, required = _schema(tool)
        args = _arguments(fields, required, arguments, from_text=False)
        return self._issue(dict(name=name, arguments=json.dumps(args, ensure_ascii=False, allow_nan=False)))

    def _issue(self, plan):
        if self.pending:
            raise ValueError("Return the pending tool result or reset the session.")
        call_id = "call_" + uuid4().hex
        self.pending = (call_id, plan["name"])
        return {"answer": None, "source": "tool_call", "tool_calls": [
            {"id": call_id, "type": "function", "function": plan}
        ]}

    def finish(self, request):
        if (not self.pending or request.get("role") != "tool"
                or request.get("tool_call_id") != self.pending[0]):
            raise ValueError("No matching pending tool call.")
        key = "error" if "error" in request else "content"
        if set(request) != {"role", "tool_call_id", key}:
            raise ValueError("Return exactly one of content or error.")
        value = request[key]
        answer = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False)
        call_id, name = self.pending
        self.pending = None
        return {"source": "tool_error" if key == "error" else "tool_result",
                "answer": answer, "tool_call_id": call_id, "name": name}
