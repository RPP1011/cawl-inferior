"""Bounded, static Python facts. Object tokens are local to a file and one abstract call."""
import ast

from source_world import FUNCTION, arguments, body_nodes, brief


def simple(node):
    """Only stable syntactic access paths participate in alias tracking."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (base := simple(node.value)):
        return base+"."+node.attr


def bases(source, owner):
    """Follow unambiguous, local, single inheritance. Stop at dynamic or external bases."""
    seen = {owner}
    chain = []
    while isinstance(cls := source.one(owner), ast.ClassDef):
        if not cls.bases:
            break
        if len(cls.bases) != 1 or not isinstance(cls.bases[0], ast.Name):
            break
        base = cls.bases[0].id
        if base in seen:
            return []
        if not isinstance(source.one(base), ast.ClassDef):
            break
        chain.append(base)
        seen.add(base)
        owner = base
    return chain


def resolve(source, owner, method, *, parent=False):
    chain = bases(source, owner)
    for cls in chain if parent else [owner, *chain]:
        path = cls+"."+method
        if path in source.scopes:
            if isinstance(source.one(path), FUNCTION):
                return path
            break


def target(source, owner, node):
    fn = node.func
    if isinstance(fn, ast.Name) and isinstance(source.one(fn.id), FUNCTION):
        return fn.id
    if isinstance(fn, ast.Name) and isinstance(source.one(fn.id), ast.ClassDef):
        return resolve(source, fn.id, "__init__")
    if not isinstance(fn, ast.Attribute) or not owner:
        return
    if simple(fn.value) == "self":
        return resolve(source, owner, fn.attr)
    if isinstance(fn.value, ast.Call) and simple(fn.value.func) == "super":
        args = fn.value.args
        if not args or (len(args) == 2 and simple(args[0]) == owner and simple(args[1]) == "self"):
            return resolve(source, owner, fn.attr, parent=True)


def inheritance(source, scope, root):
    owner = scope if isinstance(root, ast.ClassDef) else scope.rpartition(".")[0]
    for depth, base in enumerate(bases(source, owner), 1):
        if isinstance(root, ast.ClassDef):
            yield "inheritance", root, dict(child=owner, ancestor=base, distance=depth, method="")
        elif isinstance(root, FUNCTION) and isinstance(source.one(base+"."+root.name), FUNCTION):
            yield "inheritance", root, dict(child=owner, ancestor=base, distance=depth,
                                            method=root.name, implementation=base+"."+root.name)
            break


MUTATORS = frozenset("append extend insert remove clear update pop popitem setdefault add discard "
                     "sort reverse difference_update intersection_update".split())


class Flow:
    """Track must-alias names through assignments and merge only facts common to both arms."""
    def __init__(self, source, scope, fn):
        self.source, self.scope, self.fn = source, scope, fn
        self.owner = scope.rpartition(".")[0]
        self.rows = []

    def emit(self, relation, node, **values):
        self.rows.append((relation, node, values))

    def token(self, node):
        return f"{self.scope}@{node.lineno}.{node.col_offset}"

    def bind(self, env, node, name, identity, kind, origin):
        # Replacing the root invalidates access paths underneath it.
        for key in tuple(env):
            if key.startswith(name+"."):
                del env[key]
        env[name] = identity
        self.emit("identities", node, name=name, identity=identity, kind=kind, origin=origin)

    def edge(self, node, src, dst, kind, env, callee=""):
        ident = env.get(src, "")
        self.emit("flows", node, source=src, target=dst, kind=kind, identity=ident, callee=callee)

    def read(self, node, env):
        if node is None or isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp,
                                             ast.DictComp, ast.GeneratorExp)):
            return
        if isinstance(node, ast.Call):
            method = node.func
            if isinstance(method, ast.Attribute) and method.attr in MUTATORS and (name := simple(method.value)):
                self.edge(node, name, method.attr, "mutate", env)
            callee = target(self.source, self.owner, node)
            names = []
            if callee:
                fn = self.source.one(callee)
                names = [a.arg for a in fn.args.posonlyargs + fn.args.args]
                if "." in callee and names and names[0] in ("self","cls"):
                    names.pop(0)
            for i, arg in enumerate(node.args):
                self.edge(arg, brief(arg), names[i] if i < len(names) else str(i),
                          "positional", env, callee or brief(method))
            for kw in node.keywords:
                self.edge(kw, brief(kw.value), kw.arg or "**", "keyword", env, callee or brief(method))
        for child in ast.iter_child_nodes(node):
            self.read(child, env)

    def block(self, statements, env):
        for stmt in statements:
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value is not None:
                value = stmt.value
                self.read(value, env)
                src = simple(value)
                identity = env.get(src, self.token(value))
                kind = "alias" if src in env else "value"
                if isinstance(value, (ast.List, ast.Set, ast.Dict)):
                    kind = "allocation"
                if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "copy":
                    kind = "copy"
                for dest in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                    if name := simple(dest):
                        self.edge(stmt, brief(value), name, "assign", env)
                        self.bind(env, dest, name, identity, kind, brief(value))
                    elif isinstance(dest, ast.Subscript) and (name := simple(dest.value)):
                        self.edge(dest, name, brief(dest.slice), "mutate", env)
                    else:
                        for n in ast.walk(dest):
                            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                                env.pop(n.id, None)
            elif isinstance(stmt, ast.If):
                self.read(stmt.test, env)
                yes = self.block(stmt.body, env.copy())
                no = self.block(stmt.orelse, env.copy())
                env = {k:v for k,v in yes.items() if no.get(k) == v}
            elif isinstance(stmt, ast.Return):
                self.read(stmt.value, env)
                if stmt.value is not None:
                    self.edge(stmt, brief(stmt.value), "return", "return", env)
                break
            elif isinstance(stmt, ast.Expr):
                self.read(stmt.value, env)
            elif isinstance(stmt, ast.Raise):
                break
            else:
                # Do not assume an earlier binding survives a loop, try, unpacking, etc.
                for n in ast.walk(stmt):
                    if isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
                        env.pop(simple(n), None)
        return env

    def run(self):
        env = {}
        for arg, default, mode in arguments(self.fn):
            self.bind(env, arg, arg.arg, self.token(arg), "input", arg.arg)
        self.block(self.fn.body, env)
        return self.rows


def semantics(source, scope, root):
    from source_constraints import candidates
    for name, node, attrs in inheritance(source, scope, root):
        yield name, node, attrs
    flow = Flow(source, scope, root).run() if isinstance(root, FUNCTION) else []
    yield from flow
    yield from candidates(source, scope, root, flow)
