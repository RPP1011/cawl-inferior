"""Use Cawl's ordinary multiple-choice endpoint. Each call starts fresh."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import re
import signal
import sys
from time import perf_counter

from base_data import rows, ROOT
sys.path.insert(0,str(ROOT/"src"))
from solve import Session

NAMES = ["hellaswag","mmlupro","global_fr","global_es","global_it","global_de","global_pt",
         "arc_Easy","arc_Challenge","boolq"]


def clean(s):
    return re.sub(r"\[.*?\]","",s.strip().replace(" [title]",". ")).replace("  "," ").strip()


def sample(name,r):
    if name=="hellaswag":
        q = clean(r["activity_label"]+": "+r["ctx_a"]+" "+r["ctx_b"].capitalize())
        return q,list(map(clean,r["endings"])),int(r["label"])
    if name=="boolq":
        return r["passage"]+"\n"+r["question"].rstrip("?")+"?",["no","yes"],int(r["answer"])
    if name.startswith("arc_"):
        return r["question"],r["choices"]["text"],r["choices"]["label"].index(r["answerKey"])
    if name=="mmlupro":
        return r["question"],r["options"],r["answer_index"]
    return r["question"],[r["option_"+k] for k in "abcd"],"ABCD".index(r["answer"])


def timeout(*_):
    raise TimeoutError


def run(job):
    name,output = job
    signal.signal(signal.SIGALRM,timeout)
    start = perf_counter()
    correct = 0
    routes,picks = Counter(),Counter()
    first,uniform = 0,0
    with (output/(name+".jsonl")).open("x") as log:
        for i,row in enumerate(rows(name)):
            q,choices,gold = sample(name,row)
            if type(gold)!=int or not 0<=gold<len(choices):
                raise ValueError("Invalid answer key")
            try:
                signal.setitimer(signal.ITIMER_REAL,2)
                result = Session().submit({"question":q,"options":choices})
                picked,route = result["index"],result["source"]
            except Exception as exc:
                picked,route = None,"error/"+type(exc).__name__
            finally:
                signal.setitimer(signal.ITIMER_REAL,0)
            correct += picked==gold
            routes[route]+=1
            picks[str(picked)]+=1
            first += gold==0
            uniform += 1/len(choices)
            print(json.dumps(dict(row=i,prediction=picked,gold=gold,choices=len(choices),route=route)),file=log)
    report=dict(correct=correct,n=i+1,accuracy=round(100*correct/(i+1),4),first=first,
                uniform_pct=round(100*uniform/(i+1),4),routes=dict(routes),predictions=dict(picks),
                seconds=round(perf_counter()-start,3))
    (output/(name+".json")).write_text(json.dumps(report,indent=2)+"\n")
    print(name,report,flush=True)


if __name__=="__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(run,[(name,out) for name in (sys.argv[2:] or NAMES)]))
