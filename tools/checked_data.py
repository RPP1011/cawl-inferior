"""Select by metadata only. No reports or grading fields are needed to reserve these issues."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import sys

from causal_data import LIVE, ROOT, live

OUT=ROOT/"benchmarks/checked"
DEMO="pydata__xarray-9974"
PROJECTS="""keras-team/keras python-control/python-control pvlib/pvlib-python shapely/shapely
matplotlib/matplotlib geopandas/geopandas pytorch/torchtune PyPSA/PyPSA arviz-devs/arviz
mikedh/trimesh pybamm-team/PyBaMM projectmesa/mesa kedro-org/kedro beetbox/beets
huggingface/datasets python-poetry/poetry wireservice/csvkit pypa/twine""".split()


def reserve():
    import pyarrow.parquet as pq
    cols=["instance_id","base_commit","repo"]
    prior=live()
    for name in ("dev","verified","lite","original"):
        prior+=pq.read_table(ROOT/("data/swe-"+name+".parquet"),columns=cols).to_pylist()
    ids={r["instance_id"] for r in prior}
    bases={r["base_commit"] for r in prior}
    rows=pq.read_table(LIVE,columns=cols).to_pylist()
    counts=Counter()
    for r in sorted(rows,key=lambda r:sha256(r["instance_id"].encode()).digest()):
        repo=r["repo"]
        if (repo in PROJECTS and counts[repo]<6 and r["instance_id"] not in ids
                and r["base_commit"] not in bases):
            yield r
            counts[repo]+=1
            bases.add(r["base_commit"])


def tasks(fields=(),demo=False):
    import pyarrow.parquet as pq
    if demo:
        return [r for r in live(fields) if r["instance_id"]==DEMO]
    records=list(reserve())
    text="".join(f'{r["instance_id"]} {r["base_commit"]} {r["repo"]}\n' for r in records)
    if text!=(OUT/"fresh.txt").read_text():
        raise ValueError("Changed holdout membership.")
    rows={r["instance_id"]:r for r in pq.read_table(LIVE,columns=["instance_id","base_commit","repo",*fields]).to_pylist()}
    return [rows[r["instance_id"]] for r in records]


if __name__=="__main__":
    if sys.argv[1:]==["--manifest"]:
        for row in reserve():
            print(row["instance_id"],row["base_commit"],row["repo"])
    elif sys.argv[1:]==["--fetch"]:
        from fresh_swe import fetch
        with ThreadPoolExecutor(5) as pool:
            if not all(pool.map(fetch,tasks())):
                raise ValueError("Missing archive")
    else:
        raise SystemExit("Expected --manifest or --fetch")
