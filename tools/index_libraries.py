"""Build an offline Python library catalog without importing indexed distributions."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import sysconfig

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from library_index import INDEX, index


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--site",type=Path,default=Path(sysconfig.get_path("purelib")))
    p.add_argument("--output",type=Path,default=INDEX)
    p.add_argument("--name",action="append",default=[])
    args=p.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if args.output.exists():
        raise ValueError("Choose a fresh output path.")
    with closing(sqlite3.connect(":memory:")) as db:
        index(db,args.site,args.name)
        counts={k:db.execute("SELECT count(*) FROM "+k).fetchone()[0]
                for k in ("packages","dependencies","skipped")}
        counts.update(db.execute("SELECT kind,count(*) FROM symbols GROUP BY kind"))
        with closing(sqlite3.connect(args.output)) as out:
            db.backup(out)
        print(json.dumps(counts,sort_keys=True))
