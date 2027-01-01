"""Audit the frozen samples, attribution controls and optional fresh-session replay."""
import argparse
import json
from pathlib import Path

from operator_trial import DATA, collect, frozen, statuses, summarize

TEACHING = "95de1b7937367524d2cfe45ef40160d3f4444ec2"


def audit(root,dataset):
    runs,samples = collect(root,dataset)
    record = json.loads((root/dataset/"grades.json").read_text())
    if record["dataset"]!=dataset or record["sha256"]!=DATA[dataset]:
        raise ValueError("Wrong dataset")
    pairs = statuses(record["grades"],samples)
    scores,metrics,contrasts = {},{},{}
    for arm,(meta,trace,keys) in runs.items():
        baseline = "adapted-frozen" if arm.startswith("adapted-") else "frozen"
        ref = runs[baseline][1]
        if any(x["task_id"]!=y["task_id"] or x["prompt_sha256"]!=y["prompt_sha256"]
               for x,y in zip(trace,ref,strict=True)):
            raise ValueError("Unmatched public prompts")
        status = {k:pairs[v] for k,v in keys.items()}
        result = summarize(trace,status)
        if result["incomplete"]:
            raise ValueError("Incomplete grades")
        scores[arm] = result["passed"]
        submitted = sum(t["submitted"] for t in trace)
        traces = [t["trace"] for t in trace if t["trace"].get("policy")]
        metrics[arm] = dict(commit=meta["commit"],submitted=submitted,abstained=len(trace)-submitted,
                            seconds=meta["elapsed"],predictions_sha256=meta["hashes"]["predictions.jsonl"],
                            errors=sum(t["route"].startswith("error/") for t in trace),
                            checked_searches=len(traces),checked_programs=sum(x["considered"] for x in traces),
                            selected=sum("chosen" in x for x in traces),
                            passed={k:len(v) for k,v in scores[arm].items()},
                            pass_at_1=result["pass_at_1"],timeouts=result["timeouts"])
        if (root/"replay").exists() and not arm.endswith("frozen"):
            newer,again,_ = frozen(root/"replay"/dataset/arm)
            if (newer["commit"]!=TEACHING or newer["protocol"]!=meta["protocol"]
                    or metrics[arm]["predictions_sha256"]!=newer["hashes"]["predictions.jsonl"]
                    or any(dict(a,seconds=0)!=dict(b,seconds=0) for a,b in zip(trace,again,strict=True))):
                raise ValueError("Fresh session replay differs")
            metrics[arm]["replayed_at"] = newer["commit"]
    comparisons = [("frozen","disabled"),("disabled","uniform"),("disabled","learned"),
                   ("uniform","learned")]
    if dataset=="mbpp":
        comparisons.append(("adapted-frozen","adapted-learned"))
    for left,right in comparisons:
        changed = [k for k in runs[left][2] if runs[left][2][k]!=runs[right][2][k]]
        delta = dict(changed_programs=changed)
        for key in ("base","plus"):
            before,after = set(scores[left][key]),set(scores[right][key])
            delta[key] = dict(net=len(after)-len(before),gains=sorted(after-before),losses=sorted(before-after))
        contrasts[left+"_to_"+right] = delta
    return dict(dataset_sha256=record["sha256"],image=record["image"],seconds=record["seconds"],
                unique_pairs=len(samples),arms=metrics,comparisons=contrasts)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    args = cli.parse_args()
    print(json.dumps({k:audit(args.root,k) for k in DATA},indent=2))
