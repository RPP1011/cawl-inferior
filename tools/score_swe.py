"""After predictions are frozen, grade changed-file retrieval and invoke the local SWE harness."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import pyarrow.parquet as pq
from unidiff import PatchSet
from benchmark_swe import DATA, DIGEST


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def grade(output):
    output = output.resolve()
    predictions = read(output/"predictions.jsonl")
    traces = read(output/"trace.jsonl")
    if not predictions or [p["instance_id"] for p in predictions] != [t["instance_id"] for t in traces]:
        raise ValueError("Incomplete trace.")
    if sha256(DATA.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Wrong dataset.")
    rows = pq.read_table(DATA).to_pylist()
    ids = {p["instance_id"] for p in predictions}
    subset = [r for r in rows if r["instance_id"] in ids]
    if len(subset) != len(predictions) or len({p["model_name_or_path"] for p in predictions}) != 1:
        raise ValueError("Expected one model and exactly one prediction per instance.")
    summary = json.loads((output/"summary.json").read_text())
    summary["routes"] = dict(Counter(t["route"] for t in traces))
    if summary["mode"] == "repositories":
        expected = {row["repo"]:row["instance_id"] for row in reversed(rows)}
        if set(expected.values()) != ids:
            raise ValueError("Expected the first instance from each repository.")
        by_id = {t["instance_id"]: t for t in traces}
        ranks = {}
        for row in subset:
            trace = by_id[row["instance_id"]]
            if trace["base_commit"] != row["base_commit"]:
                raise ValueError("Wrong source snapshot.")
            changed = {f.path for f in PatchSet(row["patch"])}
            rank = next((i for i, path in enumerate(trace["ranked"], 1) if path in changed), None)
            ranks[row["instance_id"]] = rank
        summary["first_matching_rank"] = ranks
        summary["localization"] = {f"top_{n}":sum(r is not None and r<=n for r in ranks.values())
                                  for n in (1, 3, 5)}
    elif len(subset) != len(rows):
        raise ValueError("Expected the full baseline.")

    with TemporaryDirectory() as tmp:
        grading = Path(tmp)/"verified.json"
        grading.write_text(json.dumps(subset))
        command = [sys.executable, "-m", "swebench.harness.run_evaluation", "--dataset_name", str(grading),
                   "--split", "test", "--predictions_path", "predictions.jsonl", "--run_id", "verified",
                   "--max_workers", "1"]
        subprocess.run(command, cwd=output, check=True)
    report = json.loads((output/(predictions[0]["model_name_or_path"]+".verified.json")).read_text())
    summary["harness"] = {k:v for k,v in report.items() if k.endswith("_instances")}
    if report["error_instances"] or report["submitted_instances"] != len(predictions):
        raise ValueError("Inspect the harness reports before using this run.")
    (output/"evaluation.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    grade(parser.parse_args().output)
