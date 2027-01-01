"""Read-only Python source localization and a conservative one-edit proposal rule."""
import ast
from collections import Counter
from difflib import unified_diff
from keyword import iskeyword
from math import log
from pathlib import PurePosixPath
import re

from world_data import Table

TOKEN = re.compile(r"\b[A-Za-z_]\w{2,63}\b")
DEFINITION = re.compile(r"^\s*(?:class|(?:async\s+)?def)\s+(\w+)", re.M)
REPLACE = re.compile(r"\b(?:replace|change|rename)\s+`([a-z_]\w{0,63})`\s+"
                     r"(?:with|to)\s+`([a-z_]\w{0,63})`", re.I)


def admissible(path, *, suffix=".py"):
    p = PurePosixPath(path)
    return (not p.is_absolute() and p.suffix == suffix and len(path) <= 400
            and re.fullmatch(r"[\w./-]+", path) and str(p) == path
            and not any(x.startswith(".") or x in {"tests", "test", "testing"} for x in p.parts)
            and not p.name.startswith("test_") and not p.name.endswith("_test"+suffix))


def rank(problem, files):
    """Prefer explicit paths and symbol definitions. Downweight common identifiers."""
    terms = Counter(t.lower() for t in TOKEN.findall(problem))
    words = set(terms)
    sources, frequency = [], Counter()
    for name, text in files.items():
        if not admissible(name):
            continue
        names = words.intersection(t.lower() for t in TOKEN.findall(text))
        definitions = words.intersection(t.lower() for t in DEFINITION.findall(text))
        path = words.intersection(t.lower() for t in TOKEN.findall(name[:-3]))
        frequency.update(names | path)
        sources.append((name, names, definitions, path))
    weights = {t: log((len(sources)+1)/(n+.5)) * (1+log(terms[t])) for t,n in frequency.items()}
    scored = []
    for name, names, definitions, path in sources:
        hits = (names | path) & weights.keys()
        explicit = int(name in problem)
        score = 1000*explicit + sum(weights[t]*(1 + 5*(t in definitions) + 3*(t in path))
                                   for t in sorted(hits))
        if score > 0:
            matched = sorted(hits, key=lambda t: (-weights[t], t))[:5]
            scored.append(dict(path=name, score=round(score, 6), symbols=len(definitions),
                               terms=" ".join(matched), explicit=bool(explicit)))
    return sorted(scored, key=lambda row: (-row["score"], row["path"]))[:20]


def edit(text, problem):
    """Only accept an explicit substitution with one unambiguous identifier occurrence."""
    import io
    import tokenize
    pairs = set(REPLACE.findall(problem))
    if len(pairs) != 1:
        return None
    (old, new), = pairs
    if old == new or iskeyword(new):
        return None
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        targets = [t for t in tokens if t.type == tokenize.NAME and t.string == old]
        if len(targets) != 1:
            return None
        target, = targets
        line, start = target.start
        lines = text.splitlines(keepends=True)
        source = lines[line-1]
        lines[line-1] = source[:start] + new + source[target.end[1]:]
        changed = "".join(lines)
        ast.parse(changed)
        return changed
    except (SyntaxError, tokenize.TokenError, ValueError, RecursionError):
        return None


def propose(session, problem, files):
    """Host supplies a snapshot, with no test outcomes or solution files."""
    rows = rank(problem, files)
    session.world = session.world.stage(tables={"sources":Table.observe("sources", rows, "repository")})
    if not rows:
        return "", {"ranked":[], "route":"no_matches"}
    best = session.world.compute({"from":"sources", "op":"max", "field":"score"})
    leaders = session.world.compute({"from":"sources", "op":"select", "field":"path",
                                     "where":[["score","=",best["answer"]]]})["answer"]
    evidence = {"ranked":[r["path"] for r in rows[:5]], "leaders":len(leaders)}
    if len(leaders) != 1:
        return "", dict(evidence, route="ambiguous_file")
    name, = leaders
    text = files[name]
    changed = edit(text, problem)
    if changed is None:
        return "", dict(evidence, route="no_supported_edit")
    patch = "".join(unified_diff(text.splitlines(True), changed.splitlines(True), "a/"+name, "b/"+name))
    return patch, dict(evidence, route="identifier_edit")
