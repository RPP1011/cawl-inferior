"""Check paired predictions and replay the Live parser and resolution logic on saved logs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from causal_swe import ARMS, live, records
from causal_data import FOLDER
from causal_grade import FIELDS


def read(file):
    return json.loads(file.read_text())


def report(folder,harness):
    sys.path[:0]=[str(harness),str(harness/"launch")]
    from evaluation import evaluation
    pinned=subprocess.check_output(["git","-C",harness,"rev-parse","HEAD"],text=True).strip()
    frozen=read(FOLDER/"predictions.json")
    for arm in ARMS:
        digest=sha256((folder/arm/"predictions.jsonl").read_bytes()).hexdigest()
        if digest!=frozen["arms"][arm]["jsonl"]:
            raise ValueError("Changed predictions.")
    pairs=list(zip(records(folder,"baseline"),records(folder,"causal"),strict=True))
    rows={r["instance_id"]:r for r in live(FIELDS)}
    grades={}
    for (old,left),(pred,right) in pairs:
        key=pred["instance_id"]
        if (old["instance_id"]!=key or old["model_patch"]!=pred["model_patch"] or
            left["archive"]!=right["archive"] or left["ranked"]!=right["ranked"]):
            raise ValueError("This paired summary requires identical inputs and predictions.")
        if not pred["model_patch"]:
            continue
        row=rows[key]
        root=folder/"grades/causal"/key
        meta=read(root/"grade.json")
        log=root/"post_patch_log.txt"
        if (meta["evaluator"]!=pinned or meta["base"]!=row["base_commit"] or meta["image"]!=row["docker_image"]
                or meta["test_sha256"]!=sha256(row["test_patch"].encode()).hexdigest()
                or meta["log_sha256"]!=sha256(log.read_bytes()).hexdigest()
                or meta["patch_sha256"]!=sha256(pred["model_patch"].encode()).hexdigest()
                or (root/"submitted.diff").read_bytes()!=pred["model_patch"].encode()
                or frozen["submitted"][key]!=pred["model_patch"] or row["log_parser"]!="pytest"):
            raise ValueError("Changed grade inputs for "+key)
        statuses=evaluation.default_pytest_parser(log.read_text())
        if statuses!=read(root/"status.json"):
            raise ValueError("Changed parser output.")
        row["pred_patch"]=pred["model_patch"]
        with TemporaryDirectory() as tmp,patch.object(evaluation,"evaluate_instance",return_value=statuses):
            import contextlib
            with contextlib.redirect_stdout(sys.stderr):
                result=evaluation.run_instance(row,"linux",tmp,overwrite=True)
        saved=read(root/"report.json")
        entry=dict(rule=right["route"],path=right["path"],resolved=result["resolved"],basis="live",
                   failed_targets=sorted(result["FAIL_TO_PASS"]["failure"]),
                   image=meta["ref"],log_sha256=meta["log_sha256"])
        if result["resolved"]!=saved["resolved"]:
            raise ValueError("Resolution disagreement.")
        for kind in ("FAIL_TO_PASS","PASS_TO_PASS"):
            if any(set(result[kind][k])!=set(saved[kind][k]) for k in ("success","failure")):
                raise ValueError("Test result disagreement.")
            missing=sum(evaluation.resolve_test_case(t,statuses) is None for t in row[kind])
            entry[kind]=dict(total=len(row[kind]),missing=missing,
                             **{k:len(v) for k,v in result[kind].items()})
            if missing!=meta["missing"][kind]:
                raise ValueError("Inconsistent test statuses for "+key)
        supplemental=folder/"targets"/(key+".target")
        if supplemental.exists():
            # The binary Live parser maps setup ERROR and FAILED alike.
            # Require an actual failed test, never a setup or collection error.
            extra=evaluation.parse_log_pytest(supplemental.read_text(),None)
            failed=[t for t in row["FAIL_TO_PASS"] if extra.get(t)=="FAILED"]
            if set(result["FAIL_TO_PASS"]["success"]) & set(failed):
                raise ValueError("Conflicting target evidence for "+key)
            entry["target_repeat"]=dict(failed=failed,sha256=sha256(supplemental.read_bytes()).hexdigest())
        if entry["FAIL_TO_PASS"]["missing"] or entry["PASS_TO_PASS"]["missing"]:
            # A failing required check disproves resolution. Never infer success
            # from a partial suite, or label this as complete Live coverage.
            if not entry.get("target_repeat",{}).get("failed") or result["resolved"]:
                raise ValueError("No decisive grade for "+key)
            entry["basis"]="required_target_failure"
        grades[key]=entry
    return dict(revision=pinned,per_arm=dict(tasks=len(pairs),abstained=len(pairs)-len(grades),
                patches=len(grades),resolved=sum(r["resolved"] for r in grades.values())),grades=grades)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("harness",type=Path)
    args=cli.parse_args()
    print(json.dumps(report(args.folder,args.harness),indent=2,sort_keys=True))
