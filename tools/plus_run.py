"""Freeze one unassisted Cawl reply per public prompt. This process has no grader inputs."""
import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import time


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def timeout(*_):
    raise TimeoutError


def function_names(text):
    try:
        return [node.name for node in ast.parse(text).body if isinstance(node,ast.FunctionDef)]
    except (SyntaxError,ValueError,RecursionError):
        return []


def check_engine(engine):
    """Catch late imports from another checkout, including new model modules."""
    source = engine.resolve()/"src"
    if Path(sys.path[0]).resolve()!=source:
        raise ValueError("Changed model import path")
    origins = {}
    for path in sorted(source.rglob("*.py")):
        parts = path.relative_to(source).with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1]=="__init__" else parts)
        module = sys.modules.get(name)
        if module is None:
            continue
        if Path(module.__file__).resolve()!=path:
            raise ValueError("Mixed model checkout for "+name)
        origins[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return origins


def run(engine,out,prompts=None,protocol=None,*,ranking=None):
    engine=engine.resolve()
    def git(*args):
        return subprocess.check_output(["git","-C",engine,*args],text=True).strip()
    if git("status","--porcelain","--","src"):
        raise ValueError("Commit model changes before running")
    commit=git("rev-parse","HEAD")
    sys.path.insert(0,str(engine/"src"))
    from solve import Session
    if prompts is None:
        from base_data import rows
        prompts=list(rows("humanevalplus",["task_id","prompt"]))
    if not prompts or (not protocol and len(prompts)!=164) or len({r["task_id"] for r in prompts})!=len(prompts):
        raise ValueError("Incomplete prompt set")
    check_engine(engine)
    out.mkdir(parents=True)
    signal.signal(signal.SIGALRM,timeout)
    counts=Counter()
    start=time.perf_counter()
    with (out/"predictions.jsonl").open("x") as preds,(out/"trace.jsonl").open("x") as log:
        for row in prompts:
            key,prompt=row["task_id"],row["prompt"]
            begin=time.perf_counter()
            try:
                signal.setitimer(signal.ITIMER_REAL,3)
                session=Session() if ranking is None else Session(ranking=ranking)
                reply=session.submit({"text":prompt})
                answer=str(reply["answer"])
                route=reply["source"]
                trace=reply.get("trace",{})
            except Exception as exc:
                answer,route,trace="","error/"+type(exc).__name__,{}
            finally:
                signal.setitimer(signal.ITIMER_REAL,0)
            elapsed=time.perf_counter()-begin
            expected=row.get("entry_point") or function_names(prompt)[-1]
            offered=expected in function_names(answer)
            counts[route]+=1
            counts["submitted" if offered else "abstained"]+=1
            # A nonempty comment keeps abstentions in the upstream pass@1 denominator.
            source=answer if offered else "# abstained"
            print(json.dumps(dict(task_id=key,solution=source)),file=preds)
            print(json.dumps(dict(task_id=key,prompt_sha256=digest(prompt),route=route,
                submitted=offered,reply_sha256=digest(answer),trace=trace,
                seconds=round(elapsed,6)),sort_keys=True),file=log)
    if git("rev-parse","HEAD")!=commit or git("status","--porcelain","--","src"):
        raise ValueError("Changed engine")
    record=dict(commit=commit,count=len(prompts),deadline_seconds=3,counts=dict(counts),
                elapsed=round(time.perf_counter()-start,4),
                hashes={p.name:digest(p.read_text()) for p in sorted(out.glob("*.jsonl"))})
    record["model_imports"] = check_engine(engine)
    if protocol:
        record["protocol"]=protocol
    (out/"inference.json").write_text(json.dumps(record,indent=2)+"\n")
    print(record)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("engine",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    run(args.engine,args.out)
