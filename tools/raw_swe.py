"""Run matched development revisions. Score locations only after both arms finish."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

from benchmark_swe import Session, sources
from raw_data import dev, DEV_REVISION, ROOT

ARMS=("baseline","discovery")


def predict(row):
    files=sources(row,False)
    key=row["instance_id"]
    digest=sha256((ROOT/"data/swe-archives"/(row["base_commit"]+".tar.gz")).read_bytes()).hexdigest()
    pair={}
    for arm in ARMS:
        request=dict(issue=row["problem_statement"],files=files,discover=arm=="discovery")
        reply=Session().submit({"repair":request})
        pred=dict(instance_id=key,model_name_or_path="cawl-source",model_patch=reply["answer"] or "")
        trace=dict(instance_id=key,cohort="dev",base_commit=row["base_commit"],revision=DEV_REVISION,
                   archive=digest,files=len(files),**reply["trace"])
        pair[arm]=(pred,trace)
    assert pair["baseline"][1]["ranked"]==pair["discovery"][1]["discovery"]["previous"]
    return pair


def run(folder,workers):
    from contextlib import ExitStack
    rows=dev(["problem_statement"])
    folder.mkdir(parents=True,exist_ok=False)
    with ExitStack() as stack:
        files={}
        for arm in ARMS:
            path=folder/arm
            path.mkdir()
            files[arm]=[stack.enter_context((path/name).open("x")) for name in ("predictions.jsonl","trace.jsonl")]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i,pair in enumerate(pool.map(predict,rows),1):
                for arm in ARMS:
                    for dest,item in zip(files[arm],pair[arm],strict=True):
                        print(json.dumps(item,sort_keys=True),file=dest,flush=True)
                if i%10==0 or i==len(rows):
                    print(i,len(rows),flush=True)


def score(folder):
    from unidiff import PatchSet
    from grade_source import load
    pairs=[load(folder/arm) for arm in ARMS]
    expected=dev(["patch"])
    totals={arm:Counter(tasks=0,top1=0,top3=0,top5=0,proposals=0,patch_file_hit=0) for arm in ARMS}
    paired=Counter()
    with (folder/"overlap.jsonl").open("w") as log:
        for truth,old,new in zip(expected,*pairs,strict=True):
            assert truth["instance_id"]==old[0]["instance_id"]==new[0]["instance_id"]
            assert old[1]["archive"]==new[1]["archive"]
            target={f.path for f in PatchSet(truth["patch"])}
            scores={}
            for arm,(pred,trace) in zip(ARMS,(old,new),strict=True):
                files=trace["ranked"]
                hit={f"top{k}":int(bool(target.intersection(files[:k]))) for k in (1,3,5)}
                scores[arm]=hit
                totals[arm].update(**hit,tasks=1,proposals=int(bool(pred["model_patch"])),
                                   patch_file_hit=int(trace.get("path") in target))
            for k in ("top1","top3","top5"):
                change=scores["discovery"][k]-scores["baseline"][k]
                paired[k+"_gains"]+=change>0
                paired[k+"_losses"]+=change<0
            paired["shortlist_changed"]+=old[1]["ranked"]!=new[1]["ranked"]
            paired["patch_changed"]+=old[0]["model_patch"]!=new[0]["model_patch"]
            graph=new[1]["discovery"]
            kinds={e["kind"] for edges in graph["anchors"].values() for e in edges}
            for kind in kinds:
                paired["used_"+kind]+=1
            print(json.dumps(dict(instance_id=truth["instance_id"],hits=scores,kinds=sorted(kinds))),file=log)
    report=json.dumps(dict(arms=totals,paired=paired),indent=2,sort_keys=True)
    (folder/"localization.json").write_text(report+"\n")
    print(report)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path)
    cli.add_argument("--score",action="store_true")
    cli.add_argument("--workers",type=int,default=3)
    args=cli.parse_args()
    if args.score:
        score(args.directory)
    else:
        run(args.directory,args.workers)
