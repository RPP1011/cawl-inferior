"""Inspect source syntax without importing a project or evaluating its source."""
import ast
from collections import defaultdict

from repository import admissible
from world_data import Table

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
SCOPE = FUNCTION + (ast.ClassDef,)
RELATIONS = ("symbols", "parameters", "calls", "assignments", "references", "bases", "conditions",
             "identities", "flows", "inheritance", "constraints")


def body_nodes(root):
    """Walk one lexical scope, keeping nested definitions separate."""
    stack = list(reversed(root.body))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, SCOPE + (ast.Lambda,)):
            stack.extend(reversed(list(ast.iter_child_nodes(node))))


def arguments(fn):
    args = fn.args
    positional = args.posonlyargs + args.args
    defaults = [None]*(len(positional)-len(args.defaults)) + args.defaults
    for i, (arg, default) in enumerate(zip(positional, defaults)):
        yield arg, default, "posonly" if i < len(args.posonlyargs) else "ordinary"
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        yield arg, default, "keyword"
    for arg, kind in ((args.vararg, "varargs"), (args.kwarg, "kwargs")):
        if arg:
            yield arg, None, kind


def brief(node):
    text = ast.unparse(node)
    return text if len(text) <= 240 else text[:239]+"…"


class Source:
    """Stable coordinates refer to the original UTF-8 bytes, including non-ASCII lines."""
    language = "python"
    suffix = ".py"
    parse = staticmethod(ast.parse)

    def __init__(self, path, text):
        if not isinstance(path, str) or not admissible(path, suffix=self.suffix):
            raise ValueError(f"Expected a relative {self.language} source path.")
        if not isinstance(text, str) or len(text.encode()) > 2_000_000:
            raise ValueError("Expected at most 2 MB of source.")
        self.path, self.text = path, text
        self.raw = text.encode()
        self.starts = [0]
        for line in self.raw.splitlines(keepends=True):
            self.starts.append(self.starts[-1]+len(line))
        try:
            self.tree = self.parse(text, filename=path)
        except (SyntaxError, RecursionError) as exc:
            raise ValueError(f"Cannot parse {self.language} module.") from exc
        self.scopes = defaultdict(list)
        self._index(self.tree, "")

    def _index(self, root, scope):
        for node in body_nodes(root):
            if isinstance(node, SCOPE):
                qualified = f"{scope}.{node.name}" if scope else node.name
                self.scopes[qualified].append(node)
                self._index(node, qualified)

    def span(self, node):
        return (self.starts[node.lineno-1]+node.col_offset,
                self.starts[node.end_lineno-1]+node.end_col_offset)

    def one(self, scope):
        nodes = self.scopes.get(scope, ())
        return nodes[0] if len(nodes) == 1 else None

    def facts(self, scope, root):
        from source_semantics import semantics

        def row(relation, node, **attrs):
            return relation, dict(scope=scope, line=node.lineno, end=node.end_lineno,
                              column=node.col_offset, **attrs)
        if scope:
            yield row("symbols", root, name=root.name, kind_name=type(root).__name__,
                      parent=scope.rpartition(".")[0])
        if isinstance(root, ast.ClassDef):
            for base in root.bases:
                yield row("bases", base, base=brief(base))
        if isinstance(root, FUNCTION):
            for arg, default, mode in arguments(root):
                yield row("parameters", arg, name=arg.arg, mode=mode,
                          required=default is None and mode not in ("varargs","kwargs"),
                          default=brief(default) if default is not None else None)
        for relation, node, fields in semantics(self, scope, root):
            if relation == "constraints":
                fields["start"], fields["stop"] = self.span(node)
            yield row(relation, node, **fields)
        for n in body_nodes(root):
            if isinstance(n, ast.Call):
                yield row("calls", n, callee=brief(n.func), positional=len(n.args),
                          keywords=",".join(k.arg or "**" for k in n.keywords)[:240])
            elif isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value is not None:
                for target in n.targets if isinstance(n, ast.Assign) else [n.target]:
                    yield row("assignments", n, target=brief(target), value=brief(n.value),
                              expression=type(n.value).__name__)
            elif isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, ast.Load):
                yield row("references", n, name=brief(n))
            elif isinstance(n, (ast.If, ast.While, ast.IfExp)):
                yield row("conditions", n, test=brief(n.test))

    def tables(self, focus=""):
        if not isinstance(focus, str) or (focus and not self.one(focus)):
            raise ValueError(f"Unknown or ambiguous {self.language} scope.")
        roots = [(name, node) for name, nodes in self.scopes.items() for node in nodes
                 if not focus or name == focus or name.startswith(focus+".")]
        if not focus:
            roots.insert(0, ("", self.tree))
        rows = {name: [] for name in RELATIONS}
        for name, node in roots:
            for key, record in self.facts(name, node):
                rows[key].append(record)
                if len(rows[key]) > 512:
                    raise ValueError("Too many source facts. Focus on one class or function.")
        tables = {}
        for name, items in rows.items():
            validated = Table.observe(name, items, self.language+"/"+self.path)
            proof = tuple((f"/source/{self.path}#L{r['line']}:{r['column']}",) for r in items)
            tables[name] = Table(validated.origin, validated.rows, proof)
        return tables


def observe(data):
    if not isinstance(data, dict) or data.keys() - {"path","text","focus"}:
        raise ValueError("Supply source path, text and optional focus.")
    path = data.get("path")
    reader = Source
    if isinstance(path, str) and path.endswith(".js"):
        from javascript_source import JavaScriptSource
        reader = JavaScriptSource
    source = reader(path, data.get("text"))
    return dict(source.tables(data.get("focus", "")), repairs=None, sources=None)
