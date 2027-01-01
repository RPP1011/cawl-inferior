"""SWE-bench Verified local predictions. Reference fixes and tests are excluded from inference."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile
from time import perf_counter
from urllib.request import urlopen

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from solve import Session
from repository import admissible, propose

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


def sources(row, download):
    """Read regular files in memory. Never extract archives or import target repositories."""
    commit = row["base_commit"]
    path = ROOT/"data/swe-archives"/(commit+".tar.gz")
    if not path.exists() and download:
        url = "https://codeload.github.com/"+row["repo"]+"/tar.gz/"+commit
        path.parent.mkdir(exist_ok=True)
        with urlopen(url, timeout=90) as response:
            path.write_bytes(response.read())
    files = {}
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            if not entry.isfile() or entry.size > 2_000_000:
                continue
            root, _, name = entry.name.partition("/")
            if not root.endswith("-"+commit):
                raise ValueError("Archive does not match base revision.")
            if admissible(name):
                try:
                    files[name] = archive.extractfile(entry).read().decode("utf8")
                except UnicodeDecodeError:
                    continue
    if not files:
        raise ValueError("No Python files in snapshot.")
    return files


def run(args):
    rows = dataset(args.download)
    if args.repositories:
        seen = set()
        selected = []
        for row in rows:
            if row["repo"] not in seen:
                selected.append(row)
                seen.add(row["repo"])
        rows = selected
    mode = "repositories" if args.repositories else "issue_only"
    output = args.output
    output.mkdir(exist_ok=True, parents=True)
    stats = Counter()
    start = perf_counter()
    with (output/"predictions.jsonl").open("w") as predictions, (output/"trace.jsonl").open("w") as log:
        for row in rows:
            problem = row["problem_statement"]
            if args.repositories:
                files = sources(row, args.download)
                patch, diagnostic = propose(Session(), problem, files)
                diagnostic.update(base_commit=row["base_commit"], files=len(files))
            else:
                patch, diagnostic = issue_only(problem)
            name = row["instance_id"]
            stats["attempts"] += 1
            stats["nonempty_patches"] += int(bool(patch))
            stats["over_context_limit"] += int(diagnostic.get("route") == "size")
            record = dict(instance_id=name, model_patch=patch, model_name_or_path="cawl-"+mode.replace("_","-"))
            print(json.dumps(record), file=predictions, flush=True)
            print(json.dumps(dict(instance_id=name, **diagnostic)), file=log, flush=True)
    summary = dict(revision=REVISION, mode=mode, seconds=round(perf_counter()-start, 3), **stats)
    (output/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--repositories", action="store_true", help="First issue per repository with base source.")
    run(parser.parse_args())
