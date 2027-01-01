"""Link observed uses to qualified Python entities using syntax and local evidence."""
import ast
from collections import defaultdict
from pathlib import PurePosixPath
import re

from source_world import body_nodes, SCOPE, FUNCTION, arguments

# Keep paths, qualified references and line numbers intact in otherwise noisy output.
WORD=re.compile(r"[\w./\\-]+")
IDENT=re.compile(r"[^\W\d]\w*")


def label(node):
    if isinstance(node,ast.Constant) and type(node.value) in (int,str):
        return str(node.value)
    if isinstance(node,ast.Name):
        return node.id
    if isinstance(node,ast.Attribute):
        base=label(node.value)
        if base:
            return base+"."+node.attr
    return ""


def connect(graph,text,files,*,focused=False):
    """Build path-qualified edges. Unique suffixes can resolve installation paths."""
    indexed=defaultdict(list)
    terms=defaultdict(list)
    frames=defaultdict(list)
    for number,line in enumerate(text.splitlines()[:4096],1):
        if len(line)>4096:
            continue
        pieces=WORD.findall(line)
        for value in pieces:
            word=value.rstrip(".").replace("\\","/")
            for token in IDENT.findall(word):
                if len(terms[token])<10:
                    terms[token].append((number,word))
            if not word.endswith(".py"):
                continue
            matches=[path for path in files if word==path or word.endswith("/"+path.lstrip("/"))]
            if not matches:
                matches=[path for path in files if path.endswith("/"+word.lstrip("./"))
                         or PurePosixPath(path).name==PurePosixPath(word).name]
            if len(matches)!=1:
                continue
            path,=matches
            graph.add("terminal","mentions",path,"terminal",number,"path_match")
            nums=[int(x) for x in pieces if x.isascii() and x.isdigit() and len(x)<=7]
            if len(nums)==1:
                frames[path].append((nums[0],number))
    for path,content in files.items():
        try:
            tree=ast.parse(content,path)
        except (SyntaxError,ValueError,RecursionError):
            continue
        graph.file(path,path,1)
        definitions=[]
        pending=[("",tree)]
        while pending:
            scope,root=pending.pop()
            here=path+"#"+scope if scope else path
            if scope:
                name=root.name
                definitions.append((root.lineno,root.end_lineno,here))
                if not focused or name in terms:
                    graph.add(path,"defines",here,path,root.lineno,"syntax")
                    indexed[name].append((path,here,scope,root.lineno))
                if isinstance(root,FUNCTION) and (not focused or name in terms):
                    for arg,_,_ in arguments(root):
                        if not focused or arg.arg in terms:
                            graph.add(here,"parameter",arg.arg,path,arg.lineno,"syntax")
            for n in body_nodes(root):
                if isinstance(n,SCOPE):
                    pending.append((scope+"."+n.name if scope else n.name,n))
                elif isinstance(n,ast.Call):
                    callee=label(n.func)
                    if not callee:
                        continue
                    if not focused or callee.split(".")[-1] in terms:
                        graph.add(here,"calls",callee,path,n.lineno,"syntax")
                    if len(n.args)==2 and not n.keywords:
                        a,b=map(label,n.args)
                        if a and b and len(graph.records)<8192:
                            graph.records.append(((callee,a,b),path,n.lineno))
                elif isinstance(n,ast.ImportFrom) and n.module:
                    for alias in n.names:
                        if not focused or alias.name in terms:
                            graph.add(here,"imports",n.module+"."+alias.name,path,n.lineno,"syntax")
        for loc,num in frames[path]:
            matches=[(end-start,entity) for start,end,entity in definitions if start<=loc<=end]
            if matches:
                graph.add("terminal","frame",min(matches)[1],"terminal",num,"frame")
    for name,entries in indexed.items():
        for path,entity,scope,lineno in entries:
            if name not in terms:
                continue
            module=PurePosixPath(path).stem
            possible={module+"."+scope,scope} - {name}
            sites=terms[name]
            hit=next(((n,w) for n,w in sites if any(w==q or w.endswith("."+q) for q in possible)),None)
            if hit:
                graph.add(hit[1],"resolves",entity,"terminal",hit[0],"qualified")
            elif len(entries)==1 and len(name)>2:
                graph.add(name,"resolves",entity,"terminal",sites[0][0],"unique")
            else:
                graph.add(name,"candidate",entity,"terminal",sites[0][0],"ambiguous",len(entries))


def rerank(problem,files,rows):
    """Retrieve on the existing lexical shortlist. Only observed graph paths vote."""
    from raw_observations import Graph
    graph=Graph()
    graph.text(problem,"terminal")
    connect(graph,problem,{row["path"]:files[row["path"]] for row in rows},focused=True)
    graph.learn()
    anchors=defaultdict(dict)
    def vote(path,kind,amount,edge):
        group=anchors[path]
        if kind not in group or group[kind][0]<amount:
            group[kind]=(amount,edge)

    named=set(IDENT.findall(problem))
    for r in graph.links:
        kind,obj=r["kind"],r["object"]
        path=obj.partition("#")[0]
        if kind in ("frame","path_match","qualified","unique"):
            amount={"frame":1.5,"path_match":0.65,"qualified":0.8,"unique":0.16}[kind]
            vote(path,kind,amount,r)
        if r["relation"]=="parameter" and obj in named and len(obj)>2:
            scope=r["subject"].partition("#")[2]
            if scope.split(".")[-1] in named:
                vote(r["origin"],"signature",0.25,r)
        if kind=="induced" and r["origin"] in files and (r["subject"] in named or obj in named):
            vote(r["origin"],"induced",0.24,r)
    scale=max((min(r["score"],200) for r in rows),default=0)
    ranked=[]
    for row in rows:
        scores=anchors[row["path"]]
        bonus=sum(v[0] for v in scores.values())*scale
        ranked.append(dict(row,score=round(row["score"]+bonus,6),raw_bonus=round(bonus,6)))
    ranked.sort(key=lambda r:(-r["score"],r["path"]))
    trace=dict(previous=[r["path"] for r in rows[:5]],relations=len(graph.links),
               patterns=len(graph.templates),anchors={k:[item[1] for item in v.values()]
                                                       for k,v in anchors.items() if k in files})
    important=[item[1] for v in anchors.values() for item in v.values()]
    used={id(r) for r in important}
    graph.links=important+[r for r in graph.links if id(r) not in used]
    return ranked,graph.tables(),trace
