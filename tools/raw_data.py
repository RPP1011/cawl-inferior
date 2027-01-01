"""Pinned fresh manifests. Download ordinary environment assets and original revisions."""
from concurrent.futures import ThreadPoolExecutor
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import sleep
from urllib.request import urlopen

from terminal_pilot import BASE

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/"benchmarks/raw"
DEV=ROOT/"data/swe-dev.parquet"
DEV_REVISION="e48e2bd1e9fecd5bbd641e9414ac59da9f2e69f6"


def retrieve(url,path):
    if path.exists():
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(4):
        try:
            with urlopen(url,timeout=90) as response:
                data=response.read()
            if not data:
                raise ValueError("Empty file")
            path.write_bytes(data)
            return
        except OSError:
            if attempt==3:
                raise
            sleep(2**attempt)


def dev(fields=()):
    import pyarrow.parquet as pq
    if sha256(DEV.read_bytes()).hexdigest()!="d758d54540aa4140d0274ed0cc93b8288aa6f323c3c603e2557e7666a47fc41b":
        raise ValueError("Unexpected SWE-bench development snapshot.")
    rows=pq.read_table(DEV,columns=["instance_id","base_commit","repo",*fields]).to_pylist()
    manifest="".join(f'{r["instance_id"]} {r["base_commit"]}\n' for r in rows)
    if manifest!=(MANIFEST/"swe-dev.txt").read_text():
        raise ValueError("Unexpected issue manifest.")
    return rows


def download_swe():
    from fresh_swe import fetch
    retrieve("https://huggingface.co/datasets/princeton-nlp/SWE-bench/resolve/"+DEV_REVISION+
             "/data/dev-00000-of-00001.parquet",DEV)
    commits={r["base_commit"]:r for r in dev()}
    with ThreadPoolExecutor(5) as workers:
        outcomes=list(workers.map(fetch,commits.values()))
    print("Retrieved",sum(outcomes),"of",len(commits),"archives")
    if not all(outcomes):
        raise RuntimeError("Some archives unavailable.")


def download_terminal(folder):
    tasks=json.loads((MANIFEST/"terminal-files.json").read_text())
    with ThreadPoolExecutor(5) as workers:
        jobs=[workers.submit(retrieve,BASE+task+"/"+f,folder/task/f)
              for task,files in tasks.items() for f in files]
        for job in jobs:
            job.result()


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--swe",action="store_true")
    cli.add_argument("--terminal",type=Path)
    args=cli.parse_args()
    if args.terminal:
        download_terminal(args.terminal)
    if args.swe:
        download_swe()
