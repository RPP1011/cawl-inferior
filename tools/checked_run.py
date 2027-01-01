"""Run each arm in a separate process, with a fresh Cawl session per issue."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from checked_data import ROOT, tasks


def setup(folder):
    sys.path.insert(0,str(folder/"src"))
    import solve
    import benchmark_swe
    sys.path.insert(0,str(folder/"src"))
    if Path(solve.__file__).resolve()!=folder/"src/solve.py":
        raise ValueError("Wrong solver import")


def predict(row):
    from solve import Session
    from benchmark_swe import sources
    files=sources(row,False)
    archive=ROOT/"data/swe-archives"/(row["base_commit"]+".tar.gz")
    reply=Session().submit({"repair":dict(issue=row["problem_statement"],files=files,
                                          discover=True,causal=True)})
    trace=dict(instance_id=row["instance_id"],base_commit=row["base_commit"],
               archive=sha256(archive.read_bytes()).hexdigest(),files=len(files),**reply["trace"])
    return reply["answer"] or "",trace


def run(args):
    engine=args.engine.resolve()
    revision=subprocess.check_output(["git","-C",engine,"rev-parse","HEAD"],text=True).strip()
    arm="prior" if revision.startswith("75a1685") else "checked"
    folder=args.folder/arm
    inputs=tasks(["problem_statement"],args.demo,args.followup)
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"commit").write_text(revision+"\n")
    with (folder/"predictions.jsonl").open("x") as pred,(folder/"trace.jsonl").open("x") as trace:
        with ProcessPoolExecutor(args.workers,initializer=setup,initargs=(engine,)) as pool:
            for i,(patch,r) in enumerate(pool.map(predict,inputs),1):
                p=dict(instance_id=r["instance_id"],model_name_or_path="cawl-"+arm,model_patch=patch)
                print(json.dumps(p,sort_keys=True),file=pred,flush=True)
                print(json.dumps(r,sort_keys=True),file=trace,flush=True)
                if i%10==0 or i==len(inputs):
                    print(i,len(inputs),flush=True)


def pairs(folder,demo=False,supplement=False):
    def read(name):
        return [json.loads(s) for s in (folder/name).read_text().splitlines()]
    data=[read(a+"/"+f+".jsonl") for a in ("prior","checked") for f in ("predictions","trace")]
    for row,p,a,q,b in zip(tasks(demo=demo,supplement=supplement),*data,strict=True):
        key=row["instance_id"]
        if (any(x["instance_id"]!=key for x in (p,a,q,b)) or p["model_name_or_path"]!="cawl-prior"
                or q["model_name_or_path"]!="cawl-checked" or a["base_commit"]!=row["base_commit"]
                or any(a[k]!=b[k] for k in ("ranked","base_commit","archive","files"))):
            raise ValueError("Unpaired input for "+key)
        yield key,p,a,q,b


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("--engine",type=Path,default=ROOT)
    cli.add_argument("--demo",action="store_true")
    cli.add_argument("--followup",action="store_true")
    cli.add_argument("--workers",type=int,default=3)
    run(cli.parse_args())
