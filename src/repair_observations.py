"""Read report-local calls, values and traceback evidence. Never execute examples."""
import ast
from dataclasses import dataclass
from hashlib import sha256
import re

from array_world import shape
from world_constraints import encode

# Parse Python, IPython and pytest frame headers; validate bindings against the actual source.
HEADER=re.compile(r"""^\s*(?:File\s+)?["']?(.+?\.py)["']?(?:,\s*line\s+|:)(\d{1,7})(?:,?\s+in\s+|:\s+in\s+)([\w.]+)""")
ARROW=re.compile(r"^\s*(?:-+>|>+)\s*(?:\d{1,7}\s+)?(.+)")
SHAPES=re.compile(r"\bbroadcast\w*\b.*?\bshapes?\s*(\([\d, ]{1,120}\))\s*[, ]*\s*(\([\d, ]{1,120}\))",re.I)
READ_ERRORS=(ValueError,SyntaxError,TypeError,OverflowError,RecursionError)
LIMIT=32


def statements(text):
    """Read individual interactive Python lines, resetting bindings across code fences."""
    for i,line in enumerate(text.splitlines(),1):
        clean=line.strip()
        if clean.startswith(("```",chr(126)*3)):
            yield i,None,""
            continue
        clean=clean.strip(chr(96)).removeprefix(">>> ").strip()
        if not clean or len(clean)>600:
            continue
        try:
            stmt,=ast.parse(clean).body
        except READ_ERRORS:
            continue
        tail=clean.encode()[stmt.end_col_offset:].decode().strip()
        yield i,stmt,tail.removeprefix("#").strip().lower().rstrip(".!")


def frame_rows(text,paths):
    """Retain report coordinates even when the package and checkout differ."""
    lines=text.splitlines()
    group=1
    for i,line in enumerate(lines):
        if len(line)>2048:
            continue
        m=HEADER.match(line)
        if not m:
            if "Traceback (most recent call last)" in line:
                group=i+1
            continue
        filename=m[1].replace("\\","/")
        links=[p for p in paths if p==filename or filename.endswith("/"+p)]
        if not links:
            links=[p for p in paths if p.split("/")[-1]==filename.split("/")[-1]]
        if len(links)!=1:
            continue
        snippet=""
        shapes=None
        for j,other in enumerate(lines[i+1:i+101],1):
            if len(other)>1024:
                continue
            if "Traceback (most recent call last)" in other or other.strip().startswith("```"):
                break
            if HEADER.match(other):
                # Later source lines belong to the next frame. A final exception is shared.
                break
            if arrow:=ARROW.match(other):
                snippet=arrow[1].strip()
            elif j==1 and line.strip().startswith(("File '",'File "')) and other.startswith(" "):
                snippet=other.strip()
        for other in lines[i+1:i+101]:
            if "Traceback (most recent call last)" in other or other.strip().startswith("```"):
                break
            if len(other)>1024:
                continue
            if (match:=SHAPES.search(other)):
                try:
                    shapes=[shape(ast.literal_eval(s)) for s in match.groups()]
                except READ_ERRORS:
                    pass
                break
            if re.match(r"^\w*(Error|Exception):",other):
                break
        yield dict(group=group,report_line=i+1,path=links[0],reported_line=int(m[2]),scope=m[3][:120],
                   statement=snippet[:240],shapes=encode(shapes) if shapes else None)


def literal(node,values):
    if isinstance(node,ast.Name) and node.id in values:
        return values[node.id]
    from causal_edits import bound
    return bound(ast.literal_eval(node))


