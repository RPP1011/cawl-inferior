"""Freeze matched SWE-bench Live predictions before reading any reference patches."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path

from benchmark_swe import Session, sources
from causal_data import live, REVISION, ROOT

ARMS=("baseline","causal")


def predict(row):
    key=row["instance_id"]
    files=sources(row,False)
    archive=ROOT/"data/swe-archives"/(row["base_commit"]+".tar.gz")
    digest=sha256(archive.read_bytes()).hexdigest()
    pair=[]
    for arm in ARMS:
        reply=Session().submit({"repair":dict(issue=row["problem_statement"],files=files,
                                               discover=True,causal=arm=="causal")})
        pred=dict(instance_id=key,model_name_or_path="cawl-"+arm,model_patch=reply["answer"] or "")
        trace=dict(instance_id=key,base_commit=row["base_commit"],revision=REVISION,
                   archive=digest,files=len(files),**reply["trace"])
        pair.append((pred,trace))
    if pair[0][1]["ranked"]!=pair[1][1]["ranked"]:
        raise ValueError("The two arms did not see the same files.")
    return pair


def run(folder,workers):
    rows=live(["problem_statement"])
    folder.mkdir(parents=True,exist_ok=False)
    with ExitStack() as stack:
        outputs=[]
        for arm in ARMS:
            path=folder/arm
            path.mkdir()
            outputs.append([stack.enter_context((path/name).open("x")) for name in ("predictions.jsonl","trace.jsonl")])
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i,pair in enumerate(pool.map(predict,rows),1):
                for destinations,result in zip(outputs,pair,strict=True):
                    for f,item in zip(destinations,result,strict=True):
                        print(json.dumps(item,sort_keys=True),file=f,flush=True)
                if i%10==0 or i==len(rows):
                    print(i,len(rows),flush=True)


def records(folder,arm):
    streams=[[json.loads(line) for line in (folder/arm/name).read_text().splitlines()]
             for name in ("predictions.jsonl","trace.jsonl")]
    data=list(zip(*streams,strict=True))
    for row,(pred,trace) in zip(live(),data,strict=True):
        if (row["instance_id"]!=pred["instance_id"] or row["instance_id"]!=trace["instance_id"]
                or row["base_commit"]!=trace["base_commit"] or trace["revision"]!=REVISION
                or pred["model_name_or_path"]!="cawl-"+arm):
            raise ValueError("Unexpected prediction identity.")
    return data


def score(folder):
    from unidiff import PatchSet
    baseline,causal=[records(folder,arm) for arm in ARMS]
    scores=Counter(tasks=len(baseline),patch_changes=0,added=0,top1=0,top5=0,
                   checked_issues=0,assertion_issues=0,compatible_errors=0)
    routes={k:Counter() for k in ARMS}
    pairs=[]
    for row,(old,a),(new,b) in zip(live(["patch"]),baseline,causal,strict=True):
        if a["archive"]!=b["archive"] or a["ranked"]!=b["ranked"]:
            raise ValueError("Unmatched pair.")
        target={f.path for f in PatchSet(row["patch"])}
        c=b.get("causality",{})
        hits={f"top{k}":int(bool(target.intersection(a["ranked"][:k]))) for k in (1,3,5)}
        scores.update(hits)
        scores.update(patch_changes=int(old["model_patch"]!=new["model_patch"]),
                      added=int(bool(new["model_patch"] and not old["model_patch"])),
                      entered=int(bool(c)),structural=int(bool(c.get("matched"))),
                      linked=int(bool(c.get("sites"))),assertion_issues=int(bool(c.get("assertions"))),
                      checked_issues=int(bool(c.get("checks"))),truncated=int(bool(c.get("truncated"))),
                      compatible_errors=int(any("possible_error" in s for s in c.get("sites",[]))))
        for arm,pred,log in zip(ARMS,(old,new),(a,b)):
            routes[arm][log["route"]]+=1
            scores[arm+"_patches"]+=int(bool(pred["model_patch"]))
            scores[arm+"_patch_file_hits"]+=int(log.get("path") in target)
        pairs.append(dict(instance_id=row["instance_id"],**hits,
                          patch_changed=old["model_patch"]!=new["model_patch"]))
    (folder/"overlap.jsonl").write_text("".join(json.dumps(r)+"\n" for r in pairs))
    return dict(scores=scores,routes=routes)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("--score",action="store_true")
    cli.add_argument("--workers",type=int,default=3)
    args=cli.parse_args()
    if args.score:
        print(json.dumps(score(args.folder),sort_keys=True,indent=2))
    else:
        run(args.folder,args.workers)
