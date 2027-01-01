"""Generated contrast checks. Only this script's own expressions run in the disposable grader."""
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from causal_edits import laboratory
from solve import Session


def extra():
    return [dict(before=before,after=after,inputs=[dict(a=x,b=8) for x in (None,0,"",4)])
            for before,after in (("a and b","b if a is not None else a"),
                                 ("a if a else b","a if a is not None else b"))]


def generate(rng):
    """The first two rows per task are visible. Three other inputs are reserved."""
    for i in range(4):
        n=rng.randrange(20,1000)
        for op,expected in [("<","<="),("<=","<"),(">",">="),(">=",">")]:
            cases=[(n,n),(n,n+1),(n+7,n+7),(n+8,n+7),(-n,0)]
            yield "boundary",f"x {op} y",f"x {expected} y",cases
        cases=[(0,n),(None,n),("",-n),([3],n),(False,n+1)]
        yield "presence","x or y","x if x is not None else y",cases
        yield "mapping","x[y]","x.get(y)",[({},"q"),({"a":n},"a"),({"b":n},"c"),({"r":False},"r"),({"k":0},"k")]
        yield "length","len(x)","0 if x is None else len(x)",[(None,),([n],),([],),("abcdef",),({"p":n},)]
        yield "division","x / y","None if not y else x / y",[(n,0),(n,4),(-n,0),(n,2),(0,n)]
        yield "additional","x and y","x if x is None else y",cases
        yield "additional","x if x else y","y if x is None else x",cases


def execute(batch):
    # Independently check the rendered Python in a fresh process with no network.
    runner="""
import json,sys
result=[]
for source,name,cases in json.load(sys.stdin):
    env={}
    exec(source,env)
    rows=[]
    for args in cases:
        try: rows.append(dict(value=env[name](*args)))
        except Exception as ex: rows.append(dict(error=type(ex).__name__))
    result.append(rows)
print(json.dumps(result,sort_keys=True))
"""
    return json.loads(subprocess.check_output(["docker","run","--rm","-i","--network=none",
            "--read-only","--cap-drop=ALL","--memory=96m","--pids-limit=16","--user=65534:65534",
            "python:3.13-slim-bookworm","python3","-I","-S","-c",runner],
            input=json.dumps(batch).encode(),timeout=90))


def run():
    rng=random.Random(7821)
    tasks=[]
    for family,before,target,cases in generate(rng):
        f="f"+str(rng.randrange(10**8))
        a,b="items"+str(rng.randrange(1000)),"bound"+str(rng.randrange(1000))
        def function(expr):
            args=a if len(cases[0])==1 else a+", "+b
            return "def "+f+"("+args+"):\n    return "+expr.replace("x",a).replace("y",b)+"\n"
        tasks.append((family,function(before),function(target),f,cases))
    examples=execute([(target,f,cases[:2]) for _,_,target,f,cases in tasks])
    proposed=[]
    reports={}
    demo=None
    for arm in ("baseline","default","extended"):
        counts=Counter(tasks=0,proposed=0,verified=0,additional_verified=0,
                       missing_control_abstentions=0,conflict_abstentions=0)
        for i,(family,code,_,f,cases) in enumerate(tasks):
            first,second=[f"assert {f}{args!r} == {r['value']!r}"
                          for args,r in zip(cases[:2],examples[i])]
            issue=first+"\n"+second
            def predict(text):
                s=Session()
                if arm=="extended":
                    s.submit({"world":{"interventions":laboratory()+extra()}})
                return s.submit({"repair":dict(issue=text,files={"module.py":code},
                                                discover=True,causal=arm!="baseline")})
            counts["tasks"]+=1
            counts["missing_control_abstentions"]+=not predict(first)["answer"]
            counts["conflict_abstentions"]+=not predict(issue+"\nassert "+f+repr(cases[0])+" == 'conflict'")["answer"]
            reply=predict(issue)
            if reply["answer"]:
                counts["proposed"]+=1
                raw=code.encode()
                for e in reply["trace"]["changes"]:
                    raw=raw[:e["start"]]+e["inserted"].encode()+raw[e["end"]:]
                proposed.append((arm,i,raw.decode()))
                if arm=="extended" and family=="additional" and not demo:
                    demo=dict(source=code,issue=issue,patch=reply["answer"],trace=reply["trace"]["causality"])
        reports[arm]=counts
    # First expose the held-out cases after freezing every patch.
    answers=execute([(target,f,cases) for _,_,target,f,cases in tasks])
    actual=execute([(code,tasks[i][3],tasks[i][4]) for arm,i,code in proposed])
    for (arm,i,_),out in zip(proposed,actual,strict=True):
        if json.dumps(out,sort_keys=True)==json.dumps(answers[i],sort_keys=True):
            reports[arm]["verified"]+=1
            reports[arm]["additional_verified"]+=tasks[i][0]=="additional"
    return dict(arms=reports,demo=demo)


if __name__=="__main__":
    print(json.dumps(run(),indent=2,sort_keys=True))
