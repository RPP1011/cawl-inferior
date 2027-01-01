"""Assemble independently learned rules, solve with Cawl, replay in Pyperplan."""
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

from benchmark_procedures import tasks, Session
from benchmark_semantics import assess


def trial(key,task):
    atoms=sorted(task.facts)
    random.Random("task/"+key).shuffle(atoms)
    names={x:f"x{i}" for i,x in enumerate(atoms)}
    def encode(state):
        return sorted(names[x] for x in state)
    ops={f"a{i}":op for i,op in enumerate(sorted(task.operators,key=lambda op:op.name))}
    problem=dict(initial=encode(task.initial_state),goal=encode(task.goals))
    queries=samples=0
    learning=[]
    missing=[]
    for alias,op in ops.items():
        rules,n,m=assess(key,task,op,alias,shared_names=names)
        queries+=n
        samples+=m
        if rules is not None:
            learning.append(dict(name=alias,**rules))
        else:
            missing.append(alias)

    def solve(steps):
        if len(steps)!=len(ops):
            return dict(status="unlearned",passed=False)
        try:
            result=Session().submit({"procedure":dict(problem,steps=steps)})
        except ValueError as exc:
            return dict(status="error",error=str(exc),passed=False)
        path=result["answer"]
        state=task.initial_state
        valid=path is not None
        for name in path or []:
            operator=ops[name]
            if not operator.applicable(state):
                valid=False
                break
            state=operator.apply(state)
        return dict(status=result["status"],states=result["trace"]["states"],
                    trace=[ops[a].name for a in path or []],
                    passed=valid and task.goal_reached(state))

    learned=solve(learning)
    # Only after predicting the plan, open the real operators for the control.
    oracle=[dict(name=name,requires=encode(op.preconditions),adds=encode(op.add_effects),
                 removes=encode(op.del_effects-op.add_effects)) for name,op in ops.items()]
    control=solve(oracle)
    def canonical(action):
        # Re-adding a fact that is already required is observationally redundant.
        return dict(action,adds=sorted(set(action["adds"])-set(action["requires"])))
    rule_hash=sha256(json.dumps(learning,sort_keys=True).encode()).hexdigest()
    correct=sum(canonical(rule)==canonical(oracle[int(rule["name"][1:])]) for rule in learning)
    return dict(task=key,operators=len(ops),queries=queries,samples=samples,missing=missing,
                correct=correct,sha256=rule_hash,learned=learned,control=control)


if __name__=="__main__":
    with Path(sys.argv[1]).open("x") as log:
        for key,task in tasks(12,count=1):
            row=trial(key,task)
            print(json.dumps(row,sort_keys=True),file=log,flush=True)
            print(key,row["operators"],row["correct"],row["learned"]["status"],row["control"]["status"],
                  row["learned"]["passed"],flush=True)
