"""Generate unassisted Cawl responses without passing scored references to Session."""
from itertools import islice
import json
from pathlib import Path
import signal
import sys
import tarfile
from time import perf_counter

from base_data import rows,verified,ROOT
sys.path.insert(0,str(ROOT/"src"))
from solve import Session

LANG = {"eng":"English","fra":"French","spa":"Spanish","deu":"German","ita":"Italian","por":"Portuguese"}
TAGS = dict(eng="EN",deu="DE",spa="ES",fra="FR",ita="IT",por="PT")


def flores():
    with tarfile.open(verified("flores.tar.gz")) as archive:
        names = {m.name.split("/")[-1]:m for m in archive if m.isfile()}
        return {(lang,split):archive.extractfile(names[lang+"_Latn."+split]).read().decode().splitlines()
                for lang in LANG for split in ["dev","devtest"]}


def prompts(task):
    if task=="humanevalplus":
        for row in rows(task,["task_id","prompt"]):
            yield row["task_id"],row["prompt"]
    elif task.startswith("math"):
        demo=""
        if task=="math":
            demo = "".join("Problem: "+r["problem"]+"\nSolution: "+r["solution"]+"\n\n"
                           for r in islice(rows("math_train",["problem","solution"]),4))
        for i,row in enumerate(rows("math",["problem"])):
            q = row["problem"]
            yield i,demo+"Problem: "+q+"\nSolution:" if demo else q
    elif task=="ruler":
        for i,row in enumerate(rows(task,["input","answer_prefix"])):
            yield i,row["input"]+row["answer_prefix"]
    else:
        style,src,dst = task.split("_")
        corpus = flores()
        if style=="flores":
            left,right = LANG[src]+": ","\n"+LANG[dst]+":"
        else:
            left,right=TAGS[src]+": "," "+TAGS[dst]+":"
        demo = "".join(left+corpus[src,"dev"][i]+right+" "+corpus[dst,"dev"][i]+"\n\n"
                       for i in range(5))
        for i,line in enumerate(corpus[src,"devtest"]):
            yield i,demo+left+line+right


def timeout(*_):
    raise TimeoutError


def generate(task,out):
    signal.signal(signal.SIGALRM, timeout)
    t = perf_counter()
    with (out/(task+".jsonl")).open("x") as f:
        for i,(key,prompt) in enumerate(prompts(task)):
            try:
                signal.setitimer(signal.ITIMER_REAL,3)
                r = Session().submit({"text":prompt})
                answer,route = str(r["answer"]),r["source"]
            except Exception as exc:
                answer,route = "","error/"+type(exc).__name__
            finally:
                signal.setitimer(signal.ITIMER_REAL,0)
            print(json.dumps(dict(key=key,chars=len(prompt),route=route,answer=answer)),file=f)
            if i%250==0:
                f.flush()
                print(task,i,round(perf_counter()-t,1),flush=True)
    print(task,i+1,round(perf_counter()-t,2),"complete",flush=True)


if __name__=="__main__":
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    for task in sys.argv[2:]:
        generate(task,out)
