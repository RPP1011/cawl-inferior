"""Read explicit literal examples from reports without executing any report code."""
import ast
from collections import defaultdict
import json
import re

from world_constraints import encode, equal, examples


def literal(node):
    if any(not isinstance(n,(ast.Constant,ast.List,ast.Dict,ast.UnaryOp,ast.USub,ast.UAdd,ast.Load))
           for n in ast.walk(node)):
        raise ValueError
    value = ast.literal_eval(node)
    if not equal(json.loads(encode(value)),value):
        raise ValueError
    return value


def assertion(line):
    if len(line) > 2048:
        return None
    line = line.strip().removeprefix(">>>").strip().strip("\x60")
    try:
        if line.startswith("assert "):
            statement, = ast.parse(line).body
            test = statement.test
            if not (isinstance(test,ast.Compare) and len(test.ops)==1 and isinstance(test.ops[0], ast.Eq)):
                return None
            call, expected = test.left, test.comparators[0]
        else:
            parts = re.split(r"\s*#\s*(?:expected(?: (?:output|result))?|should return)\s*:?\s+",
                             line,flags=re.I)
            if len(parts)!=2:
                return None
            call, expected = (ast.parse(s,mode="eval").body for s in parts)
        if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Name):
            return None
        keywords = {item.arg:literal(item.value) for item in call.keywords}
        if None in keywords or len(keywords)!=len(call.keywords):
            return None
        return call.func.id, dict(args=[literal(arg) for arg in call.args],
                                  kwargs=keywords, expect=literal(expected))
    except (ValueError, SyntaxError, TypeError, RecursionError, ArithmeticError):
        return None


def calls(text):
    grouped = defaultdict(dict)
    for line in text.splitlines():
        found = assertion(line)
        if found:
            name, case = found
            grouped[name][encode(case)] = case
    return {k:list(v.values()) for k,v in grouped.items()}


def eligible(groups):
    options = []
    for name,cases in groups.items():
        try:
            options.append((name,examples(cases)))
        except ValueError:
            continue
    return options[0] if len(options)==1 else None

