"""Grade a frozen prediction set in an offline EvalPlus container."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

DATA_SHA = "42526ec0e7d5f3ee0b06d6ced98f8c8bae3d76519151bfb3d36f79010645bd7f"
IMAGE = "cawl-evalplus:0.3.1"
MARKER = "CAWL_EVALPLUS_RESULT="
WORKER = r'''
import json, os, sys
from pathlib import Path
dataset, samples = json.load(sys.stdin)
Path("data.jsonl").write_text(dataset)
Path("samples.jsonl").write_text(samples)
os.environ["HUMANEVAL_OVERRIDE_PATH"] = "/tmp/data.jsonl"
from evalplus.evaluate import evaluate
evaluate(dataset="humaneval", samples="/tmp/samples.jsonl", parallel=2)
raw = json.loads(Path("samples_eval_results.json").read_text())
grades = {key:[r[0]["base_status"], r[0]["plus_status"]]
          for key,r in raw["eval"].items() if len(r)==1}
print("\nCAWL_EVALPLUS_RESULT=" + json.dumps(grades))
'''


def digest(data):
    return hashlib.sha256(data.encode()).hexdigest()


def frozen(run):
    report = json.loads((run/"inference.json").read_text())
    rows = []
    for name in ("trace.jsonl", "predictions.jsonl"):
        data = (run/name).read_text()
        if digest(data) != report["hashes"][name]:
            raise ValueError("Changed " + name)
        rows.append([json.loads(line) for line in data.splitlines()])
    trace, predictions = rows
    if len(trace) != report["count"] or len({t["task_id"] for t in trace}) != len(trace):
        raise ValueError("Unexpected prompt count or duplicate ID")
    for t,p in zip(trace,predictions,strict=True):
        intact = (digest(p["solution"]) == t["reply_sha256"] if t["submitted"]
                  else p["solution"] == "# abstained")
        if t["task_id"] != p["task_id"] or not intact:
            raise ValueError("Unmatched prediction")
    return report, trace, data


def summarize(trace, grades):
    expected = {t["task_id"] for t in trace}
    if not grades.keys() <= expected:
        raise ValueError("Unknown grades")
    passed = {"base": [], "plus": []}
    incomplete, timeouts = [], []
    for t in trace:
        key = t["task_id"]
        pair = grades.get(key, [])
        if len(pair) != 2 or any(s not in ("pass","fail","timeout") for s in pair):
            incomplete.append(key)
            continue
        if "timeout" in pair:
            timeouts.append(key)
        if t["submitted"] and pair[0] == "pass":
            passed["base"].append(key)
            if pair[1] == "pass":
                passed["plus"].append(key)
    return dict(passed=passed, incomplete=incomplete, timeouts=timeouts,
                pass_at_1={k:len(v)/len(trace) for k,v in passed.items()})


def grade(run, official):
    data = official.read_text()
    if digest(data) != DATA_SHA:
        raise ValueError("Expected HumanEval+ v0.1.10")
    report, trace, predictions = frozen(run)
    prompts = {r["task_id"]:digest(r["prompt"]) for r in map(json.loads,data.splitlines())}
    if len(prompts) != 164 or prompts != {t["task_id"]:t["prompt_sha256"] for t in trace}:
        raise ValueError("Unmatched public prompts")
    image,seconds,grades = isolated_grade(data,predictions,WORKER)
    summary = summarize(trace,grades)
    record = dict(commit=report["commit"], predictions_sha256=digest(predictions), image=image,
                  dataset_sha256=DATA_SHA,seconds=seconds, grades=grades, **summary)
    with (run/"grades.json").open("x") as out:
        json.dump(record,out,indent=2,sort_keys=True)
    print({k:len(v) for k,v in summary["passed"].items()},summary["pass_at_1"],
          "incomplete",len(summary["incomplete"]),"timeouts",len(summary["timeouts"]),
          "grading seconds",record["seconds"])
    if summary["incomplete"]:
        raise RuntimeError("Partial grades")


def isolated_grade(data,predictions,worker,*,memory="3g",scratch="256m"):
    """Run an upstream evaluator with immutable image selection and no host mounts."""
    image = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
                                    text=True).strip()
    start = time.perf_counter()
    command = ["docker","run","--rm","--pull=never","--network","none","--read-only","-i",
               "--user","65534:65534","--cap-drop","ALL","--security-opt=no-new-privileges",
               "--memory",memory,"--cpus","2","--pids-limit","96","--shm-size","128m",
               "--tmpfs",f"/tmp:rw,nosuid,nodev,size={scratch},mode=1777",image,"python","-IBu","-c",worker]
    result = subprocess.run(command, input=json.dumps([data,predictions]), text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    if result.returncode or MARKER not in result.stdout:
        raise RuntimeError("Grader failed\n" + result.stderr[-1800:])
    grades = json.loads(result.stdout.rsplit(MARKER,1)[1])
    return image,round(time.perf_counter()-start,3),grades


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run",type=Path)
    cli.add_argument("official",type=Path)
    args = cli.parse_args()
    grade(args.run,args.official)
