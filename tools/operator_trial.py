"""Frozen ranking comparison. Scoring uses one EvalPlus grade per distinct submission."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from mbpp_grade import OFFICIAL, PUBLIC, pooled_worker, statuses
from mbpp_inputs import inputs, sha
from plus_grade import DATA_SHA, digest, frozen, isolated_grade, summarize
from plus_run import function_names, run

START = "ab911decc0c1ddf1b3b7590d66ac544a3b153241"
ENGINE = "25e3deb4a13b2fdf8d555a61dc99d31c3414c7ab"
DATA = {"mbpp":OFFICIAL,"humaneval":DATA_SHA}


def arms(dataset):
    names = ["frozen","disabled","uniform","learned"]
    if dataset=="mbpp":
        names.extend(["adapted-frozen","adapted-learned"])
    return names


def protocol(dataset,arm):
    return dict(dataset=dataset,arm=arm,adapter=arm.startswith("adapted-"),
                policy=arm.split("-")[-1])


def generate(root,dataset,arm):
    spec = protocol(dataset,arm)
    control = spec["policy"]=="frozen"
    engine = root/("start" if control else "engine")
    if dataset=="mbpp":
        public = root/"public.jsonl"
        if sha(public)!=PUBLIC:
            raise ValueError("Expected pinned public prompts")
        prompts = inputs(public,"signature" if spec["adapter"] else "raw")
    else:
        from base_data import rows
        prompts = list(rows("humanevalplus",["task_id","prompt"]))
    run(engine,root/dataset/arm,prompts,spec,ranking=None if control else spec["policy"])


def collect(root,dataset):
    samples,runs = {},{}
    for arm in arms(dataset):
        meta,trace,lines = frozen(root/dataset/arm)
        spec = protocol(dataset,arm)
        commit = START if spec["policy"]=="frozen" else ENGINE
        if meta["protocol"]!=spec or meta["commit"]!=commit or meta["deadline_seconds"]!=3:
            raise ValueError("Unmatched run")
        if len(trace)!={"mbpp":378,"humaneval":164}[dataset]:
            raise ValueError("Missing items")
        keys = {}
        for item in map(json.loads,lines.splitlines()):
            key = item["task_id"],digest(item["solution"])
            samples.setdefault(key,item)
            keys[item["task_id"]] = key
        runs[arm] = meta,trace,keys
    return runs,samples


def grade(root,dataset,official):
    if sha(official)!=DATA[dataset]:
        raise ValueError("Incorrect reference release")
    runs,samples = collect(root,dataset)
    data = official.read_text()
    tasks = [json.loads(line) for line in data.splitlines()]
    for arm,(meta,trace,keys) in runs.items():
        if dataset=="mbpp" and meta["protocol"]["adapter"]:
            if sha(root/"public.jsonl")!=PUBLIC:
                raise ValueError("Unmatched projection")
            expected = inputs(root/"public.jsonl","signature")
        else:
            expected = tasks
        for t,r in zip(trace,expected,strict=True):
            if t["task_id"]!=r["task_id"] or t["prompt_sha256"]!=digest(r["prompt"]):
                raise ValueError("Prompt mismatch")
            answer = samples[keys[t["task_id"]]]["solution"]
            if t["submitted"]!=(r["entry_point"] in function_names(answer)):
                raise ValueError("Submission mismatch")
    predictions = "".join(json.dumps(v)+"\n" for v in samples.values())
    image,seconds,grades = isolated_grade(data,predictions,pooled_worker(dataset),
                                         memory="6g",scratch="3g")
    statuses(grades,samples)
    with (root/dataset/"grades.json").open("x") as out:
        json.dump(dict(dataset=dataset,sha256=DATA[dataset],image=image,seconds=seconds,
                       grades=grades),out)
    print(len(grades),"matched pairs in",seconds,"seconds")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("dataset",choices=DATA)
    cli.add_argument("--arm")
    cli.add_argument("--grade",type=Path)
    args = cli.parse_args()
    if args.grade:
        grade(args.root,args.dataset,args.grade)
    elif args.arm in arms(args.dataset):
        generate(args.root,args.dataset,args.arm)
    else:
        for name in arms(args.dataset):
            subprocess.run([sys.executable,"-B",__file__,args.root,args.dataset,"--arm",name],check=True)
