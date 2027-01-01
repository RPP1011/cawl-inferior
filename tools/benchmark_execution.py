"""Separate inference and grading for the fixed QuixBugs JSON split."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

from execution_split import quix, ROOT
sys.path.insert(0,str(ROOT/"src"))
from solve import Session
from world_constraints import encode, violations
from world_execution import Sandbox, validate
from world_search import UNOBSERVED


def call_key(case):
    return encode([case["args"],case.get("kwargs",{})])


def predict(item):
    name,source,cases = item
    start = perf_counter()
    task = dict(source=source, cases=list({encode(c):c for c in cases}.values()))
    row = dict(task=name, visible=len(cases), distinct=len(task["cases"]), patch=None)
    try:
        trial = Session().submit({"experiment":task})
        trace = trial["trace"]
        row.update(patch=trial["answer"], status=trace["status"], tested=trace["tested"],
                   visible_failures=len(trace["failing"]))
        if trial["answer"]:
            row["rule"] = trace["patch"]["route"]
    except ValueError as exc:
        row.update(status="unsupported", reason=str(exc))
        trace = {}
    row["seconds"] = round(perf_counter()-start,3)
    return row,trace


def patched(source, diff):
    if not diff:
        return source["text"]
    # Grade the submitted diff, independently of the inference engine's byte offsets.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/source["path"]
        path.parent.mkdir()
        path.write_text(source["text"])
        subprocess.run(["git","apply","--whitespace=nowarn","-"],cwd=tmp,
                       input=diff.encode(),check=True)
        return path.read_text()


def grade(item):
    (name,source,cases), (key,_,shown), row = item
    assert name == key == row["task"]
    fixed = patched(source,row["patch"])
    exposed = {call_key(c) for c in shown}
    result = dict(task=name, held_out=len(cases), repeats=sum(call_key(c) in exposed for c in cases),
                  confirmed=False, fresh_failures=0, before=None, after=None)
    try:
        validate(fixed, source["focus"])
        with Sandbox() as box:
            def check(text,case):
                return violations(case,[],box.call(text,source["focus"],case))
            original = [check(source["text"],c) for c in cases]
            result["before"] = sum(bool(why) for why in original)
            result["fresh_failures"] = sum(bool(why) and why[0] not in UNOBSERVED
                                            and call_key(case) not in exposed
                                            for case,why in zip(cases,original))
            if row["patch"]:
                recheck = [check(fixed,c) for c in shown]
                changed = [check(fixed,c) for c in cases]
                result.update(visible_recheck=sum(map(bool,recheck)),after=sum(map(bool,changed)),
                              confirmed=bool(row["visible_failures"] and result["fresh_failures"]
                                             and not any(changed+recheck)))
    except ValueError as exc:
        result["error"] = str(exc)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("predict","grade"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers",type=int,default=2)
    args = parser.parse_args()
    out = args.directory
    out.mkdir(parents=True, exist_ok=True)
    predictions = out/"predictions.jsonl"
    digest = out/"predictions.sha256"
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        if args.action=="predict":
            with predictions.open("x") as f, (out/"trace.jsonl").open("x") as log:
                for i,(row,trace) in enumerate(pool.map(predict,quix()),1):
                    print(encode(row),file=f,flush=True)
                    print(encode(dict(task=row["task"],trace=trace)),file=log,flush=True)
                    print(i,"predicted",flush=True)
            digest.write_text(sha256(predictions.read_bytes()).hexdigest()+"\n")
        else:
            if sha256(predictions.read_bytes()).hexdigest()!=digest.read_text().strip():
                raise ValueError("Predictions have changed.")
            rows = [json.loads(line) for line in predictions.read_text().splitlines()]
            assert len(rows)==31
            jobs = zip(quix(hidden=True),quix(),rows,strict=True)
            with (out/"grades.jsonl").open("x") as f:
                for i,row in enumerate(pool.map(grade,jobs),1):
                    print(encode(row),file=f,flush=True)
                    print(i,"graded",flush=True)


if __name__=="__main__":
    main()

