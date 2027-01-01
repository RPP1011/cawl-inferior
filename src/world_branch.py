"""A bounded Python edit grammar. No expected values or issue prose enter this module."""
import ast
from copy import copy
from dataclasses import dataclass
from itertools import islice

from source_world import body_nodes


@dataclass(frozen=True)
class Branch:
    rule: str
    shape: str
    cost: int
    changes: tuple

    def apply(self, source):
        raw = source.raw
        for start, end, text in sorted(self.changes, reverse=True):
            raw = raw[:start]+text.encode()+raw[end:]
        return raw.decode()


COMPARISONS = (ast.Lt, ast.LtE, ast.Eq, ast.NotEq, ast.GtE, ast.Gt)
NUMERIC = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Div, ast.Mod)
PAIRS = {"min":"max", "max":"min", "all":"any", "any":"all"}


def variants(node, variables):
    """Yield single-node operator, boundary and data-flow perturbations."""
    render = ast.unparse
    if isinstance(node, ast.Compare):
        for i, old in enumerate(node.ops):
            for kind in COMPARISONS:
                if isinstance(old, COMPARISONS) and not isinstance(old, kind):
                    changed = copy(node)
                    changed.ops = node.ops.copy()
                    changed.ops[i] = kind()
                    yield f"{type(old).__name__}_to_{kind.__name__}", 1, render(changed)
    if isinstance(node, (ast.BoolOp, ast.BinOp, ast.AugAssign)):
        for kind in ((ast.Or, ast.And) if isinstance(node, ast.BoolOp) else NUMERIC):
            if not isinstance(node.op, kind):
                changed = copy(node)
                changed.op = kind()
                yield f"{type(node.op).__name__}_to_{kind.__name__}", 1, render(changed)
        if isinstance(node, ast.BinOp):
            changed = copy(node)
            changed.left, changed.right = node.right, node.left
            yield "reverse_operands", 2, render(changed)
            yield "left_operand", 2, render(node.left)
            yield "right_operand", 2, render(node.right)
    if isinstance(node, ast.Constant) and type(node.value) in (int, bool):
        if type(node.value) is bool:
            yield "invert_boolean", 1, str(not node.value)
        else:
            for delta in (-1,1):
                yield "decrement" if delta < 0 else "increment", 1, str(node.value+delta)
    if isinstance(node, ast.UnaryOp):
        yield "drop_unary", 1, render(node.operand)
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        if node.id in PAIRS:
            yield "dual_reduction", 1, PAIRS[node.id]
        if node.id in variables:
            for name in variables:
                if name != node.id:
                    yield "substitute_binding", 2, name
            yield "predecessor", 3, node.id+" - 1"
            yield "successor", 3, node.id+" + 1"
    if isinstance(node, ast.Call):
        if len(node.args) == 2 and not node.keywords:
            changed = copy(node)
            changed.args = node.args[::-1]
            yield "swap_arguments", 1, render(changed)
        if len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred):
            yield "drop_call", 2, render(node.args[0])
    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
        if isinstance(node.slice, ast.Slice):
            changed = copy(node)
            changed.slice = ast.Slice(node.slice.upper, node.slice.lower, node.slice.step)
            yield "swap_bounds", 1, render(changed)
        else:
            current = render(node.slice)
            for op in ("-", "+"):
                yield "index_"+("down" if op == "-" else "up"), 2, (
                    f"({render(node.value)})[({current}) {op} 1]")


def candidates(site, observations, failed_lines):
    source, fn = site.source, site.fn
    parameters = site.find("parameters", "name")
    reads = set(site.find("references", "name"))
    mutated = set(site.find("flows", "source", kind="mutate"))
    returns = set(site.find("flows", "line", kind="return"))
    variables = list(dict.fromkeys(parameters + [
        n.id for n in body_nodes(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]))[:16]
    before = [r["before"] for r in observations if "before" in r]
    mutable = [p for p in parameters if any(type(row.get(p)) in (list,dict) for row in before)]
    bounds = [p for p in parameters if any(type(r.get(p)) is int for r in before)
              and all(r.get(p) is None or type(r[p]) is int for r in before)]
    # Rebind a mutating input once, before any alias is created.
    copies = []
    head = fn.body[0]
    if ast.get_docstring(fn, clean=False) is not None and len(fn.body)>1:
        head = fn.body[1]
    offset = source.span(head)[0]
    indent = source.raw[source.starts[head.lineno-1]:offset].decode()
    if not indent.strip():
        for key in mutable:
            if key in mutated or any(key in r.get("aliases", []) for r in observations):
                change = (offset, offset, f"{key} = {key}.copy()\n{indent}")
                copies.append(change)
                yield Branch("copy_input", "mutable_argument", 1, (change,))

    for node in body_nodes(fn):
        if getattr(node,"lineno",None) not in failed_lines:
            continue
        if isinstance(node, ast.Return) and node.value and node.lineno in returns:
            expr = ast.unparse(node.value)
            if any(isinstance(r.get("value"), (list,str)) for r in observations):
                for key in bounds:
                    if expr == key:
                        continue
                    shape = "sequence_with_"+("read" if key in reads else "unused")+"_integer"
                    for rule, index in [("prefix", ":"+key), ("suffix", key+":")]:
                        value = expr if isinstance(node.value, ast.Name) else "("+expr+")"
                        change = (*source.span(node.value), f"{value}[{index}]")
                        yield Branch(rule, shape, 1, (change,))
                        for prelude in copies:
                            yield Branch("copy_then_"+rule, shape, 2, (prelude,change))
        if isinstance(node, (ast.If,ast.While,ast.IfExp)):
            test = node.test
            yield Branch("negate_condition", type(test).__name__, 2,
                         ((*source.span(test), f"not ({ast.unparse(test)})"),))
        for rule, cost, text in variants(node, variables):
            if isinstance(node, ast.expr) and not (text.isidentifier() or text.isnumeric()):
                text = "("+text+")"
            yield Branch(rule, type(node).__name__, cost, ((*source.span(node),text),))


def distinct(site, observations, failed_lines):
    """Canonicalize syntax so two equivalent edits cannot create an artificial tie."""
    seen = {ast.dump(site.source.tree)}
    for branch in islice(candidates(site, observations, failed_lines), 512):
        if any(len(change[2]) > 512 for change in branch.changes):
            continue
        try:
            changed = branch.apply(site.source)
            tree = ast.parse(changed)
            key = ast.dump(tree)
            if key not in seen:
                compile(tree, site.source.path, "exec", dont_inherit=True)
                seen.add(key)
                yield branch
        except (SyntaxError, ValueError, RecursionError):
            continue

