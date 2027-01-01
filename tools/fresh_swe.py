"""Use all remaining Verified rows, excluding every previously attempted base repository task."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.request import urlopen

from benchmark_swe import ROOT, dataset, pq

PRIOR = ROOT / "benchmarks/source-results.json"
LITE = ROOT / "data/swe-lite.parquet"
LITE_REVISION = "6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2"
LITE_SHA256 = "7a21f37b8bc179c7db5beeb14e88ac538ba283455c776e6b2535bbfb6e3551b4"


def lite(download=False):
    # This group excludes even shared base revisions, so no prior checkout can reappear.
    verified = dataset(download)
    if download and not LITE.is_file():
        url = ("https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite/resolve/"
               + LITE_REVISION + "/data/test-00000-of-00001.parquet")
        with urlopen(url,timeout=90) as stream:
            LITE.write_bytes(stream.read())
    if sha256(LITE.read_bytes()).hexdigest() != LITE_SHA256:
        raise ValueError("Unexpected Lite snapshot.")
    old_ids = {r["instance_id"] for r in verified}
    old_revs = {r["base_commit"] for r in verified}
    rows = pq.read_table(LITE,columns=["instance_id","repo","base_commit","problem_statement"]).to_pylist()
    return [r for r in rows if r["instance_id"] not in old_ids and r["base_commit"] not in old_revs]


def fresh(download=False):
    old = {r["instance_id"] for r in json.loads(PRIOR.read_text())["trials"]}
    rows = [r for r in dataset(download) if r["instance_id"] not in old]
    if len(old) != 26 or len(rows) != 474:
        raise ValueError("The prior split changed.")
    return rows


def fetch(row):
    commit = row["base_commit"]
    target = ROOT / "data/swe-archives" / (commit + ".tar.gz")
    if target.exists():
        return True
    target.parent.mkdir(exist_ok=True)
    url = f'https://codeload.github.com/{row["repo"]}/tar.gz/{commit}'
    for attempt in range(3):
        try:
            with urlopen(url, timeout=100) as stream:
                data = stream.read()
                if not data.startswith(b"\x1f\x8b"):
                    raise ValueError("Not a compressed archive")
            tmp = target.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(target)
            return True
        except (OSError, ValueError) as exc:
            if attempt == 2:
                print(row["instance_id"], str(exc), flush=True)
                return False
            time.sleep(2**attempt)


def manifest(rows):
    return "".join(f'{r["instance_id"]} {r["base_commit"]}\n' for r in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--lite", action="store_true")
    args = parser.parse_args()
    rows = lite(args.download) if args.lite else fresh(args.download)
    print(len(rows), sha256(manifest(rows).encode()).hexdigest(), flush=True)
    if args.download:
        unique = {r["base_commit"]:r for r in rows}
        with ThreadPoolExecutor(max_workers=4) as workers:
            print("Archives",sum(workers.map(fetch, unique.values())), "of", len(unique))
