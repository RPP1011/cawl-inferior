"""Opt-in local plan checkpoints. Store plans only, never the rest of a session."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from world_data import identifier


class PlanStore:
    def __init__(self, path):
        self.path=Path(path)
        if not self.path.exists():
            self.path.touch(mode=0o600,exist_ok=False)
        with closing(self.connect()) as db, db:
            if db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]==0:
                db.execute("CREATE TABLE cawl_plans_v1(name TEXT PRIMARY KEY, version INTEGER, payload TEXT)")
            elif not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cawl_plans_v1'").fetchone():
                raise ValueError("Use a dedicated Cawl plan database.")

    def connect(self):
        db=sqlite3.connect(self.path)
        db.execute("PRAGMA trusted_schema=OFF")
        return db

    def load(self):
        plans={}
        with closing(self.connect()) as db:
            for name,version,text in db.execute("SELECT name, version, payload FROM cawl_plans_v1 ORDER BY name"):
                run=json.loads(text)
                if run["version"]!=version or len(run["events"])!=version:
                    raise ValueError("Inconsistent plan checkpoint.")
                plans[identifier(name)]=run
        return plans

    def write(self,name,run):
        text=json.dumps(run,sort_keys=True,allow_nan=False,separators=(",",":"))
        version=run["version"]
        try:
            with closing(self.connect()) as db, db:
                if version==1:
                    cur=db.execute("INSERT OR IGNORE INTO cawl_plans_v1 VALUES(?,?,?)",(name,version,text))
                else:
                    cur=db.execute("UPDATE cawl_plans_v1 SET payload=?, version=? WHERE name=? AND version=?",
                                   (text,version,name,version-1))
                if cur.rowcount!=1:
                    raise ValueError("Plan changed in another session. Reload before continuing.")
        except sqlite3.Error as exc:
            raise ValueError("Failed to checkpoint the plan. No change committed.") from exc
