"""Select by metadata only. No reports or grading fields are needed to reserve these issues."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import re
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


FULL=["3a0d3d2f62290bdfe3c1ad6e2f11929c5de2759293689765634b45ae8f43f213",
      "5d38ed7b9cd6f4cdecde0d388d177367f5cf73fb31b3edacc7a76d45bcf4879d"]


def followup(fields=()):
    """Post hoc evaluation from Live Full. Filter only on the public issue text."""
    import pyarrow.parquet as pq
    from raw_data import retrieve
    from causal_data import URL
    cols=["instance_id","base_commit","repo"]
    prior=pq.read_table(LIVE,columns=cols).to_pylist()
    for name in ("dev","verified","lite","original"):
        prior+=pq.read_table(ROOT/("data/swe-"+name+".parquet"),columns=cols).to_pylist()
    used={r["base_commit"] for r in prior}
    ids={r["instance_id"] for r in prior}
    rows=[]
    for i,digest in enumerate(FULL):
        path=ROOT/f"data/checked-full-{i}.parquet"
        retrieve(URL.replace("verified-00000-of-00001",f"full-0000{i}-of-00002"),path)
        if sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("Changed Full snapshot")
        rows.extend(pq.read_table(path,columns=list(dict.fromkeys(cols+["problem_statement",*fields]))).to_pylist())
    counts=Counter()
    for row in sorted(rows,key=lambda r:sha256(r["instance_id"].encode()).digest()):
        if row["instance_id"] in ids or row["base_commit"] in used:
            continue
        issue=row["problem_statement"]
        if re.search(r"broadcast\w*[^\n]{0,100}shapes?\s*\(",issue,re.I):
            group="shapes"
        elif len(re.findall(r"^[ \t]*(?:>>> )?assert\s+",issue,re.M))>=2:
            group="assertions"
        else:
            continue
        if counts[group]<16:
            counts[group]+=1
            used.add(row["base_commit"])
            ids.add(row["instance_id"])
            yield dict(row,group=group)


def tasks(fields=(),demo=False,supplement=False):
    import pyarrow.parquet as pq
    if supplement:
        if demo:
            raise ValueError("Select one split.")
        data=list(followup(fields))
        text="".join(f'{r["instance_id"]} {r["base_commit"]} {r["repo"]} {r["group"]}\n' for r in data)
        if text!=(OUT/"followup.txt").read_text():
            raise ValueError("Follow-up changed.")
        return data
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
    elif sys.argv[1:]==["--followup"]:
        for row in followup():
            print(row["instance_id"],row["base_commit"],row["repo"],row["group"])
    elif sys.argv[1:] in (["--fetch"],["--fetch","--followup"]):
        from fresh_swe import fetch
        with ThreadPoolExecutor(5) as pool:
            if not all(pool.map(fetch,tasks(supplement="--followup" in sys.argv))):
                raise ValueError("Missing archive")
    else:
        raise SystemExit("Expected --manifest or --fetch")
