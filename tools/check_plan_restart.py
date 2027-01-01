"""Replay Cawl actions under independent Pyperplan semantics through a restart."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmark_procedures import Session, encode, tasks


def replay(key,task,path):
    procedure,actions=encode(task,key,"original")
    session=Session(plan_db=path)

    def submit(**values):
        return session.submit({"plan":dict(name="trial",**values)})

    result=submit(create=procedure)
    state=task.initial_state
    checkpoint=result["total"]//2
    trace=[]
    recovered=False
    duplicate_denied=False
    for i in range(result["total"]):
        current=result["current"]
        action=actions[current]
        assert action.applicable(state)
        attempt=submit(begin=current)["attempt"]
        if i==checkpoint:
            session=Session(plan_db=path)
            resumed=session.submit({"text":"Where did we leave off?"})
            assert resumed["attempt"]==attempt and resumed["current"]==current
            assert resumed["completed"]==trace and resumed["status"]=="running"
            recovered=True
        state=action.apply(state)
        trace.append(current)
        result=submit(complete=attempt,evidence=f"simulated transition {i+1}")
        assert result["completed"]==trace and set(result["confirmed"])==state
        if i==checkpoint:
            try:
                submit(complete=attempt,evidence="delayed duplicate")
            except ValueError:
                duplicate_denied=True
            assert submit()["done"]==i+1
    loaded=Session(plan_db=path).submit({"plan":"trial"})
    valid=task.goal_reached(state) and loaded["status"]=="complete" and not loaded["remaining"]
    return dict(task=key,steps=len(trace),reopened_at=checkpoint+1,in_flight_recovered=recovered,
                duplicate_rejected=duplicate_denied,final_goal=valid,trace=trace)


if __name__=="__main__":
    with Path(sys.argv[1]).open("x") as log:
        for first in (1,5):
            for key,task in tasks(first):
                with TemporaryDirectory() as root:
                    row=replay(key,task,Path(root)/"progress.db")
                print(json.dumps(row,sort_keys=True),file=log,flush=True)
                print(key,row["steps"],row["final_goal"],flush=True)
