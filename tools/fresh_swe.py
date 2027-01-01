"""Use all remaining Verified rows, excluding every previously attempted base repository task."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.request import urlopen

from benchmark_swe import ROOT, dataset

PRIOR = ROOT / "benchmarks/source-results.json"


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
    args = parser.parse_args()
    rows = fresh(args.download)
    print(len(rows), sha256(manifest(rows).encode()).hexdigest(), flush=True)
    if args.download:
        unique = {r["base_commit"]:r for r in rows}
        with ThreadPoolExecutor(max_workers=4) as workers:
            print("Archives",sum(workers.map(fetch, unique.values())), "of", len(unique))
