"""Lock instruction-only predictions before comparing annotated task graphs."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from solve import Session
from reason import bag
import re

# Historical single-tool baseline frozen before the grammar migration.
GENERIC = bag("please calculate compute determine return retrieve provide information data "
              "function method lookup check show tell given value number list math api")
def _words(text):
    return bag(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)) - GENERIC


def _score(query, fn):
    name = _words(fn["name"])
    description = _words(fn.get("description", ""))
    shared = len(name & query)
    detail = len(description & query)
    if not shared and detail < 2:
        return 0
    return 3 * shared + detail + shared / max(1, len(name))

REVISION="d12764a8fa650f49f50507a02c3e707c71c67621"
DATA=ROOT/"data/taskbench"
DOMAINS=("dailylifeapis","huggingface","multimedia")
DIGESTS=json.loads((ROOT/"benchmarks/language/datasets.json").read_text())
DEV=20


def verify(download):
    for path,digest in DIGESTS.items():
        f=DATA/path
        if not f.is_file() and download:
            f.parent.mkdir(exist_ok=True,parents=True)
            url=f"https://huggingface.co/datasets/microsoft/Taskbench/resolve/{REVISION}/data_{path}"
            with urlopen(url,timeout=120) as stream:
                blob=stream.read()
            if sha256(blob).hexdigest()!=digest:
                raise ValueError("Unexpected download")
            f.write_bytes(blob)
        if sha256(f.read_bytes()).hexdigest()!=digest:
            raise ValueError("Wrong input file "+path)


def catalog(domain):
    raw=json.loads((DATA/domain/"tool_desc.json").read_text())
    return [dict(name=n["id"],description=n["desc"],inputs=n.get("input-type",[]),
                 outputs=n.get("output-type",[])) for n in raw["nodes"]]


def baseline(text,tools):
    query=_words(text)
    scores=[_score(query,t) for t in tools]
    if scores and max(scores)>0 and scores.count(max(scores))==1:
        return tools[scores.index(max(scores))]["name"]


def predict(text,tools):
    row=dict(baseline=baseline(text,tools),steps=[],links=[])
    try:
        result=Session().submit({"procedure":{"instructions":text,"catalog":tools}})
    except ValueError as exc:
        return dict(row,status="abstain",reason=str(exc))
    row["status"]=result["status"]
    if result["answer"] is not None:
        row["steps"]=result["answer"]
        row["links"]=[[l["source"],l["target"]] for l in result["reading"]["links"]]
        row["unmatched"]=len(result["reading"]["unmatched"])
    return row


def infer(out):
    with (out/"predictions.jsonl").open("x") as f:
        for domain in DOMAINS:
            tools=catalog(domain)
            inputs=pq.read_table(DATA/domain/"improved.parquet",columns=["instruction"]).slice(DEV)
            for i,item in enumerate(inputs.to_pylist(),DEV):
                result=predict(item["instruction"],tools)
                print(json.dumps(dict(domain=domain,row=i,**result),sort_keys=True),file=f)
            f.flush()
            print(domain,len(inputs),flush=True)
    digest=sha256((out/"predictions.jsonl").read_bytes()).hexdigest()
    (out/"predictions.sha256").write_text(digest+"\n")


def add(count,proposed,links,nodes,edges):
    count["n"]+=1
    count["proposed"]+=bool(proposed)
    count["exact_nodes"]+=nodes==proposed
    compatible=proposed==nodes and links==edges
    count["exact_graph"]+=compatible
    for key,pred,truth in [("nodes",proposed,nodes),("links",links,edges)]:
        if truth is None:
            count[key+"_malformed"]+=1
            continue
        count[key+"_tp"]+=len(pred&truth)
        count[key+"_fp"]+=len(pred-truth)
        count[key+"_fn"]+=len(truth-pred)
    return compatible


def summary(count):
    result={k:count[k] for k in ("n","proposed","exact_nodes","exact_graph")}
    def ratio(p,q):
        return round(100*p/q,4) if q else None
    for k in ("exact_nodes","exact_graph"):
        result[k+"_pct"]=ratio(count[k],count["n"])
    for key in ("nodes","links"):
        tp,fp,fn=(count[key+"_"+s] for s in ("tp","fp","fn"))
        result[key]=dict(tp=tp,fp=fp,fn=fn,malformed=count[key+"_malformed"],precision=ratio(tp,tp+fp),
                         recall=ratio(tp,tp+fn),f1=ratio(2*tp,2*tp+fp+fn))
    return result


def reference(raw,keys):
    """Nonstandard or numeric annotations cannot establish exact named matches."""
    try:
        rows=json.loads(raw)
        if not isinstance(rows,list) or any(not isinstance(x,dict) or
                any(not isinstance(x.get(k),str) for k in keys) for x in rows):
            return None
        return {x[keys[0]] for x in rows} if len(keys)==1 else {tuple(x[k] for k in keys) for x in rows}
    except (ValueError,TypeError):
        return None


def grade(out):
    file=out/"predictions.jsonl"
    digest=sha256(file.read_bytes()).hexdigest()
    if (out/"predictions.sha256").read_text().strip()!=digest:
        raise ValueError("Predictions changed.")
    totals={k:{g:Counter() for g in (*DOMAINS,"all","multi","single","unknown")} for k in ("reader","baseline")}
    status=Counter()
    with file.open() as stream,(out/"verdicts.jsonl").open("x") as log:
        for domain in DOMAINS:
            targets=pq.read_table(DATA/domain/"improved.parquet",columns=["tool_nodes","tool_links"]).slice(DEV)
            for i,item in enumerate(targets.to_pylist(),DEV):
                row=json.loads(next(stream))
                assert (domain,i)==(row["domain"],row["row"])
                status[row["status"]]+=1
                nodes=reference(item["tool_nodes"],["task"])
                edges=reference(item["tool_links"],["source","target"])
                steps=row["steps"]
                links=set(map(tuple,row["links"]))
                assert all(a in steps and b in steps and steps.index(a)<steps.index(b) for a,b in links)
                verdict=dict(domain=domain,row=i,nodes=len(nodes) if nodes is not None else None,
                             links=len(edges) if edges is not None else None)
                for group in (domain,"all","unknown" if nodes is None else "multi" if len(nodes)>1 else "single"):
                    verdict["reader"]=add(totals["reader"][group],set(steps),links,nodes,edges)
                    verdict["baseline"]=add(totals["baseline"][group],{row["baseline"]} if row["baseline"] else set(),
                                            set(),nodes,edges)
                print(json.dumps(verdict,sort_keys=True),file=log)
        assert not stream.read()
    report={k:{g:summary(c) for g,c in v.items()} for k,v in totals.items()}
    assert report["reader"]["all"]["n"]==17271
    report.update(status=dict(status),sha256=digest)
    (out/"scores.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    for method in totals:
        for group in totals[method]:
            row=report[method][group]
            print(method,group,row["n"],row["exact_graph"],row["exact_graph_pct"],row["nodes"]["f1"],row["links"]["f1"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("predict","grade"))
    parser.add_argument("out",type=Path)
    parser.add_argument("--download",action="store_true")
    args=parser.parse_args()
    verify(args.download)
    args.out.mkdir(parents=True,exist_ok=True)
    (infer if args.action=="predict" else grade)(args.out)
