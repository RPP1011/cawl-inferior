"""Audit paired, frozen SWE predictions and measure dependence on reported issue cues."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from fresh_swe import fresh, lite
from grade_source import load
from source_controls import apply_patch, repair
from benchmark_swe import sources


def check_pair(baseline, candidate):
    before, after = load(baseline), load(candidate)
    group = after[0][1]["cohort"]
    if group not in {"fresh","lite"}:
        raise ValueError("Expected a fresh prediction split.")
    tasks = {row["instance_id"]:row for row in (fresh() if group=="fresh" else lite())}
    controls = []
    for (first, old), (pred, new) in zip(before, after, strict=True):
        if any(old[k] != new[k] for k in ("instance_id","base_commit","cohort","files","ranking","revision")):
            raise ValueError("The two runs did not see the same source candidates.")
        if not pred["model_patch"]:
            continue
        row = tasks[new["instance_id"]]
        path = new["path"]
        text = sources(row,False)[path]
        problem = row["problem_statement"]
        edited = apply_patch(path,text,pred["model_patch"])
        cue = new["bindings"].get("cue")
        same = repair(path,text,problem)==pred["model_patch"]
        rec = dict(instance_id=new["instance_id"],rule=new["route"],cue=cue,
                   same_patch_on_single_file=same,
                   abstained_without_issue=repair(path,text,"Review this module.") is None,
                   abstained_after_change=repair(path,edited,problem) is None)
        if same and cue:
            # This measures textual dependence. Masking can also change a traceback line or literal.
            altered, count = re.subn(r"(?<!\w)"+re.escape(cue)+r"(?!\w)", "MASKED",problem)
            if count:
                rec.update(occurrences=count, same_patch_after_mask=repair(path,text,altered)==pred["model_patch"])
        controls.append(rec)
    return dict(cohort=group, paired=len(after), baseline=Counter(t["route"] for _,t in before),
                candidate=Counter(t["route"] for _,t in after),
                prediction_hashes=[sha256((d/"predictions.jsonl").read_bytes()).hexdigest()
                                   for d in (baseline,candidate)], controls=controls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    parser.add_argument("candidate",type=Path)
    args=parser.parse_args()
    print(json.dumps(check_pair(args.baseline,args.candidate),indent=2))
