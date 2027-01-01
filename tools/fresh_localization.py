"""After both solvers are frozen, measure overlap with file paths touched by reference edits."""
from collections import Counter
import argparse
import json
from pathlib import Path
from unidiff import PatchSet

from grade_source import load, DATA, pq
from fresh_swe import LITE


def score(directory):
    runs = load(directory)
    group = runs[0][1]["cohort"]
    if group not in ("fresh","lite"):
        raise ValueError("Expected completed fresh predictions.")
    data = LITE if group=="lite" else DATA
    rows = pq.read_table(data, columns=["instance_id","patch"]).to_pylist()
    reference = {r["instance_id"]:r["patch"] for r in rows}
    count = Counter(tasks=len(runs),top1=0,top3=0,top5=0,proposals=0,proposed_file_hit=0)
    for pred, trace in runs:
        touched = {f.path for f in PatchSet(reference[trace["instance_id"]])}
        for n in (1,3,5):
            count["top"+str(n)] += bool(touched.intersection(trace["ranked"][:n]))
        if pred["model_patch"]:
            count["proposals"] += 1
            count["proposed_file_hit"] += trace["path"] in touched
    return dict(count)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories",type=Path,nargs="+")
    print(json.dumps([score(directory) for directory in parser.parse_args().directories],indent=2))
