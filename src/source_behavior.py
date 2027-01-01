"""Bind issue evidence to a static constraint, then search for a single discharging edit."""
import ast
import re

from source_constraints import EXCEPTIONS, COMPARISONS
from source_world import Source, FUNCTION


def cues(text):
    """Generic Python protocol errors and requested invariants, independent of repository names."""
    patterns = {
        "input": r"\b(?:in[- ]place|mutat\w*|modif\w*|side[- ]effect\w*|unchanged|overwrit\w*)\b",
        "comparison": r"__eq__|__ne__|NotImplemented\b|compar\w*|equal\w*|==|!=",
        "string": r"__(?:str|repr)__ returned non-string|returned non-string|must return (?:a )?str",
        "hash": r"unhashable type|no longer hashable|should be hashable",
        "forward": r"ignor\w*|pass(?:ed|ing)? (?:on|through|to)|not (?:used|respected|honou?red)|"
                   r"has no effect|does(?:n.t| not) work|propagat\w*|forward\w*|missing .*argument",
    }
    found = {kind:m[0] for kind, pattern in patterns.items() if (m:=re.search(pattern,text,re.I))}
    false_value = re.search(r"\b(?:0|zero|empty|blank|fals[ey]|falsey|truth value|ambiguous)\b|''|\"\"",text,re.I)
    if false_value and (re.search(r"\bNone\b|truth value|fals[e]?y|non[- ]?null",text) or
                        re.search(r"\b(?:zero|empty (?:string|list)|set to 0)\b",text,re.I)):
        found["presence"] = false_value[0]
    errors = re.findall(r"\b([A-Za-z]+Error)\s*:",text)
    if errors and errors[-1] in EXCEPTIONS:
        found["fallback"] = errors[-1]
    return found


def frames(path, issue):
    hits = re.findall(r"""File\s+["']([^"'\n]+)["'],\s+line (\d{1,7}),\s+in\s+(\w+)""",issue)
    return [(int(line),name) for file,line,name in hits
            if file.replace("\\","/").endswith(path) or file.split("/")[-1]==path.split("/")[-1]]


def insert_before(source, node, lines):
    start = source.starts[node.lineno-1]
    indent = source.raw[start:source.span(node)[0]].decode()
    if not indent or indent.strip():
        return
    return start, start, "".join(indent+line+"\n" for line in lines)


def edit(site, fact, cue, names, lines):
    kind, name = fact["kind"], fact["subject"]
    fn, source = site.fn, site.source
    a,b = fact["start"],fact["stop"]
    original = source.raw[a:b].decode()
    if kind=="hash":
        parent = fact["expected"].split(".")[0]
        if name not in names or parent not in site.find("inheritance","ancestor"):
            return
        return insert_before(source, source.one(name+".__eq__"), ["__hash__ = "+fact["expected"],""])
    if kind=="fallback":
        # Require a traceback frame in the protected body.
        if cue in original or not any(fact["first"]<=line<=fact["last"] for line in lines):
            return
        old = original.strip("()").rstrip(", ")
        if not all(part.strip() in EXCEPTIONS for part in old.split(",")):
            return
        return a,b,"("+old+", "+cue+")"
    if kind=="string":
        if name in {"__str__","__repr__"} and original==fact["observed"]:
            return a,b,fact["expected"]
        return
    if kind=="comparison":
        if fact["owner"] not in names or not re.search(
                r"NotImplemented\b|AttributeError\b|different type|unrelated|another type|other types?|"
                r"non[- ]\w+|incompatible|isinstance|__eq__|__ne__", site.issue, re.I):
            return
        if original in ("True","False"):
            return a,b,"NotImplemented"
        if name not in site.find("parameters","name"):
            return
        owner = fact["owner"].split(".")[-1]
        first = fn.body[int(ast.get_docstring(fn) is not None)]
        return insert_before(source, first, [f"if not isinstance({name}, {owner}):","    return NotImplemented"])
    if name not in names:
        return
    if kind=="presence":
        if original != fact["observed"] or "…" in fact["expected"]:
            return
        if name in site.find("parameters","name",name=name,required=False):
            return a,b,fact["expected"]
    if kind=="forward":
        if name not in site.find("parameters","name") or name in site.find("references","name"):
            return
        if original.endswith(")") and "#" not in original:
            prefix = original[:-1].rstrip()
            comma = "" if prefix.endswith("(") else (" " if prefix.endswith(",") else ", ")
            return a+len(prefix.encode()), b-1, comma+fact["expected"]
    if kind=="input":
        if fact["identity"] not in site.find("identities","identity",name=name,kind="input"):
            return
        if not site.find("flows","line",kind="mutate",identity=fact["identity"]):
            return
        if re.search(r"\b(?:should|must|want to) (?:mutate|modify|change|update)\b", site.issue,re.I):
            return
        first = fn.body[int(ast.get_docstring(fn) is not None)]
        return insert_before(source, first,[f"{name} = {name}.copy()"])


def verify(site, change, kind, name, cue):
    """Reject a patch if re-analysis still finds the same obligation."""
    a,b,replacement = change
    src = site.source
    changed = Source(src.path, (src.raw[:a]+replacement.encode()+src.raw[b:]).decode())
    table = changed.tables(site.scope)["constraints"]
    for row in table.rows:
        if row["scope"]!=site.scope or row["kind"]!=kind:
            continue
        if kind=="fallback":
            if cue in row["observed"]:
                return True
        elif row["subject"]==name:
            return False
    return kind!="fallback"


def infer(world, source, problem, site_type):
    triggers = cues(problem)
    if not triggers:
        return
    names = set(re.findall(r"\b[a-zA-Z_]\w*\b",problem))
    frames_here = frames(source.path,problem)
    for scope in source.scopes:
        fn = source.one(scope)
        if not isinstance(fn, FUNCTION + (ast.ClassDef,)):
            continue
        lines = [line for line,name in frames_here if name==fn.name and fn.lineno<=line<=fn.end_lineno]
        owner = scope.rpartition(".")[0]
        named = fn.name in names or owner in names
        if not (named or lines):
            continue
        if isinstance(fn, ast.ClassDef):
            if "hash" not in triggers or scope not in names:
                continue
        elif not lines and fn.name not in names and fn.name not in COMPARISONS|{"__str__","__repr__","__init__"}:
            continue
        try:
            site = site_type(world,source,scope)
        except (ValueError,RecursionError):
            continue
        site.issue = problem
        rows = site.state.tables["constraints"].rows
        for fact in rows:
            kind, subject = fact["kind"],fact["subject"]
            if kind not in triggers or fact["scope"]!=scope:
                continue
            cue = triggers[kind]
            if fact["start"] not in site.find("constraints","start",kind=kind,subject=subject):
                continue
            change = edit(site, fact, cue, names, lines)
            if change and verify(site, change, kind, subject, cue):
                yield site.proposal("constraint_"+kind,[change],subject=subject,cue=cue,
                                    observed=fact["observed"],expected=fact["expected"] if kind!="fallback"
                                    else "handle "+cue, rechecked=True)
