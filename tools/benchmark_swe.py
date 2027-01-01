"""SWE-bench Verified local predictions. Reference fixes and tests are excluded from inference."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import perf_counter
from urllib.request import urlopen

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from solve import Session

REVISION = "c104f840cc67f8b6eec6f759ebc8b2693d585d4a"
URL = ("https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/resolve/"
       + REVISION + "/data/test-00000-of-00001.parquet")
DIGEST = "a45b1fe4e2f0c8390b2b2938ac83e92ed5979000856808f3679c07812e9e6dcd"
DATA = ROOT/"data/swe-verified.parquet"


def dataset(download):
    if not DATA.is_file() and download:
        DATA.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(URL, timeout=60) as response:
            DATA.write_bytes(response.read())
    if sha256(DATA.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("SWE-bench Verified checksum mismatch.")
    rows = pq.read_table(DATA, columns=["instance_id", "repo", "base_commit", "problem_statement"]).to_pylist()
    if len({r["instance_id"] for r in rows}) != len(rows) or len(rows) != 500:
        raise ValueError("Unexpected test set.")
    return rows


def issue_only(problem):
    prompt = "Resolve this issue. Return only a unified git diff.\n\n"+problem
    result = Session().submit({"text": prompt})
    answer = str(result.get("answer") or "").strip()
    match = re.fullmatch(r"(?:`{3}diff\n)?((?:diff --git |--- a/).+?\n@@ .+?)(?:\n`{3})?", answer, re.S)
    return (match[1]+"\n" if match else ""), {"route": result["source"]}


def run(args):
    rows = dataset(args.download)
    output = args.output
    output.mkdir(exist_ok=True, parents=True)
    stats = Counter()
    start = perf_counter()
    with (output/"predictions.jsonl").open("w") as predictions, (output/"trace.jsonl").open("w") as log:
        for row in rows:
            problem = row["problem_statement"]
            patch, diagnostic = issue_only(problem)
            name = row["instance_id"]
            stats["attempts"] += 1
            stats["nonempty_patches"] += int(bool(patch))
            stats["over_context_limit"] += int(diagnostic.get("route") == "size")
            record = dict(instance_id=name, model_patch=patch, model_name_or_path="cawl-issue-only")
            print(json.dumps(record), file=predictions, flush=True)
            print(json.dumps(dict(instance_id=name, **diagnostic)), file=log, flush=True)
    summary = dict(revision=REVISION, mode="issue_only", seconds=round(perf_counter()-start, 3), **stats)
    (output/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download", action="store_true")
    run(parser.parse_args())
