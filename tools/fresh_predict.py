"""Run each unattempted base revision in a new Cawl session, with no test or solution input."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import argparse
import json
from pathlib import Path
from time import sleep

from benchmark_swe import ROOT, Session, REVISION, sources
from fresh_swe import fresh, lite, manifest, LITE_REVISION

SPLIT = "7ca0bab4abf39d770ffddd1ee73b7656b1814074aa61d6a220b9a4776ddb6be8"
LITE_SPLIT = "233c5e9951a56354b34f497e4e66572a12fc626cc3b6c9b79dd57fcbb117a88b"


def predict(row):
    path = ROOT/"data/swe-archives"/(row["base_commit"]+".tar.gz")
    for _ in range(45):
        if path.exists():
            break
        sleep(2)
    files = sources(row, False)
    result = Session().submit({"repair":{"issue":row["problem_statement"], "files":files}})
    key = row["instance_id"]
    pred = dict(instance_id=key, model_name_or_path="cawl-source", model_patch=result["answer"] or "")
    trace = dict(instance_id=key, cohort="fresh", revision=REVISION, base_commit=row["base_commit"],
                 files=len(files), **result["trace"])
    return pred, trace


def run(output, workers, use_lite=False):
    rows = lite() if use_lite else fresh()
    if sha256(manifest(rows).encode()).hexdigest() != (LITE_SPLIT if use_lite else SPLIT):
        raise ValueError("Unexpected held-out revisions.")
    output.mkdir(parents=True, exist_ok=False)
    with (output/"predictions.jsonl").open("w") as preds, (output/"trace.jsonl").open("w") as traces:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i, (pred, trace) in enumerate(pool.map(predict, rows), 1):
                if use_lite:
                    trace.update(cohort="lite",revision=LITE_REVISION)
                print(json.dumps(pred), file=preds, flush=True)
                print(json.dumps(trace), file=traces, flush=True)
                if i % 10 == 0 or i == len(rows):
                    print(i, "of", len(rows), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--lite", action="store_true")
    args = parser.parse_args()
    run(args.output, args.workers, args.lite)
