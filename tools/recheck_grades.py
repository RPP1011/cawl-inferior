"""Re-run the installed SWE-bench grader on saved test output. No tests or predictions are rerun."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from grade_source import DATA, load, pq
from fresh_swe import LITE


def recheck(directory):
    from swebench.harness.grading import get_eval_report
    from swebench.harness.test_spec.test_spec import make_test_spec
    records = load(directory)
    digests = {}
    for pred, trace in records:
        if not pred["model_patch"]:
            continue
        key = pred["instance_id"]
        logs = directory/"cases"/key/"logs/run_evaluation/verified/cawl-source"/key
        from raw_data import DEV
        data = {"lite":LITE,"dev":DEV}.get(trace["cohort"],DATA)
        row, = pq.read_table(data, filters=[("instance_id","=",key)]).to_pylist()
        test = make_test_spec(row,namespace="swebench")
        if ((logs/"patch.diff").read_bytes()!=pred["model_patch"].encode() or
                (logs/"eval.sh").read_text()!=test.eval_script):
            raise ValueError("Changed test script or submitted patch for "+key)
        log = logs/"test_output.txt"
        saved = json.loads((logs/"report.json").read_text())
        report = get_eval_report(test,pred,log,True)
        if saved!=report or "tests_status" not in report[key]:
            raise ValueError("Missing or inconsistent grade for "+key)
        digests[key] = sha256(log.read_bytes()).hexdigest()
    return digests


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(recheck(parser.parse_args().directory), indent=2))
