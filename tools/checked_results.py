"""Audit all Live grades and both sets of held-out predictions, after inference."""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from checked_run import pairs
from checked_data import tasks
from causal_grade import FIELDS

PIN="c162b30735aeac2c87add60a0f03a6885eaa3604"


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def grade(path,row,material):
    from evaluation import evaluation as ev
    meta=json.loads((path/"grade.json").read_text())
    log=path/"post_patch_log.txt"
    if (meta["evaluator"]!=PIN or meta["instance_id"]!=row["instance_id"] or meta["base"]!=row["base_commit"]
            or meta["image"]!=row["docker_image"] or meta["log_sha256"]!=digest(log)
            or meta["patch_sha256"]!=sha256(material.encode()).hexdigest()
            or meta["test_sha256"]!=sha256(row["test_patch"].encode()).hexdigest()
            or (path/"submitted.diff").read_bytes()!=material.encode() or row["log_parser"]!="pytest"):
        raise ValueError("Changed grade inputs")
    statuses=ev.default_pytest_parser(log.read_text())
    if statuses!=json.loads((path/"status.json").read_text()):
        raise ValueError("Changed test statuses")
    with TemporaryDirectory() as tmp,patch.object(ev,"evaluate_instance",return_value=statuses),redirect_stdout(sys.stderr):
        fresh=ev.run_instance(dict(row,pred_patch=material),"linux",tmp,overwrite=True)
    report=json.loads((path/"report.json").read_text())
    if fresh["resolved"]!=report["resolved"]:
        raise ValueError("Changed grade")
    result={"resolved":report["resolved"],"image":meta["ref"],"log_sha256":digest(log),
            "targets":row["FAIL_TO_PASS"],"patch":material}
    for label in ("FAIL_TO_PASS","PASS_TO_PASS"):
        if any(set(fresh[label][k])!=set(report[label][k]) for k in ("success","failure")):
            raise ValueError("Grade mismatch")
        missing=sum(ev.resolve_test_case(t,statuses) is None for t in row[label])
        if missing!=meta["missing"][label] or (missing and (report["resolved"] or label=="FAIL_TO_PASS")):
            raise ValueError("Missing required results")
        result[label]=dict(total=len(row[label]),missing=missing,
                           **{k:len(v) for k,v in report[label].items()})
    return result


def report(root,split):
    demo=split=="final_demo"
    extra=split=="followup"
    folder=root/split
    from unidiff import PatchSet
    rows=tasks(FIELDS+["patch"],demo,extra)
    forms=pairs(folder,demo,extra)
    digests={str(p.relative_to(folder)):digest(p) for p in sorted(folder.glob("*/*.jsonl"))}
    records={}
    counts=Counter(tasks=len(rows))
    for row,(key,p,a,q,b) in zip(rows,forms,strict=True):
        if key!=row["instance_id"]:
            raise ValueError("Manifest ordering error")
        target={f.path for f in PatchSet(row["patch"])}
        d=b["decision"]
        counts.update(top1=int(bool(target.intersection(b["ranked"][:1]))),
                      top5=int(bool(target.intersection(b["ranked"]))),
                      changed=int(p["model_patch"]!=q["model_patch"]),
                      hypotheses=len(d["repair_hypotheses"]),cases=len(d["repair_cases"]))
        counts.update({"with_"+k:int(bool(v)) for k,v in d.items()})
        for arm,submission in (("prior",p),("checked",q)):
            diff=submission["model_patch"]
            counts[arm+"_proposed"]+=bool(diff)
            counts[arm+"_solved"]+=0
            if not diff:
                continue
            r=records.setdefault(key,{})
            r[arm]=grade(folder/"grades"/arm/key,row,diff)
            counts[arm+"_solved"]+=int(r[arm]["resolved"])
            control=folder/"controls"/arm/key
            if control.exists():
                raw=grade(control,row,"")
                if raw["image"]!=r[arm]["image"]:
                    raise ValueError("Unmatched control image")
                r[arm]["test_only"]=raw
    return dict(totals=dict(counts),grades=records,digests=digests)


if __name__=="__main__":
    import subprocess
    root,harness=map(Path,sys.argv[1:])
    if subprocess.check_output(["git","-C",harness,"rev-parse","HEAD"],text=True).strip()!=PIN:
        raise ValueError("Use the pinned Live evaluator")
    sys.path[:0]=[str(harness),str(harness/"launch")]
    print(json.dumps({s:report(root,s) for s in ("final_demo","fresh","followup")},indent=2,sort_keys=True))
