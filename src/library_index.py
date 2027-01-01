"""Read installed wheel metadata and Python syntax. Never import the indexed packages."""
import ast
import csv
from email.parser import BytesHeaderParser
from hashlib import sha256
from pathlib import Path
import re
import sqlite3

INDEX = Path(__file__).resolve().parents[1]/"data/libraries.db"
SCHEMA = """
CREATE TABLE packages(key TEXT PRIMARY KEY,name TEXT,version TEXT,metadata TEXT);
CREATE TABLE dependencies(owner TEXT,requirement TEXT);
CREATE INDEX by_owner ON dependencies(owner);
CREATE TABLE symbols(qname TEXT,kind TEXT,target TEXT,owner TEXT,path TEXT,line INTEGER,
                     signature TEXT,summary TEXT,digest TEXT);
CREATE INDEX by_name ON symbols(qname);
CREATE TABLE skipped(owner TEXT,path TEXT,reason TEXT);
PRAGMA user_version = 1;
"""


def normalize(name):
    return re.sub(r"[-_.]+","-",name).lower()


def imports(node, package=""):
    """Yield the local binding and the absolute path it names."""
    if isinstance(node,ast.Import):
        for alias in node.names:
            root = alias.name.split(".")[0]
            yield alias.asname or root, alias.name if alias.asname else root
    elif isinstance(node,ast.ImportFrom):
        prefix = node.module or ""
        if node.level:
            parts = package.split(".") if package else []
            if node.level>len(parts):
                return
            prefix = ".".join(parts[:len(parts)+1-node.level]+([prefix] if prefix else []))
        for alias in node.names:
            yield alias.asname or alias.name, prefix+"."+alias.name


def describe(node):
    doc = ast.get_docstring(node,clean=False) or ""
    summary = (doc.strip().splitlines() or [""])[0][:160]
    signature = ""
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
        signature = "("+ast.unparse(node.args)+")"
        if node.returns:
            signature += " -> "+ast.unparse(node.returns)
    return signature[:320],summary


def symbols(path,blob):
    parts = path[:-3].split("/")
    init = parts[-1]=="__init__"
    if init:
        parts.pop()
    if not parts or not all(x.isidentifier() for x in parts):
        return
    module = ".".join(parts)
    package = module if init else module.rpartition(".")[0]
    tree = ast.parse(blob,filename=path)
    yield module,"module","",1,*describe(tree)
    for node in tree.body:
        if isinstance(node,ast.ClassDef):
            yield module+"."+node.name,"class","",node.lineno,*describe(node)
            for item in node.body:
                if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    yield module+"."+node.name+"."+item.name,"method","",item.lineno,*describe(item)
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            yield module+"."+node.name,"function","",node.lineno,*describe(node)
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            for local,target in imports(node,package):
                if local!="*" and module+"."+local!=target:
                    yield module+"."+local,"alias",target,node.lineno,"",""
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            for target in node.targets if isinstance(node,ast.Assign) else [node.target]:
                if isinstance(target,ast.Name):
                    yield module+"."+target.id,"binding","",node.lineno,"",""


def index(db, root, selected=()):
    root = Path(root).resolve(strict=True)
    wanted = {normalize(name) for name in selected}
    db.executescript(SCHEMA)
    found = set()
    for dist in sorted(root.glob("*.dist-info")):
        meta,record = dist/"METADATA",dist/"RECORD"
        if any(not p.is_file() or not p.resolve().is_relative_to(root) for p in [meta,record]):
            continue
        headers = BytesHeaderParser().parsebytes(meta.read_bytes())
        name,version = headers["Name"],headers["Version"]
        if not name or not version:
            continue
        key = normalize(name)
        if wanted and key not in wanted:
            continue
        found.add(key)
        db.execute("INSERT INTO packages VALUES(?,?,?,?)",(key,name,version,meta.relative_to(root).as_posix()))
        for req in headers.get_all("Requires-Dist",[]):
            # Do not retain VCS URLs, credentials or local paths from direct references.
            db.execute("INSERT INTO dependencies VALUES(?,?)",(key,req.partition("@")[0].strip()))
        with record.open(encoding="utf8",newline="") as stream:
            for entry in csv.reader(stream):
                if not entry or not entry[0].endswith(".py"):
                    continue
                path = entry[0]
                file = root/path
                try:
                    if (Path(path).is_absolute() or ".." in Path(path).parts or
                            not file.resolve().is_relative_to(root) or not file.is_file()
                            or file.stat().st_size>2_000_000):
                        raise ValueError
                    blob = file.read_bytes()
                    rows = list(symbols(path,blob))
                    if not rows:
                        raise ValueError
                except (OSError,ValueError,SyntaxError,RecursionError,UnicodeError,LookupError) as exc:
                    db.execute("INSERT INTO skipped VALUES(?,?,?)",(key,path,type(exc).__name__))
                    continue
                digest = sha256(blob).hexdigest()
                db.executemany("INSERT INTO symbols VALUES(?,?,?,?,?,?,?,?,?)",
                               ((q,kind,target,key,path,line,sig,doc,digest)
                                for q,kind,target,line,sig,doc in rows))
    if not found or wanted-found:
        raise ValueError("Missing wheel metadata or RECORD for "+str(sorted(wanted-found)))
    db.commit()


def resolve(db, query):
    """Follow re-exports and module aliases, stopping on collisions and cycles."""
    trail,seen = [],set()
    current = query
    while current not in seen and len(trail)<12:
        seen.add(current)
        parts = current.split(".")
        for i in range(len(parts),0,-1):
            prefix = ".".join(parts[:i])
            rows = db.execute("SELECT * FROM symbols WHERE qname=? LIMIT 2",(prefix,)).fetchall()
            if not rows:
                continue
            if len(rows)!=1:
                return "ambiguous",trail
            row = dict(rows[0])
            if row["kind"]!="alias":
                if i<len(parts):
                    return "unknown",trail
                trail.append(row)
                return ("binding" if row["kind"]=="binding" else "resolved"),trail
            trail.append(row)
            current = ".".join([row["target"],*parts[i:]])
            break
        else:
            return "unknown",trail
    return "cycle_or_depth",trail
