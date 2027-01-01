"""Run the official harness on each nonempty prediction. Never feed grading data to Cawl."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmark_swe import DATA, dataset, pq
from source_trials import cohorts


def load(directory):
    predictions, traces = [[json.loads(line) for line in (directory/name).read_text().splitlines()]
                           for name in ("predictions.jsonl","trace.jsonl")]
    groups = {t["cohort"] for t in traces}
    if groups=={"dev"}:
        from raw_data import dev, DEV_REVISION
        if any(t["revision"]!=DEV_REVISION for t in traces):
            raise ValueError("Incorrect development snapshot.")
        original={r["instance_id"]:("dev",r["base_commit"]) for r in dev()}
    elif groups in ({"fresh"}, {"lite"}):
        from fresh_swe import fresh, lite, LITE_REVISION
        from benchmark_swe import REVISION
        rows, revision = (lite(),LITE_REVISION) if groups=={"lite"} else (fresh(),REVISION)
        if any(t["revision"] != revision for t in traces):
            raise ValueError("Incorrect benchmark snapshot.")
        original = {r["instance_id"]:(next(iter(groups)),r["base_commit"]) for r in rows}
    else:
        original = {r["instance_id"]:(group,r["base_commit"]) for group,r in cohorts(dataset(False))}
    ids = [p["instance_id"] for p in predictions]
    if (not ids or ids != [t["instance_id"] for t in traces] or len(ids) != len(set(ids))
            or any(original.get(t["instance_id"]) != (t["cohort"], t["base_commit"]) for t in traces)
            or any(p["model_name_or_path"] != "cawl-source" for p in predictions)):
        raise ValueError("Predictions, source traces and benchmark revisions disagree.")
    if set(ids) != {key for key,(group,_) in original.items() if group in groups}:
        raise ValueError("Missing trials from a frozen cohort.")
    return list(zip(predictions, traces))


def grade(directory, prediction, namespace, cohort="development"):
    from fresh_swe import LITE
    key = prediction["instance_id"]
    folder = directory/"cases"/key
    folder.mkdir(exist_ok=True, parents=True)
    saved = folder/"predictions.jsonl"
    if saved.exists() and json.loads(saved.read_text()) != prediction:
        raise ValueError("Refusing to reuse logs for a different prediction.")
    saved.write_text(json.dumps(prediction)+"\n")
    with TemporaryDirectory() as tmp:
        grading = Path(tmp)/"verified.json"
        from raw_data import DEV
        rows = pq.read_table({"lite":LITE,"dev":DEV}.get(cohort,DATA), filters=[("instance_id", "=", key)]).to_pylist()
        if len(rows) != 1:
            raise ValueError("Missing grader.")
        grading.write_text(json.dumps(rows))
        command = [sys.executable, "-m", "swebench.harness.run_evaluation",
                   "--dataset_name", str(grading), "--predictions_path", saved.name,
                   "--namespace", namespace, "--cache_level", "instance", "--run_id", "verified", "--max_workers", "1"]
        subprocess.run(command, cwd=folder, check=True)


def summarize(directory, records):
    result, stats = [], {}
    for prediction, trace in records:
        key, group = trace["instance_id"], trace["cohort"]
        entry = dict(instance_id=key, cohort=group, rule=trace["route"], status="empty")
        entry["patch_sha256"] = sha256(prediction["model_patch"].encode()).hexdigest()
        count = stats.setdefault(group, Counter(attempts=0, patches=0, completed=0, resolved=0))
        count["attempts"] += 1
        if prediction["model_patch"]:
            count["patches"] += 1
            entry["status"] = "ungraded"
            folder = directory/"cases"/key
            report = folder/"logs/run_evaluation/verified/cawl-source"/key/"report.json"
            if report.is_file():
                if (json.loads((folder/"predictions.jsonl").read_text()) != prediction or
                        (report.parent/"patch.diff").read_bytes() != prediction["model_patch"].encode()):
                    raise ValueError("Patch mismatch.")
                data = json.loads(report.read_text())[key]
                if not data.get("patch_successfully_applied") or "tests_status" not in data:
                    raise ValueError("No completed test run.")
                entry["status"] = "resolved" if data["resolved"] else "unresolved"
                entry["tests"] = {k:{side:len(items) for side,items in checks.items()}
                                  for k,checks in data["tests_status"].items()}
                count["completed"] += 1
                count["resolved"] += int(data["resolved"])
        result.append(entry)
    report = dict(stats=stats, trials=result)
    (directory/"grades.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(stats))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--namespace", default="swebench")
    parser.add_argument("--instance")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    records = load(args.directory)
    if args.instance and args.instance not in {p["instance_id"] for p,_ in records if p["model_patch"]}:
        parser.error("Expected an instance with a nonempty patch.")
    if not args.summary_only:
        for pred, trace in records:
            if pred["model_patch"] and (not args.instance or pred["instance_id"] == args.instance):
                grade(args.directory, pred, args.namespace, trace["cohort"])
    summarize(args.directory, records)
