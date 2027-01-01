"""Project a small, source-backed slice of the library catalog into the shared world."""
import ast
from collections import Counter
from contextlib import closing
import re
import sqlite3

from library_index import INDEX, imports, normalize, resolve
from source_semantics import simple
from world_data import Table


def consumer(source):
    """Only unconditional absolute imports with no competing local binding."""
    tree = ast.parse(source["text"])
    bindings = []
    for stmt in tree.body:
        if isinstance(stmt,(ast.Import,ast.ImportFrom)):
            for name,target in imports(stmt):
                if name!="*":
                    bindings.append((name,target,stmt.lineno))
    shadow = Counter()
    for n in ast.walk(tree):
        if isinstance(n,(ast.Name,)) and isinstance(n.ctx,(ast.Store,ast.Del)):
            shadow[n.id]+=1
        elif isinstance(n,ast.arg):
            shadow[n.arg]+=1
        elif isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            shadow[n.name]+=1
        elif isinstance(n,ast.alias):
            shadow[n.asname or n.name.split(".")[0]]+=1
        elif isinstance(n,ast.ExceptHandler) and n.name:
            shadow[n.name]+=1
    bound = {k:t for k,t,_ in bindings if shadow[k]==1 and not shadow["*"]}
    used = []
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and (expr:=simple(n.func)):
            root,dot,rest=expr.partition(".")
            if root in bound:
                used.append((expr,bound[root]+dot+rest,n.lineno))
    return bindings,used


def bounded(items):
    if not isinstance(items,list) or len(items)>48 or any(
        not isinstance(q,str) or not re.fullmatch(r"[\w.-]{1,180}",q) for q in items):
        raise ValueError("Use up to 48 short dotted names.")
    return items


def project(db, data, source):
    if not isinstance(data,dict) or data.keys()-{"packages","lookup"}:
        raise ValueError("Specify library packages or lookup names.")
    packages = {normalize(n) for n in bounded(data.get("packages",[]))}
    queries = list(bounded(data.get("lookup",[])))
    binds,calls = consumer(source) if source else ([],[])
    if not (queries or packages or source):
        raise ValueError("Supply source, packages or API names.")
    if len(calls)+len(binds)>100:
        raise ValueError("Too many imports and calls. Supply a smaller module.")
    queries.extend(q for _,q,_ in binds+calls)
    rows = {k:[] for k in ("imports","api_calls","apis","libraries","dependencies")}
    proofs = {k:[] for k in rows}

    def put(collection,row,paths):
        rows[collection].append(row)
        proofs[collection].append(tuple(paths))

    answers = {}
    for query in dict.fromkeys(queries):
        status,trail = resolve(db,query)
        packages.update(r["owner"] for r in trail)
        locations = [f"/libraries/{r['owner']}/{r['path']}#L{r['line']}" for r in trail]
        target = trail[-1] if status in ("resolved","binding") else {}
        item = dict(query=query,status=status,definition=target.get("qname",""),
                    package=target.get("owner",""),kind=target.get("kind",""),
                    path=target.get("path",""),line=target.get("line",0),
                    signature=target.get("signature",""),summary=target.get("summary",""),
                    digest=target.get("digest",""))
        answers[query] = item,locations
        put("apis",item,locations or ["/libraries/lookup/"+query])
    for name,items in [("imports",binds),("api_calls",calls)]:
        for local,query,line in items:
            item,locations = answers[query]
            row = dict(name=local,query=query,line=line,status=item["status"],
                       definition=item["definition"],package=item["package"])
            put(name,row,[f"/source/{source['path']}#L{line}",*locations])
    for key in sorted(packages):
        pkg = db.execute("SELECT * FROM packages WHERE key=?",(key,)).fetchone()
        if not pkg:
            put("libraries",dict(package=key,name=key,version="",status="unknown"),["/libraries/"+key])
            continue
        meta = "/libraries/"+pkg["metadata"]
        put("libraries",dict(package=key,name=pkg["name"],version=pkg["version"],status="indexed"),[meta])
        for req, in db.execute("SELECT requirement FROM dependencies WHERE owner=?",(key,)):
            match = re.match(r"[\w.-]+",req)
            name = normalize(match[0]) if match else ""
            dep = db.execute("SELECT version FROM packages WHERE key=?",(name,)).fetchone()
            put("dependencies",dict(package=key,requires=name,spec=req[:512],
                                     indexed_version=dep[0] if dep else ""),[meta])
    result = {}
    for key,items in rows.items():
        table = Table.observe(key,items,"library/static")
        result[key] = Table(table.origin,table.rows,tuple(proofs[key]))
    return result


def observe(data,source=None):
    if source and source["path"].endswith(".js"):
        raise ValueError("Library import resolution requires Python source.")
    try:
        with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro",uri=True)) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            if db.execute("PRAGMA user_version").fetchone()[0]!=1:
                raise ValueError("Unsupported library catalog version.")
            return project(db,data,source)
    except sqlite3.Error as exc:
        raise ValueError("Build data/libraries.db with tools/index_libraries.py first.") from exc
