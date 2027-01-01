"""Propose a single, source-grounded change without importing or running the target."""
import ast
from difflib import unified_diff
import re

from repository import rank
from source_world import Source, FUNCTION, RELATIONS, arguments, body_nodes
from world_data import REPAIR, Table


class Site:
    def __init__(self, world, source, scope):
        self.source, self.scope = source, scope
        self.fn = source.one(scope)
        self.state = world.stage(tables=source.tables(scope))
        self.proof = set()
        self.queries = []

    def find(self, relation, field, **conditions):
        plan = {"from":relation, "op":"select", "field":field,
                "where":[[k,"=",v] for k,v in dict(scope=self.scope, **conditions).items()]}
        result = self.state.compute(plan)
        self.proof.update(result["evidence"])
        graph = result["graph"]
        locations = next((node["matched"] for node in graph if "matched" in node), [])
        self.queries.append(dict(plan=plan, status=result["status"], scanned=graph[0]["observed"],
                                 matches=[dict(at=at, value=value) for at, value in
                                          zip(locations, result["answer"] or [])]))
        return result["answer"] or []

    def proposal(self, rule, changes, *, scopes=None, **bindings):
        """Use byte spans in descending order. Reparse and compile, never execute."""
        raw = self.source.raw
        limit = len(raw)+1
        rows = []
        for start, end, replacement in sorted(changes, reverse=True):
            if not 0 <= start <= end < limit or len(replacement) > 1024:
                return None
            scope = (scopes or {}).get(start, self.scope)
            rows.append(dict(rule=rule, scope=scope, line=raw.count(b"\n", 0, start)+1,
                             column=start-raw.rfind(b"\n", 0, start)-1, start=start, end=end,
                             removed=raw[start:end].decode()[:240], inserted=replacement[:240]))
            raw = raw[:start] + replacement.encode() + raw[end:]
            limit = start
        changed = raw.decode()
        if changed == self.source.text:
            return None
        compile(changed, self.source.path, "exec", dont_inherit=True)
        lines = unified_diff(self.source.text.splitlines(True), changed.splitlines(True),
                             "a/"+self.source.path, "b/"+self.source.path)
        patch = "".join(line if line.endswith("\n") else line+"\n\\ No newline at end of file\n"
                        for line in lines)
        if not patch:
            return None
        self.state.tables["repairs"] = Table.observe("repairs", rows, "proposal/"+self.source.path)
        return self.state, patch, dict(route=rule, path=self.source.path, scope=self.scope,
                                       evidence=sorted(self.proof), edits=len(rows), changes=rows,
                                       queries=list(self.queries), bindings=bindings)


def mentions(problem, name):
    return re.search(r"(?<!\w)" + re.escape(name) + r"s?\b", problem, re.I) is not None


def guard(world, source, problem):
    """Infer a guard for an explicitly named nonempty argument."""
    cues = list(re.finditer(r"\b(?:non[- ]?)?empty\s+[\x60'\"]?([A-Za-z_]\w*)", problem, re.I))
    wanted = {match[1] for match in cues}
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
        yield site.proposal("nonempty_argument", [(start, start, code)], target=target, argument=param,
                            cue=next(m[0] for m in cues if m[1] == param), exception="ValueError")


