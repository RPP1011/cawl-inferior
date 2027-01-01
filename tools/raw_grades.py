"""Verify identical paired patches, then regrade patched and optional control logs."""
from hashlib import sha256
import argparse
import json
from pathlib import Path

from grade_source import load, pq
from raw_data import DEV
from recheck_grades import recheck


def results(report):
    return dict(resolved=report["resolved"], **{
        kind:{k:len(v) for k,v in report["tests_status"][kind].items()}
        for kind in ("FAIL_TO_PASS","PASS_TO_PASS")})


def verify(folder, controls=None):
    from swebench.harness.grading import get_eval_report
    from swebench.harness.test_spec.test_spec import make_test_spec
    old, new = (folder/name for name in ("baseline","discovery"))
    payload = (new/"predictions.jsonl").read_bytes()
    if (old/"predictions.jsonl").read_bytes()!=payload:
        raise ValueError("Run and grade the two arms independently when predictions differ.")
    pairs = list(zip(load(old), load(new), strict=True))
    digests = recheck(new)
    checked = {}
    for (pred, baseline), (_, trace) in pairs:
        key = pred["instance_id"]
        if trace["archive"]!=baseline["archive"] or trace["cohort"]!="dev":
            raise ValueError("Expected paired development inputs.")
        if not pred["model_patch"]:
            continue
        root = new/"cases"/key/"logs/run_evaluation/verified/cawl-source"/key
        report = json.loads((root/"report.json").read_text())[key]
        if not report["patch_successfully_applied"]:
            raise ValueError("Patch did not apply.")
        path = trace["path"]
        record = dict(path=path, rule=trace["route"],
                      ranks=[row["ranked"].index(path)+1 for row in (baseline,trace)],
                      patch_sha256=sha256(pred["model_patch"].encode()).hexdigest(),
                      output_sha256=digests[key], **results(report))
        if controls is not None and record["resolved"]:
            control = controls/key
            row, = pq.read_table(DEV,filters=[("instance_id","=",key)]).to_pylist()
            spec = make_test_spec(row,namespace="swebench")
            if (control/"eval.sh").read_bytes()!=(root/"eval.sh").read_bytes():
                raise ValueError("Control and patch checks differ.")
            log = control/"test_output.txt"
            empty = dict(pred,model_name_or_path="unpatched",model_patch="")
            rerun = get_eval_report(spec,empty,log,True)
            if rerun!=json.loads((control/"report.json").read_text()):
                raise ValueError("Control log is inconsistent with saved report.")
            record["unpatched"] = dict(output_sha256=sha256(log.read_bytes()).hexdigest(),
                                       **results(rerun[key]))
        checked[key] = record
    return dict(identical_predictions_sha256=sha256(payload).hexdigest(),
                per_arm=dict(tasks=len(pairs),attempted=len(checked),
                             abstained=len(pairs)-len(checked),
                             solved=sum(t["resolved"] for t in checked.values())),
                grades=checked)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path)
    cli.add_argument("--controls",type=Path)
    args=cli.parse_args()
    print(json.dumps(verify(args.directory,args.controls),indent=2,sort_keys=True))
