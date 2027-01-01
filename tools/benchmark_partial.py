"""Paired uncertain-goal trial. Supply an extracted pre-change src/solve.py for comparison."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from benchmark_procedures import Session, tasks, encode


def instance(task,key):
    spec,ops=encode(task,key,"original")
    all_goals=sorted(task.goals)
    optional=sorted(task.goals-task.initial_state)[:1]
    goals={True:all_goals,False:sorted(set(all_goals)-set(optional))}
    spec["goal"]=["finished task"]
    for answer,tag in ((True,"full"),(False,"partial")):
        spec["steps"].append(dict(name=tag,requires=[tag,*goals[answer]],adds=spec["goal"]))
    return spec,ops,goals,optional


def baseline(path,spec):
    checks={tag:{"program":{"from":tag,"op":"count"},"equals":1} for tag in ("full","partial")}
    request={"plan":{"name":"trial","create":dict(spec,checks=checks)}}
    response=subprocess.run([sys.executable,"-BS",str(path)],check=True,capture_output=True,
                            text=True,input=json.dumps(request)+"\n")
    result=json.loads(response.stdout)
    if "error" in result:
        return dict(error=result["error"])
    return dict(status=result["status"],steps=result["remaining"],
                alternatives=len(result.get("alternatives",[])))


def check(task,ops,goals,answer,steps):
    if not steps or steps[-1]!=("full" if answer else "partial"):
        return False
    state=task.initial_state
    for name in steps[:-1]:
        op=ops.get(name)
        if op is None or not op.applicable(state):
            return False
        state=op.apply(state)
    return set(goals[answer])<=state


def trial(key,task,old):
    spec,ops,goals,optional=instance(task,key)
    prior=baseline(old,spec)
    spec["questions"]={"full":{"otherwise":"partial","ask":"Are all goals required?"}}
    record=dict(task=key,optional=optional,baseline=prior,branches=[],passed=False)
    for answer in (False,True):
        s=Session()
        def ask(**data):
            return s.submit({"plan":dict(name="trial",**data)})
        def finish(name):
            attempt=ask(begin=name)["attempt"]
            return ask(complete=attempt,evidence="simulated")
        r=ask(create=spec)
        paths={c["when"]["full"]:c["steps"] for c in r.get("alternatives",[])}
        prefix=r["remaining"]
        record.update(prefix=prefix,forecasts=r.get("alternatives",[]),status=r["status"])
        if not all(check(task,ops,goals,b,paths.get(b)) for b in (True,False)):
            return record
        common=[]
        for a,b in zip(paths[True],paths[False]):
            if a!=b:
                break
            common.append(a)
        if prefix!=common or not r["next_question"]:
            return record
        previous=prior.get("steps",[])
        record["prior_off_prefix"]=bool(previous and previous[0] not in common[:1])
        state=task.initial_state
        for name in prefix:
            if name!=r["current"] or not ops[name].applicable(state):
                return record
            r=finish(name)
            state=ops[name].apply(state)
            if set(r["confirmed"])!=state:
                return record
        if r["status"]!="blocked" or r["current"] is not None:
            return record
        for tag in ("partial","full"):
            try:
                ask(begin=tag)
            except ValueError:
                continue
            return record
        r=ask(answer={"full":answer},evidence="simulated decision")
        route=prefix+r["remaining"]
        if not check(task,ops,goals,answer,route):
            return record
        for name in route[len(prefix):]:
            if r["current"]!=name:
                return record
            r=finish(name)
            if name in ops:
                state=ops[name].apply(state)
                if set(r["confirmed"])!=state:
                    return record
        if r["status"]!="complete" or set(r["confirmed"])!=state|{"finished task"}:
            return record
        record["branches"].append(dict(answer=answer,steps=route,original_actions=len(route)-1))
    record["passed"]=True
    return record


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    with args.out.open("x") as log:
        for key,task in tasks(9):
            if not key.endswith(("09","10")):
                continue
            try:
                result=trial(key,task,args.old)
            except ValueError as exc:
                result=dict(task=key,passed=False,error=str(exc))
            print(json.dumps(result,sort_keys=True),file=log,flush=True)
            print(key,result["passed"],result.get("status"),result.get("error",""),flush=True)