def propose(session, problem, files, *, discover=False, causal=False):
    if (not isinstance(problem, str) or not 1 <= len(problem) <= 100000 or
            not isinstance(files, dict) or not all(isinstance(k,str) and isinstance(v,str)
                                                for k,v in files.items())):
        raise ValueError("Expected an issue and Python source files.")
    rows = rank(problem, files)
    tables = {name:None for name in (*RELATIONS,*REPAIR,"repairs","causal_sites","causal_checks")}
    if discover:
        from raw_source import rerank
        rows,observations,discovery=rerank(problem,files,rows)
        tables.update(observations)
    tables["sources"] = Table.observe("sources", rows, "repository")
    world = session.world.stage(tables=tables)
    if discover:
        world.raw_batch=None
    ranked = world.compute({"from":"sources","op":"select","field":"path"})["answer"][:5]
    options = {}
    parsed = {}
    counts = {rule.__name__:dict(files=0, proposals=0, errors=0) for rule in RULES}
    log = dict(ranked=ranked, ranking=rows[:5], rules=counts, skipped=[])
    if discover:
        log["discovery"]=discovery
    for path in ranked:
        try:
            source = Source(path, files[path])
        except (ValueError, RecursionError):
            log["skipped"].append(path)
            continue
        if causal:
            parsed[path]=source
        for rule in RULES:
            count = counts[rule.__name__]
            count["files"] += 1
            try:
                for result in rule(world, source, problem):
                    if result:
                        count["proposals"] += 1
                        options[result[1]] = result
            except (SyntaxError, ValueError, RecursionError):
                count["errors"] += 1
                continue
    log["candidates"] = len(options)
    if causal:
        from repair_decision import decide
        return decide(session,world,parsed,problem,log,options)
    if len(options) != 1:
        session.world = world
        return "", dict(log, route="ambiguous" if options else "no_supported_edit")
    session.world, patch, trace = next(iter(options.values()))
    return patch, dict(log, **trace)


