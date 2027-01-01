"""Recompute arm-level scores and paired changes from frozen predictions and statuses."""
import argparse
from collections import Counter
import json
from pathlib import Path

from mbpp_grade import OFFICIAL, PUBLIC, pool, statuses
from mbpp_inputs import MODES, REVISIONS
from plus_grade import summarize


def metric(run,pairs):
    _,trace,keys = run
    return summarize(trace,{task:pairs[key] for task,key in keys.items()})


def delta(left,right):
    before,after = set(left),set(right)
    return dict(gains=sorted(after-before),regressions=sorted(before-after))


def verify_replay(runs,replay):
    """Allow wall times to vary. All outputs and decisions must be identical."""
    for key,(meta,trace,keys) in runs.items():
        other,rows,outputs = replay[key]
        if (keys!=outputs or meta["hashes"]["predictions.jsonl"]!=other["hashes"]["predictions.jsonl"]
                or any(dict(a,seconds=0)!=dict(b,seconds=0) for a,b in zip(trace,rows,strict=True))):
            raise ValueError("Replay differs from the frozen run")


def report(root):
    runs,samples = pool(root)
    records = [json.loads((root/name).read_text()) for name in ("grade1.json","grade2.json")]
    if len({r["image"] for r in records})!=1 or any(
            r["dataset_sha256"]!=OFFICIAL or r["public_sha256"]!=PUBLIC
            or r["unique_pairs"]!=len(samples) for r in records):
        raise ValueError("Unmatched dataset, grader image or sample count")
    a,b = [statuses(record["grades"],samples) for record in records]
    result = dict(official_sha256=OFFICIAL,public_sha256=PUBLIC,image=records[0]["image"],
                  grading_seconds=[r["seconds"] for r in records],unique_pairs=len(samples),
                  grade_flips=[dict(task=k[0],source_sha256=k[1],first=a[k],second=b[k])
                               for k in samples if a[k]!=b[k]])
    if (root/"replay").exists():
        verify_replay(runs,pool(root/"replay")[0])
        result["reproduced_runs"] = len(runs)
    for mode in MODES:
        arms = {}
        scores = {}
        original = runs[mode,"start"][1]
        for arm in REVISIONS:
            run = runs[mode,arm]
            meta,trace,keys = run
            if any((t["task_id"],t["prompt_sha256"])!=(u["task_id"],u["prompt_sha256"])
                   for t,u in zip(original,trace,strict=True)):
                raise ValueError("Different task, order or prompt")
            first,second = (metric(run,pairs) for pairs in (a,b))
            scores[arm] = first["passed"]
            submitted = sum(t["submitted"] for t in trace)
            plans = [t["trace"] for t in trace if t["trace"]]
            arms[arm] = dict(commit=meta["commit"],submitted=submitted,abstained=len(trace)-submitted,
                             prediction_sha256=meta["hashes"]["predictions.jsonl"],
                             seconds=meta["elapsed"],routes=dict(Counter(t["route"] for t in trace)),
                             planner_traces=len(plans),considered=sum(t["considered"] for t in plans),
                             planner_ties=sum(len(t["finalists"])>1 for t in plans),
                             selected=sum("chosen" in t for t in plans),
                             passed={k:len(v) for k,v in first["passed"].items()},
                             pass_at_1=first["pass_at_1"],timeouts=first["timeouts"],
                             regrade_passed={k:len(v) for k,v in second["passed"].items()},
                             regrade_timeouts=second["timeouts"],
                             regrade_delta={k:delta(v,second["passed"][k]) for k,v in first["passed"].items()})
        comparisons = {}
        for left,right in (("start","grammar"),("grammar","planner")):
            before,after = runs[mode,left][2],runs[mode,right][2]
            comparisons[f"{left}_to_{right}"] = dict(
                changed_predictions=sum(before[k]!=after[k] for k in before),
                changed_replies=sum(t["reply_sha256"]!=u["reply_sha256"] for t,u in
                                    zip(runs[mode,left][1],runs[mode,right][1],strict=True)),
                **{k:delta(v,scores[right][k]) for k,v in scores[left].items()})
        result[mode] = dict(count=len(original),arms=arms,comparisons=comparisons)
    return result


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    print(json.dumps(report(cli.parse_args().root),indent=2))
