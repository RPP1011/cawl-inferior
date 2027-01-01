"""Verify the sealed runs and grade unique (task, submitted program) pairs offline."""
import argparse
import json
from pathlib import Path

from mbpp_inputs import MODES, REVISIONS, inputs, sha
from plus_grade import digest, frozen, isolated_grade
from plus_run import function_names

OFFICIAL = "b54e762755248ca411b523c917fa9f93c07b5ff2966bf60b3917b853926a3dad"
PUBLIC = "783499a4615ce9089324abce73966075361d9bda9f8bc41b3db240f617a2eaa7"

def pooled_worker(dataset):
    if dataset not in ("mbpp","humaneval"):
        raise ValueError("Unknown EvalPlus dataset")
    return r'''
import hashlib, json, os, sys
from pathlib import Path
dataset, samples = json.load(sys.stdin)
Path("data.jsonl").write_text(dataset)
Path("samples.jsonl").write_text(samples)
os.environ["DATASET_OVERRIDE_PATH"] = "/tmp/data.jsonl"
from evalplus.evaluate import evaluate
evaluate(dataset="dataset_name", samples="/tmp/samples.jsonl", parallel=2)
raw = json.loads(Path("samples_eval_results.json").read_text())
grades = [[task,hashlib.sha256(row["solution"].encode()).hexdigest(),
           row["base_status"],row["plus_status"]]
          for task,rows in raw["eval"].items() for row in rows]
print("\nCAWL_EVALPLUS_RESULT=" + json.dumps(grades))
'''.replace("DATASET_OVERRIDE_PATH",dataset.upper()+"_OVERRIDE_PATH").replace("dataset_name",dataset)


WORKER = pooled_worker("mbpp")


def pool(root, *, modes=MODES, revisions=REVISIONS):
    """Trace and prediction hashes are verified here even during an offline audit."""
    runs, samples = {}, {}
    for mode in modes:
        for arm,commit in revisions.items():
            meta, trace, solutions = frozen(root/mode/arm)
            protocol = dict(dataset="mbpp",version="v0.2.0",mode=mode,public_sha256=PUBLIC)
            if (meta["commit"]!=commit or meta["protocol"]!=protocol
                    or meta["count"]!=378 or meta["deadline_seconds"]!=3):
                raise ValueError("Unexpected revision, task count or budget")
            rows = [json.loads(line) for line in solutions.splitlines()]
            keys = {}
            for row in rows:
                key = row["task_id"],digest(row["solution"])
                samples.setdefault(key,row)
                keys[row["task_id"]] = key
            runs[mode,arm] = meta,trace,keys
    return runs,samples


def verify_prompts(root,runs,samples, *, modes=MODES, revisions=REVISIONS):
    public = root/"public.jsonl"
    if sha(public)!=PUBLIC:
        raise ValueError("Public projection changed")
    for mode in modes:
        expected = inputs(public,mode)
        for arm in revisions:
            _,trace,keys = runs[mode,arm]
            for r,t in zip(expected,trace,strict=True):
                if t["task_id"]!=r["task_id"] or t["prompt_sha256"]!=digest(r["prompt"]):
                    raise ValueError("Prompt mismatch")
                submitted = r["entry_point"] in function_names(samples[keys[t["task_id"]]]["solution"])
                if t["submitted"]!=submitted:
                    raise ValueError("Unexpected submission status")


def statuses(grades,samples):
    pairs = {(task,h):[base,plus] for task,h,base,plus in grades}
    if len(pairs)!=len(grades) or pairs.keys()!=samples.keys():
        raise ValueError("Missing, duplicate or unmatched grade")
    if any(s not in ("pass","fail","timeout") for pair in pairs.values() for s in pair):
        raise ValueError("Unknown grade")
    return pairs


def grade(root,out, *, modes=MODES, revisions=REVISIONS):
    runs,samples = pool(root, modes=modes, revisions=revisions)
    verify_prompts(root,runs,samples,modes=modes,revisions=revisions)
    official = root/"official.jsonl"
    if sha(official)!=OFFICIAL:
        raise ValueError("Expected pinned MbppPlus v0.2.0")
    predictions = "".join(json.dumps(v)+"\n" for v in samples.values())
    # The full upstream reference cache exceeds the HumanEval image's 256 MiB tmpfs.
    image,seconds,grades = isolated_grade(official.read_text(),predictions,WORKER,
                                         memory="6g",scratch="3g")
    statuses(grades,samples)
    record = dict(dataset_sha256=OFFICIAL,public_sha256=PUBLIC,image=image,
                  seconds=seconds,unique_pairs=len(samples),grades=grades)
    with out.open("x") as f:
        json.dump(record,f,sort_keys=True)
    print("Verified",len(grades),"unique task and code pairs in",seconds,"seconds")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("out",type=Path)
    args = cli.parse_args()
    grade(args.root,args.out)
