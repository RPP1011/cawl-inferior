"""Synthetic contrasts. Swap the inputs behind unchanged instructions."""
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"src"),str(ROOT)]
from solve import Session
from tools.terminal_io import dispatch


def trial(files,question,expected,enabled):
    with TemporaryDirectory() as folder:
        root=Path(folder)
        for path,data in files.items():
            (root/Path(path).name).write_text(data)
        s=Session()
        if enabled:
            s.submit({"world":{"raw":{"terminal":"\n".join(files),"files":files}}})
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            r=s.submit({"terminal":question,"discover":enabled})
            while r.get("tool_calls"):
                call,=r["tool_calls"]
                fn=call["function"]
                value=dispatch(fd,fn["name"],json.loads(fn["arguments"]))
                r=s.submit({"role":"tool","tool_call_id":call["id"],"content":value})
        finally:
            os.close(fd)
        out=root/"result.json"
        if expected is None:
            return r["status"]=="stopped" and not out.exists()
        return r["status"]=="verified" and json.loads(out.read_text())==expected


def run():
    rng=random.Random(381)
    report={}
    for enabled in (False,True):
        counts=Counter(requests=0,exact=0,ambiguous=0,declined_ambiguous=0)
        for i in range(16):
            field="metric"+str(i)
            request=f"Convert the CSV with {field} to JSON and save to result.json"
            for side in (0,1,None):
                files={}
                expected=None
                for index,name in enumerate(("left","right")):
                    key=field if index==side or side is None else "other"
                    number=100*i+index
                    files[f"/app/{name}.csv"]=f"id,{key}\nx,{number}\ny,{number+1}\n"
                    if index==side:
                        expected=[{"id":"x",field:number},{"id":"y",field:number+1}]
                passed=trial(files,request,expected,enabled)
                if side is None:
                    counts.update(ambiguous=1,declined_ambiguous=int(passed))
                else:
                    counts.update(requests=1,exact=int(passed))
        report["discovery" if enabled else "baseline"]=counts

    # Independently generated literal names, with one projection held out.
    hits=0
    for _ in range(32):
        op="op"+str(rng.randrange(1000000))
        pairs=[(f"i{i}",f"v{rng.randrange(1000000)}") for i in range(3)]
        observations="\n".join(f"{a} {op} {b}" for a,b in pairs)
        response=Session().submit({"world":{"raw":{"terminal":observations},"collection":"raw_relations"}})
        edges=[(r["subject"],r["object"]) for r in response["rows"] if r["relation"]==op]
        hits+=edges==pairs
    report["terminal_templates"]=dict(groups=32,all_pairs_correct=hits)
    return report


if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
