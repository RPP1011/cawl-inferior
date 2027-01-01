"""Compare two complete, matched runs without passing grades to the model."""
import argparse
import json
from pathlib import Path
from statistics import median

from plus_grade import DATA_SHA, digest, frozen, summarize


def load_run(path):
    inference, trace, predictions = frozen(path)
    grades = json.loads((path/"grades.json").read_text())
    if (grades["commit"] != inference["commit"] or grades["dataset_sha256"] != DATA_SHA
            or grades["predictions_sha256"] != digest(predictions)):
        raise ValueError("Unmatched grader output")
    scores = summarize(trace, grades["grades"])
    if scores["incomplete"]:
        raise ValueError("Partial grade set")
    submitted = sum(t["submitted"] for t in trace)
    metrics = dict(commit=inference["commit"], submitted=submitted, abstained=len(trace)-submitted,
                   inference_errors=sum(t["route"].startswith("error/") for t in trace),
                   inference_seconds=inference["elapsed"],
                   median_ms=round(median(t["seconds"] for t in trace)*1000,3),
                   grading_seconds=grades["seconds"], pass_at_1=scores["pass_at_1"],
                   passed={k:len(v) for k,v in scores["passed"].items()},
                   timeouts=scores["timeouts"], incomplete=scores["incomplete"],
                   predictions_sha256=digest(predictions))
    protocol = dict(image=grades["image"],dataset_sha256=DATA_SHA,count=len(trace),
                    deadline_seconds=inference["deadline_seconds"],
                    prompts=[(t["task_id"], t["prompt_sha256"]) for t in trace])
    return protocol, metrics, scores["passed"], trace


def compare(start, end):
    config, baseline, before, t0 = load_run(start)
    candidate_config, candidate, after, t1 = load_run(end)
    if config != candidate_config or config["count"] != 164:
        raise ValueError("Run protocols differ or prompt set incomplete")
    config["prompts_sha256"] = digest(json.dumps(config.pop("prompts")))
    changes = {}
    for key in before:
        gains = [i for i in after[key] if i not in before[key]]
        losses = [i for i in before[key] if i not in after[key]]
        changes[key] = dict(gains=gains, regressions=losses, net=len(gains)-len(losses))
    changed = [a["task_id"] for a,b in zip(t0,t1) if a["submitted"] and
               (not b["submitted"] or a["reply_sha256"] != b["reply_sha256"])]
    same = [a["task_id"] for a,b in zip(t0,t1) if a["submitted"]==b["submitted"]
            and (not a["submitted"] or a["reply_sha256"]==b["reply_sha256"])]
    for delta in changes.values():
        delta["unchanged_output_flips"] = [k for k in delta["gains"]+delta["regressions"] if k in same]
        delta["net_on_changed_outputs"] = (sum(k not in same for k in delta["gains"])
                                           - sum(k not in same for k in delta["regressions"]))
    return dict(protocol=config, baseline=baseline, candidate=candidate, changes=changes,
                changed_prior_submissions=changed, changed_predictions=config["count"]-len(same))


def repeated(start,end,repeat):
    """Only credit changes to outputs whose paired result recurs on both runs."""
    first = compare(start,end)
    second = compare(repeat/"baseline",repeat/"candidate")
    for arm in ("baseline","candidate"):
        if (first["protocol"] != second["protocol"] or
                any(first[arm][k] != second[arm][k] for k in ("commit","predictions_sha256"))):
            raise ValueError("Regrade must use identical samples")
    robust = {}
    for suite in first["changes"]:
        one,two = first["changes"][suite],second["changes"][suite]
        unstable = set(one["unchanged_output_flips"]+two["unchanged_output_flips"])
        def common(key):
            return [i for i in one[key] if i in two[key] and i not in unstable]
        gains, losses = common("gains"),common("regressions")
        robust[suite] = dict(gains=gains,regressions=losses,net=len(gains)-len(losses))
    return dict(first=first,second=second,repeated_changes=robust)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("start",type=Path)
    cli.add_argument("end",type=Path)
    cli.add_argument("--repeat",type=Path)
    args = cli.parse_args()
    result = (repeated(args.start,args.end,args.repeat) if args.repeat else compare(args.start,args.end))
    print(json.dumps(result,indent=2))
