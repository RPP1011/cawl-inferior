"""Compare paths over sourced claims with frozen passage predictions on the same questions."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from benchmark_wiki import DATA, SETS, Session, digest, evaluate, norm, rows


def predict(data, folder):
    for key in SETS:
        with (folder/(key+"-facts.jsonl")).open("x") as output:
            for i,row in enumerate(rows(data,key)):
                question = row["question"]
                session = Session()
                start = perf_counter()
                result = session.submit({"wiki":{"fact":question}})
                prediction = dict(index=i,question_hash=digest(question),answer=result["answer"],
                                  ms=1000*(perf_counter()-start),evidence=[],
                                  citations=result["evidence"],path=result["trace"]["path"])
                print(json.dumps(prediction),file=output)


def score(data, folder):
    summary = {}
    for key,spec in SETS.items():
        def read(mode):
            return list(map(json.loads,(folder/f"{key}-{mode}.jsonl").read_text().splitlines()))
        facts = read("facts")
        original = read("wiki")
        new = []
        improved = lost = 0
        dataset = rows(data,key,labels=True)
        for row, fact, passage in zip(dataset,facts,original,strict=True):
            if (fact["question_hash"],fact["index"])!=(passage["question_hash"],passage["index"]):
                raise ValueError("Mismatched rows")
            if fact["answer"]:
                if not fact["citations"]:
                    raise ValueError("An answer has no proof")
                refs = {norm(v) for v in row[spec[2]]} - {""}
                old, updated = (norm(x["answer"]) in refs for x in (passage,fact))
                improved += int(updated and not old)
                lost += int(old and not updated)
            new.append(fact if fact["answer"] else passage)
        result = {"gained":improved,"lost":lost,"parsed":sum(bool(r["path"]) for r in facts)}
        for mode,predictions in [("facts",facts),("passages",original),("facts_first",new)]:
            metrics = evaluate(zip(dataset,predictions,strict=True),spec[2])
            result[mode] = {k:metrics[k] for k in ["total","answered","exact","em_pct","token_f1_pct"]}
        summary[key]=result
    return summary


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["predict","score"])
    parser.add_argument("--data",type=Path,default=DATA)
    parser.add_argument("--output",type=Path,default=DATA/"wiki-run")
    args = parser.parse_args()
    if args.action=="predict":
        predict(args.data,args.output)
    else:
        print(json.dumps(score(args.data,args.output),indent=2))
