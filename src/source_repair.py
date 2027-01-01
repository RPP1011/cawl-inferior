"""Propose a single, source-grounded change without importing or running the target."""
import ast
from difflib import unified_diff
import re

from repository import rank
from source_world import Source, FUNCTION, RELATIONS, arguments, body_nodes
from world_data import Table


class Site:
    def __init__(self, world, source, scope):
        self.source, self.scope = source, scope
        self.fn = source.one(scope)
        self.state = world.stage(tables=source.tables(scope))
        self.proof = set()

    def find(self, relation, field, **conditions):
        plan = {"from":relation, "op":"select", "field":field,
                "where":[[k,"=",v] for k,v in dict(scope=self.scope, **conditions).items()]}
        result = self.state.compute(plan)
        self.proof.update(result["evidence"])
        return result["answer"] or []

    def proposal(self, rule, changes):
        """Use byte spans in descending order. Reparse and compile, never execute."""
        raw = self.source.raw
        limit = len(raw)+1
        rows = []
        for start, end, replacement in sorted(changes, reverse=True):
            if not 0 <= start <= end < limit or len(replacement) > 1024:
                return None
            rows.append(dict(rule=rule, scope=self.scope, line=raw.count(b"\n", 0, start)+1,
                             removed=raw[start:end].decode()[:240], inserted=replacement[:240]))
            raw = raw[:start] + replacement.encode() + raw[end:]
            limit = start
        changed = raw.decode()
        if changed == self.source.text:
            return None
        compile(changed, self.source.path, "exec", dont_inherit=True)
        patch = "".join(unified_diff(self.source.text.splitlines(True), changed.splitlines(True),
                                     "a/"+self.source.path, "b/"+self.source.path))
        if not patch.endswith("\n"):
            return None
        self.state.tables["repairs"] = Table.observe("repairs", rows, "proposal/"+self.source.path)
        return self.state, patch, dict(route=rule, path=self.source.path, scope=self.scope,
                                       evidence=sorted(self.proof), edits=len(rows))


def mentions(problem, name):
    return re.search(r"(?<!\w)" + re.escape(name) + r"s?\b", problem, re.I) is not None


def guard(world, source, problem):
    """Infer a guard for an explicitly named nonempty argument."""
    wanted = set(re.findall(r"\b(?:non[- ]?)?empty\s+[\x60'\"]?([A-Za-z_]\w*)", problem, re.I))
    if not wanted or "ValueError" not in problem:
        return
    for scope in source.scopes:
        fn = source.one(scope)
        if not isinstance(fn, FUNCTION):
            continue
        owner, _, name = scope.rpartition(".")
        target = owner.split(".")[-1] if name == "__init__" else name
        if not target or not mentions(problem, target):
            continue
        if not any(a.arg in wanted for a, _, _ in arguments(fn)):
            continue
        site = Site(world, source, scope)
        params = wanted.intersection(site.find("parameters","name"))
        if len(params) != 1:
            continue
        param, = params
        if not site.find("references","line",name=param):
            continue
        checks = site.find("conditions","test")
        if any(test in (f"not {param}",f"{param} == ''") for test in checks):
            continue
        body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
        if not body or fn.lineno == body[0].lineno:
            continue
        start = source.starts[body[0].lineno-1]
        indent = source.raw[start:source.span(body[0])[0]].decode()
        if indent.strip():
            continue
        message = f"'{param}' may not be empty."
        code = f"{indent}if not {param}:\n{indent}    raise ValueError({message!r})\n\n"
        yield site.proposal("nonempty_argument", [(start, start, code)])


RULES = [guard]


def propose(session, problem, files):
    if (not isinstance(problem, str) or not 1 <= len(problem) <= 100000 or
            not isinstance(files, dict) or not all(isinstance(k,str) and isinstance(v,str)
                                                for k,v in files.items())):
        raise ValueError("Expected an issue and Python source files.")
    rows = rank(problem, files)
    tables = {name:None for name in (*RELATIONS, "repairs")}
    tables["sources"] = Table.observe("sources", rows, "repository")
    world = session.world.stage(tables=tables)
    ranked = world.compute({"from":"sources","op":"select","field":"path"})["answer"][:5]
    options = {}
    for path in ranked:
        try:
            source = Source(path, files[path])
        except (ValueError, RecursionError):
            continue
        for rule in RULES:
            try:
                for result in rule(world, source, problem):
                    if result:
                        options[result[1]] = result
            except (SyntaxError, ValueError, RecursionError):
                continue
    if len(options) != 1:
        session.world = world
        return "", dict(ranked=ranked, route="ambiguous" if options else "no_supported_edit",
                        candidates=len(options))
    session.world, patch, trace = next(iter(options.values()))
    return patch, dict(ranked=ranked, **trace)
