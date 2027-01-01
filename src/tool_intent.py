"""Conservative English matching for functions without host-supplied phrases."""

import re

from reason import bag


GENERIC = bag("please calculate compute determine return retrieve provide information data "
              "function method lookup check show tell given value number list math api")
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?(?!\w)")
QUOTED = re.compile(r"""(?<!\w)(["'])(.+?)\1(?!\w)""")


def _words(text):
    return bag(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)) - GENERIC


def _score(query, fn):
    name = _words(fn["name"])
    description = _words(fn.get("description", ""))
    shared = len(name & query)
    detail = len(description & query)
    if not shared and detail < 2:
        return 0
    return 3 * shared + detail + shared / max(1, len(name))


def _number(s):
    return float(s) if "." in s or "e" in s.lower() else int(s)


def _numbers(text, keys):
    """Bind labeled numbers first. Use order only if the remaining counts agree."""
    if not keys:
        return {}
    values = {}
    remaining = []
    start = 0
    for match in NUMBER.finditer(text):
        value = _number(match[0])
        prefix = text[start:match.start()].strip()
        start = match.end()
        labels = [k for k in keys if re.search(
            r"\b" + re.escape(k.replace("_", " ")) + r"\s*(?:of|is|=|:|to)?$", prefix, re.I)]
        if len(labels) > 1 or (labels and labels[0] in values):
            return {}
        if labels:
            values[labels[0]] = value
        else:
            remaining.append(value)
    unbound = [k for k in keys if k not in values]
    if len(remaining) == len(unbound):
        values.update(zip(unbound, remaining))
    return values


def _extract(text, fields, required):
    values = {}
    for key, spec in fields.items():
        if spec["type"] == "string" and "enum" in spec:
            found = [s for s in spec["enum"] if s and re.search(
                r"(?<!\w)" + re.escape(s) + r"(?!\w)", text, re.I)]
            if len(found) == 1:
                values[key] = found[0]

    quoted = [m[2] for m in QUOTED.finditer(text)]
    plain = QUOTED.sub(" ", text)
    numeric = [k for k in required if fields[k]["type"] in ("integer", "number")]
    values.update(_numbers(plain, numeric))
    strings = [k for k in required if fields[k]["type"] == "string" and k not in values]
    if quoted and len(quoted) == len(strings):
        values.update(zip(strings, quoted))
    elif len(strings) == 1 and not quoted:
        # Prefer a proper name or an explicit field label, e.g. "in Buenos Aires".
        label = re.escape(strings[0].replace("_", " "))
        named = re.search(r"\b" + label + r"\s*(?:=|:|is\b|of\b)\s*([^,;?!.]+)", text, re.I)
        places = re.findall(r"\b(?:in|of|for|from|at|to|about|on) ([A-Z][\w'-]*(?: [A-Z][\w'-]*)*)", text)
        if named:
            values[strings[0]] = named[1].strip()
        elif len(places) == 1:
            values[strings[0]] = places[0]

    arrays = [k for k in required if fields[k]["type"] == "array"]
    if len(arrays) == 1:
        key = arrays[0]
        item = fields[key]["items"]
        if item["type"] in ("number", "integer") and not numeric:
            numbers = [_number(m[0]) for m in NUMBER.finditer(plain)]
            if numbers:
                values[key] = numbers
        elif item["type"] == "string" and quoted and not strings:
            values[key] = quoted
    return values


def infer(text, functions):
    """Return equally ranked candidates so the caller can decline a tie."""
    if not functions or re.search(r"\b(?:don['’]t|do not|never)\b", text, re.I):
        return []
    query = _words(text)
    scored = [(_score(query, fn), fn) for fn in functions]
    best = max(score for score, fn in scored)
    if not best:
        return []
    candidates = []
    for score, fn in scored:
        if score == best:
            schema = fn.get("parameters", {})
            args = _extract(text, schema.get("properties", {}), schema.get("required", []))
            candidates.append((fn["name"], args))
    return candidates
