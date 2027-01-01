"""Verify named lookups against wheel files and run a measured procedure gate."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from library_index import INDEX
from solve import Session


def audit(site):
    db=sqlite3.connect(INDEX.as_uri()+"?mode=ro",uri=True)
    assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    counts={k:db.execute("SELECT count(*) FROM "+k).fetchone()[0]
            for k in ("packages","dependencies","skipped")}
    counts.update(db.execute("SELECT kind,count(*) FROM symbols GROUP BY kind"))
    versions=dict(db.execute("SELECT name,version FROM packages ORDER BY name"))
    db.close()
    targets=["requests.get","requests.Session.get","yaml.safe_load","urllib3.PoolManager",
             "packaging.version.Version","tqdm.tqdm","click.echo","requests.nonexistent_api"]
    consumer=dict(path="app.py",text="import requests as http\nfrom yaml import safe_load as read\n"
                                    "def parse(url):\n    return read(http.get(url).text)\n")
    session=Session()
    result=session.submit({"world":{"source":consumer,"library":{"lookup":targets},"collection":"apis"}})
    matches=[]
    for row,proof in zip(result["rows"],result["proof"]):
        if row["query"] not in targets:
            continue
        if row["status"]=="resolved":
            path=(site/row["path"]).resolve()
            assert path.is_relative_to(site)
            blob=path.read_bytes()
            assert sha256(blob).hexdigest()==row["digest"]
            name=row["definition"].split(".")[-1]
            assert any(isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and
                       node.name==name and node.lineno==row["line"] for node in ast.walk(ast.parse(blob)))
        matches.append(dict(query=row["query"],definition=row["definition"],status=row["status"],
                            proof=proof,sha256=row["digest"]))
    assert sum(m["status"]=="resolved" for m in matches)==7 and matches[-1]["status"]=="unknown"
    query={"from":"api_calls","where":[["status","=","resolved"]],"op":"count"}
    job=dict(goal=["reviewed"],steps=["Review when both linked. Add reviewed."],
             checks={"both linked":{"program":query,"equals":2}})
    plan=session.submit({"procedure":job})
    assert plan["answer"]==["Review"]
    return dict(counts=counts,versions=versions,queries=matches,
                calls=session.world.tables["api_calls"].rows,procedure=plan)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1]).resolve()),indent=2))