def assertions(text):
    """Resolve literal setup variables and explicit expected values within a snippet."""
    values={}
    calls={}
    instances={}
    def bind(call):
        if not isinstance(call,ast.Call) or call.keywords:
            raise ValueError("Need explicit positional arguments.")
        args=[literal(a,values) for a in call.args]
        if isinstance(call.func,ast.Name):
            return call.func.id,args
        if isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name):
            owner=instances.get(call.func.value.id)
            if owner:
                return owner+"."+call.func.attr,[None]+args
        raise ValueError("No bound callable.")

    for line,stmt,_ in statements(text):
        if stmt is None:
            values.clear()
            calls.clear()
            instances.clear()
            continue
        try:
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
                key=stmt.targets[0].id
                values.pop(key,None)
                calls.pop(key,None)
                instances.pop(key,None)
                if isinstance(stmt.value,ast.Call):
                    calls[key]=bind(stmt.value)
                    if isinstance(stmt.value.func,ast.Name) and not stmt.value.args:
                        instances[key]=stmt.value.func.id
                else:
                    values[key]=literal(stmt.value,values)
                continue
            if not isinstance(stmt,ast.Assert):
                continue
            test=stmt.test
            if isinstance(test,ast.Compare) and len(test.ops)==1 and isinstance(test.ops[0],(ast.Eq,ast.Is)):
                call,expect=test.left,literal(test.comparators[0],values)
            elif isinstance(test,ast.UnaryOp) and isinstance(test.op,ast.Not):
                call,expect=test.operand,False
            else:
                call,expect=test,True
            name,args=calls.get(call.id,(None,[])) if isinstance(call,ast.Name) else bind(call)
            if name and len(name)<=120 and len(encode(args))<=160:
                yield dict(kind="assertion",line=line,callee=name,
                           inputs=encode(args),expected=encode(expect))
        except READ_ERRORS:
            continue


def dims(node,env):
    """Abstract evaluation of common array constructors and shape-preserving wrappers."""
    if isinstance(node,ast.Name):
        return env.get(node.id)
    if not isinstance(node,ast.Call) or not isinstance(node.func,(ast.Name,ast.Attribute)):
        return
    name=node.func.attr if isinstance(node.func,ast.Attribute) else node.func.id
    if name in ("randn","rand") and node.args:
        return shape([ast.literal_eval(a) for a in node.args])
    if name in ("empty","zeros","ones","full","random","standard_normal"):
        arg=node.args[0] if node.args else next((k.value for k in node.keywords if k.arg in ("shape","size")),None)
        if arg is not None:
            d=ast.literal_eval(arg)
            return shape([d] if type(d) is int else d)
    # A nested array is input evidence only. Require its exact extent in the
    # runtime exception before projecting the same link onto a control.
    if (name in ("array","asarray","tensor","matrix") or name.endswith("Array")) and node.args:
        return dims(node.args[0],env)


@dataclass
class Normalize(ast.NodeTransformer):
    env: dict

    def visit(self,node):
        if isinstance(node,(ast.Name,ast.Call)) and dims(node,self.env) is not None:
            return ast.Name("ARRAY",ast.Load())
        return super().visit(node)


def reproductions(text):
    """Pair calls by syntax and bindings, retaining each array operand's position."""
    env={}
    block=0
    for line,stmt,tail in statements(text):
        if stmt is None:
            env.clear()
            block=line
            continue
        try:
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
                name=stmt.targets[0].id
                try:
                    known=dims(stmt.value,env)
                except READ_ERRORS:
                    env.pop(name,None)
                    raise
                env.pop(name,None)
                if known is not None:
                    env[name]=known
            if tail in ("works","ok","passes","success","works fine"):
                outcome="preserve"
            elif tail in ("error","fails","broken","raises","fails here","raises valueerror","valueerror"):
                outcome="failure"
            else:
                continue
            if not isinstance(stmt,(ast.Expr,ast.Assign)) or not isinstance(stmt.value,ast.Call):
                continue
            call=stmt.value
            operands={}
            if isinstance(call.func,ast.Attribute):
                name=call.func.attr
                operands["receiver"]=dims(call.func.value,env)
            elif isinstance(call.func,ast.Name):
                name=call.func.id
            else:
                continue
            operands.update((str(i),dims(a,env)) for i,a in enumerate(call.args))
            operands.update((k.arg,dims(k.value,env)) for k in call.keywords if k.arg)
            shapes={k:d for k,d in operands.items() if d is not None}
            if shapes and len(encode(shapes))<=360:
                syntax=ast.dump(Normalize(env).visit(call))
                pair=sha256((str(block)+syntax).encode()).hexdigest()[:20]
                yield dict(kind="array_call",line=line,callee=name[:120],pair=pair,
                           inputs=encode(shapes),expected=outcome)
        except READ_ERRORS:
            continue
