"""After predictions, replay the file ranking with only selected types of evidence."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from unidiff import PatchSet

from benchmark_swe import sources
from grade_source import load
from raw_data import dev, ROOT
from repository import rank

WEIGHT={"frame":1.5,"path_match":.65,"qualified":.8,"unique":.16,"syntax":.25,"induced":.24}
MODES={"baseline":set(),"no_templates":set(WEIGHT)-{"induced"},"only_templates":{"induced"},
       "discovery":set(WEIGHT)}


def replay(item):
    row,baseline,discovery=item
    assert row["instance_id"]==baseline["instance_id"]==discovery["instance_id"]
    archive=ROOT/"data/swe-archives"/(row["base_commit"]+".tar.gz")
    assert sha256(archive.read_bytes()).hexdigest()==baseline["archive"]==discovery["archive"]
    original=rank(row["problem_statement"],sources(row,False))
    scale=max((min(r["score"],200) for r in original),default=0)
    anchors=discovery["discovery"]["anchors"]
    output={}
    for mode,active in MODES.items():
        def key(r):
            delta=sum(WEIGHT[e["kind"]] for e in anchors.get(r["path"],[]) if e["kind"] in active)
            return -round(r["score"]+scale*delta,6),r["path"]
        output[mode]=[r["path"] for r in sorted(original,key=key)[:5]]
    assert output["baseline"]==baseline["ranked"] and output["discovery"]==discovery["ranked"],row["instance_id"]
    return output


def audit(folder):
    baseline=load(folder/"baseline")
    discovery=load(folder/"discovery")
    assert [x[0] for x in baseline]==[x[0] for x in discovery]
    runs=[(r,a[1],b[1]) for r,a,b in zip(dev(["problem_statement"]),baseline,discovery,strict=True)]
    with ProcessPoolExecutor(max_workers=2) as pool:
        outputs=list(pool.map(replay,runs))
    totals={k:Counter() for k in MODES}
    changed=Counter()
    for row,result in zip(dev(["patch"]),outputs,strict=True):
        paths={f.path for f in PatchSet(row["patch"])}
        for k,ranking in result.items():
            for n in (1,3,5):
                totals[k][f"top{n}"]+=bool(set(ranking[:n])&paths)
        for n in (1,3,5):
            a,b=[result[k][:n] for k in ("no_templates","discovery")]
            changed[f"top{n}_order_changed"]+=a!=b
            changed[f"top{n}_gained"]+=not set(a)&paths and bool(set(b)&paths)
            changed[f"top{n}_lost"]+=bool(set(a)&paths) and not set(b)&paths
    report=dict(total=len(outputs),file_hits=totals,templates_added=changed)
    print(json.dumps(report,indent=2,sort_keys=True))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    audit(Path(sys.argv[1]))