def forward(world, source, problem):
    """Make an inherited optional argument available through a narrower wrapper."""
    keys = set(re.findall(r"""unexpected keyword argument ['`"](\w+)""", problem))
    if len(keys) != 1:
        return
    key, = keys
    for scope in source.scopes:
        fn = source.one(scope)
        owner, _, method = scope.rpartition(".")
        cls = source.one(owner)
        if not isinstance(fn, FUNCTION) or not isinstance(cls, ast.ClassDef) or not mentions(problem, cls.name):
            continue
        if fn.args.kwarg or fn.args.vararg or not fn.args.args:
            continue
        site = Site(world, source, scope)
        if key in site.find("parameters", "name"):
            continue
        parents = []
        for base in cls.bases:
            if not isinstance(base, ast.Name):
                continue
            parent = source.one(base.id+"."+method)
            if isinstance(parent, FUNCTION):
                parents.extend((base.id, default) for arg, default, mode in arguments(parent)
                               if arg.arg == key and mode in ("ordinary","keyword")
                               and isinstance(default, ast.Constant))
        if len(parents) != 1:
            continue
        base, default = parents[0]
        parent_site = Site(world, source, base+"."+method)
        if not parent_site.find("parameters", "line", name=key, required=False):
            continue
        site.proof.update(parent_site.proof)
        site.queries.extend(parent_site.queries)
        calls = [n for n in body_nodes(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == method and isinstance(n.func.value, ast.Call)
                 and isinstance(n.func.value.func, ast.Name) and n.func.value.func.id == "super"
                 and all(k.arg and k.arg != key for k in n.keywords) and not n.args]
        if len(calls) != 1 or not site.find("calls","line",callee=ast.unparse(calls[0].func)):
            continue
        call, = calls
        params = [n for n in (*fn.args.args, *fn.args.kwonlyargs, *fn.args.defaults,
                             *fn.args.kw_defaults) if n is not None]
        a = max(source.span(p)[1] for p in params)
        b = source.span(call.keywords[-1])[1] if call.keywords else source.span(call)[1]-1
        yield site.proposal("forward_keyword", [(a,a,f", {key}={ast.unparse(default)}"),
                                               (b,b,(", " if call.keywords else "")+f"{key}={key}")],
                            parent=base, keyword=key, default=ast.unparse(default))


def copy_branch(node):
    if not (isinstance(node, ast.If) and len(node.orelse) == 2 and isinstance(node.test, ast.Call)
            and len(node.test.args) == 2 and isinstance(node.test.args[0], ast.Name)):
        return
    allocate, fill = node.orelse
    if not (isinstance(allocate, ast.Assign) and isinstance(allocate.value, ast.Call)
            and isinstance(fill, ast.Assign) and len(fill.targets) == 1
            and isinstance(fill.targets[0], ast.Subscript)
            and isinstance(fill.targets[0].slice, ast.Tuple)
            and ast.unparse(fill.targets[0].value) == ast.unparse(allocate.targets[0])):
        return
    operand = node.test.args[0].id
    if not any(isinstance(n, ast.Name) and n.id == operand for n in ast.walk(fill.targets[0].slice)):
        return
    signature = (ast.unparse(node.test.func), ast.unparse(node.test.args[1]), ast.unparse(allocate.value.func))
    return signature, operand, fill


def mirror(world, source, problem):
    """Detect paired array operations where a constant destroys the second operand."""
    cue = re.search(r"\b(?:matrix|matrices|nested|subarray|arrays?)\b", problem, re.I)
    if not cue:
        return
    for scope in source.scopes:
        fn = source.one(scope)
        if not isinstance(fn, FUNCTION):
            continue
        for a, b in zip(fn.body, fn.body[1:]):
            first, second = copy_branch(a), copy_branch(b)
            if not first or not second or first[0] != second[0] or first[1] == second[1]:
                continue
            for good, bad in ((first,second),(second,first)):
                value = bad[2].value
                if not (isinstance(value, ast.Constant) and type(value.value) in (int,float)
                        and isinstance(good[2].value, ast.Name) and good[2].value.id == good[1]):
                    continue
                site = Site(world, source, scope)
                if not {good[1],bad[1]} <= set(site.find("parameters", "name")):
                    continue
                if bad[2].lineno not in site.find("assignments", "line", expression="Constant"):
                    continue
                yield site.proposal("mirror_operand", [(*source.span(value), bad[1])],
                                    copied=good[1], copied_line=good[2].lineno,
                                    missing=bad[1], constant=ast.unparse(value), cue=cue[0])


def preserve_alias(world, source, problem):
    """Preserve aliases in an in-place operation while leaving fresh initialization alone."""
    cue = re.search(r"same (?:list|object)|alias|replaced rather than|in[- ]place", problem, re.I)
    if not cue:
        return
    for scope in source.scopes:
        fn = source.one(scope)
        if not isinstance(fn, ast.FunctionDef) or fn.name not in ("clear","reset") or not mentions(problem, fn.name):
            continue
        for expr in fn.body:
            if not isinstance(expr, ast.Expr) or not isinstance(expr.value, ast.Call):
                continue
            call = expr.value
            if (not isinstance(call.func, ast.Attribute) or call.args or call.keywords
                    or call.func.attr not in ("reset","clear") or call.func.attr == fn.name):
                continue
            site = Site(world, source, scope)
            if not site.find("calls","line",callee=ast.unparse(call.func)):
                continue
            for other in source.scopes:
                owner, _, name = other.rpartition(".")
                target = source.one(other)
                if (not owner or name != call.func.attr or not isinstance(target, ast.FunctionDef)
                        or owner+"."+fn.name in source.scopes or target.decorator_list
                        or len(list(arguments(target))) != 1):
                    continue
                resets = [n for n in target.body if isinstance(n,ast.Assign) and len(n.targets)==1
                          and isinstance(n.targets[0],ast.Attribute) and mentions(problem,n.targets[0].attr)
                          and isinstance(n.value,ast.List) and not n.value.elts]
                if len(resets) != 1:
                    continue
                reset, = resets
                target_site = Site(world,source,other)
                if not target_site.find("assignments","line",target=ast.unparse(reset.targets[0]),value="[]"):
                    continue
                target_site.proof.update(site.proof)
                target_site.queries = site.queries + target_site.queries
                a,b = source.span(target)
                u,v = source.span(reset)
                header = source.raw[a:u].replace(b"def "+name.encode()+b"(",b"def "+fn.name.encode()+b"(",1)
                if header == source.raw[a:u]:
                    continue
                new = ("\n\n"+" "*target.col_offset+header.decode()
                       +ast.unparse(reset.targets[0])+".clear()"+source.raw[v:b].decode())
                end = source.span(call.func)[1]
                start = end-len(name)
                yield target_site.proposal("preserve_alias", [(b,b,new),(start,end,fn.name)],
                                           scopes={start:scope}, caller=scope, cue=cue[0],
                                           target=ast.unparse(reset.targets[0]))


LITERAL = r"""(?:True|False|None|-?\d+(?:\.\d+)?|'[\w.-]{0,40}'|"[\w.-]{0,40}")"""
DEFAULT = re.compile(
    r"(?:change |set )?(?:the )?default (?:value )?(?:of |for )?[`']?(\w+)[`']?\s*"
    r"(?:(?:should (?:be|change)|is|to)\s+)?(?:from [`]?("+LITERAL+r")[`]?\s+)?"
    r"(?:to )?[`]?("+LITERAL+r")[`]?(?!\w)", re.I)


def update_default(world, source, problem):
    """Use explicit literal defaults only, checking the old value if specified."""
    specs = set(DEFAULT.findall(problem))
    if len(specs) != 1:
        return
    name, before, after = specs.pop()
    new = ast.literal_eval(after)
    for scope in source.scopes:
        fn = source.one(scope)
        if not isinstance(fn, FUNCTION):
            continue
        for arg, default, _ in arguments(fn):
            if arg.arg != name or not isinstance(default, ast.Constant) or repr(default.value)==repr(new):
                continue
            if before and repr(default.value)!=repr(ast.literal_eval(before)):
                continue
            site = Site(world,source,scope)
            if site.find("parameters","line",name=name,required=False):
                yield site.proposal("literal_default", [(*source.span(default),repr(new))], argument=name)


def suggested(world, source, problem):
    """Ground one suggested before/after line in an existing function. Report separately."""
    pairs = re.findall(r"^-(?!-)(.+)\n\+(?!\+)(.+)$", problem.replace("\r\n","\n"), re.M)
    if len(pairs) != 1:
        return
    old,new = (s.strip() for s in pairs[0])
    if not old or old==new or len(new)>400 or ";" in new or "#" in new:
        return
    lines = source.text.splitlines()
    hits = [i for i,line in enumerate(lines,1) if line.strip()==old]
    if len(hits)!=1:
        return
    line, = hits
    eligible = [(n.lineno,key,n) for key in source.scopes if isinstance(n:=source.one(key), FUNCTION)
                and n.lineno<=line<=n.end_lineno]
    if not eligible:
        return
    _,scope,fn = max(eligible)
    site = Site(world,source,scope)
    facts = set()
    for relation in ("references","parameters","calls","conditions","assignments"):
        facts.update(site.find(relation,"line"))
    if line not in facts:
        return
    start = source.starts[line-1]+len(lines[line-1])-len(lines[line-1].lstrip())
    end = start+len(old.encode())
    if source.raw[start:end]!=old.encode():
        return
    changed = Source(source.path, (source.raw[:start]+new.encode()+source.raw[end:]).decode())
    other = changed.one(scope)
    if not isinstance(other, FUNCTION):
        return

    def effects(node):
        # Do not add calls, imports, control transfers or new dunder lookups from a prompt.
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                yield "call", ast.unparse(n.func)
            if isinstance(n,(ast.Import,ast.ImportFrom,ast.Raise,ast.Delete,ast.Global,ast.Nonlocal)):
                yield "statement",ast.unparse(n)
            if isinstance(n,ast.Attribute) and n.attr.startswith("__"):
                yield "attr",n.attr
            if isinstance(n, (ast.Return,ast.Break,ast.Continue,ast.Yield)):
                yield "exit",type(n).__name__
    if list(effects(source.tree)) != list(effects(changed.tree)) or ast.dump(fn)==ast.dump(other):
        return
    yield site.proposal("issue_suggestion", [(start,end,new)], provided_by_issue=True)


def behavior(world, source, problem):
    from source_behavior import infer
    yield from infer(world, source, problem, Site)


RULES = [guard, forward, mirror, preserve_alias, update_default, suggested, behavior]
