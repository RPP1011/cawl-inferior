"""Link frame-local array operations to shape contrasts and test axis mappings."""
import ast
import json

from array_world import broadcast,expand,reshape_expression
from repair_observations import READ_ERRORS
from source_world import FUNCTION,body_nodes
from world_constraints import encode


def axis(node):
    return (isinstance(node,ast.Constant) and node.value is None or
            isinstance(node,ast.Attribute) and node.attr=="newaxis" or
            isinstance(node,ast.Name) and node.id=="newaxis")


def layout(node):
    """Recover a contiguous run of axes and the singleton axes around it."""
    if isinstance(node,ast.Name):
        return node.id,0,None,0
    if isinstance(node,ast.Subscript) and isinstance(node.value,ast.Name):
        parts=node.slice.elts if isinstance(node.slice,ast.Tuple) else [node.slice]
        full=[i for i,v in enumerate(parts) if isinstance(v,ast.Slice)
              and v.lower is v.upper is v.step is None]
        if (full and full[-1]-full[0]+1==len(full) and
                sum(map(axis,parts))==len(parts)-len(full)):
            return node.value.id,full[0],len(full),len(parts)-1-full[-1]
    if (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
            and node.func.attr=="reshape" and not node.keywords and isinstance(node.func.value,ast.Name)):
        parts=node.args[0].elts if len(node.args)==1 and isinstance(node.args[0],ast.Tuple) else node.args
        sizes=[ast.unparse(p) for p in parts]
        if len(sizes)>1 and sizes.count("-1")==1 and sizes.count("1")==len(sizes)-1:
            return node.func.value.id,sizes.index("-1"),1,len(sizes)-1-sizes.index("-1")


def signature(node):
    return ast.dump(node,include_attributes=False)


def operations(src,frame):
    """Use AST identity to relocate statements when report line numbers have drifted."""
    if not frame["shapes"] or frame["path"]!=src.path:
        return
    dims=tuple(map(tuple,json.loads(frame["shapes"])))
    if broadcast(*dims) is not None:
        return
    snippet=frame["statement"]
    if snippet:
        try:
            stmt,=ast.parse(snippet).body
            expr=stmt.value if isinstance(stmt,(ast.Assign,ast.AnnAssign,ast.Return,ast.Expr)) else None
            if expr is None:
                return
            match=signature(expr)
        except READ_ERRORS:
            return
    matches=[]
    for scope in src.scopes:
        fn=src.one(scope)
        if not isinstance(fn,FUNCTION) or frame["scope"] not in (scope,fn.name):
            continue
        for op in body_nodes(fn):
            if not isinstance(op,ast.BinOp) or not isinstance(op.op,(ast.Add,ast.Sub,ast.Mult,
                    ast.Div,ast.FloorDiv,ast.Mod,ast.Pow)):
                continue
            if (signature(op)!=match if snippet else op.lineno!=frame["reported_line"]):
                continue
            for idx,(v,t) in enumerate(((op.left,op.right),(op.right,op.left))):
                spec=layout(v)
                if not spec or not isinstance(t,ast.Name):
                    continue
                vector,left,width,right=spec
                tensor=t.id
                if vector==tensor or len(vector)+len(tensor)>100:
                    continue
                small,big=dims[idx],dims[1-idx]
                if width is None:
                    width=len(small)
                if not width or len(small)!=width+left+right or len(small)>=len(big):
                    continue
                original=small[left:left+width]
                if min(original)<=1 or (1,)*left+original+(1,)*right!=small:
                    continue
                matches.append((fn,v,dict(path=src.path,scope=scope,line=op.lineno,
                    frame=frame["report_line"],op=type(op.op).__name__,tensor=tensor,vector=vector,
                    first=idx==0,left=left,right=right,observed=encode(big),operand=encode(small),
                    original=encode(original),anchor="syntax" if snippet else "line")))
    if len(matches)==1:
        yield matches[0]


def compare(group,fn,op):
    """Use the control to bind the smaller array to a unique run of axes."""
    target=tuple(json.loads(op["observed"]))
    dims=[json.loads(case["inputs"]) for case in group]
    fail=[i for i,c in enumerate(group) if c["expected"]=="failure"]
    keep=[i for i,c in enumerate(group) if c["expected"]=="preserve"]
    if not fail or not keep or any(d.keys()!=dims[0].keys() for d in dims):
        return
    roles=[k for k in dims[0] if all(tuple(dims[i][k])==target for i in fail)]
    if len(roles)!=1:
        return
    large=roles[0]
    params=[p.arg for p in fn.args.posonlyargs+fn.args.args]
    if "receiver" in dims[0] and params[:1]==["self"]:
        params=params[1:]
    for role in dims[0]:
        if role=="receiver" and role==large:
            continue
        expected=op["tensor"] if role==large else op["vector"]
        if role.isdecimal():
            if int(role)>=len(params) or params[int(role)]!=expected:
                return
        elif role!=expected:
            return
    # Preserve the physical axis witnessed in a successful call. Do not
    # guess from two equal extents or assume arbitrary reshapes are safe.
    offset=op["left"]
    raw=tuple(json.loads(op["original"]))
    rank=offset+len(raw)+op["right"]
    if any(len(dims[i][large])!=rank for i in keep):
        return
    if [i for i in range(len(target)) if target[i:i+len(raw)]==raw]!=[offset]:
        return
    for d in dims:
        tensor=d[large]
        if len(tensor)<rank or tuple(tensor[offset:offset+len(raw)])!=raw:
            return
        for key,value in d.items():
            if key!=large and tuple(value)!=raw:
                return
    for side in ("leading","trailing"):
        checks=[]
        for case,d in zip(group,dims):
            tensor=tuple(d[large])
            before=tuple(json.loads(op["operand"]))
            after=expand(raw,len(tensor),side)
            was=broadcast(tensor,before)
            now=broadcast(tensor,after)
            ok=(now==tensor and after[offset:offset+len(raw)]==raw)
            status="rejected"
            if ok and case["expected"]=="failure" and was is None:
                status="fixed"
            if ok and case["expected"]=="preserve" and was==tensor and before==after:
                status="preserved"
            checks.append(dict(issue_line=case["line"],status=status,inputs=encode(tensor),
                before=encode(was),after=encode(now),operand_before=encode(before),
                operand_after=encode(after),expected=encode(tensor),axis=offset))
        yield side,checks


def proposals(state,sources,ops):
    from source_repair import Site
    groups={}
    for case in state.tables["repair_cases"].rows:
        if case["kind"]=="array_call":
            groups.setdefault(case["pair"],[]).append(case)
    for (fn,node),op in zip(ops,state.tables["array_operations"].rows,strict=True):
        src=sources[op["path"]]
        a,b=src.span(node)
        if b"\n" in src.raw[a:b] or b"#" in src.raw[a:b]:
            continue
        relevant=[g for g in groups.values() if g[0]["callee"]==fn.name]
        if len(relevant)!=1:
            continue
        group,=relevant
        for side,checks in compare(group,fn,op):
            try:
                site=Site(state,src,op["scope"])
                if not all(v in site.find("references","name",name=v) for v in (op["tensor"],op["vector"])):
                    continue
                edit=reshape_expression(op["vector"],op["tensor"],side)
                result=site.proposal("align_axes",[(a,b,edit)],side=side,frame=op["frame"],
                                     operation=op["id"],pair=group[0]["pair"])
                if result:
                    yield result,checks
            except READ_ERRORS:
                continue
