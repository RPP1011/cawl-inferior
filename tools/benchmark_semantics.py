"""Learn effects from black-box Pyperplan queries and check unseen states."""
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

from benchmark_procedures import tasks, Session


def assess(key, task, op, index, *, shared_names=None):
    rng=random.Random(f"{key}/semantics/{index}")
    atoms=sorted(task.facts)
    rng.shuffle(atoms)
    names=shared_names if shared_names is not None else {x:f"x{i}" for i,x in enumerate(atoms)}
    def encode(state):
        return sorted(names[x] for x in state)
    probes=set()
    def succeeds(state):
        probes.add(state)
        return op.applicable(state)

    # With positive conjunctive preconditions one can remove entire groups
    # of irrelevant atoms. No precondition/effect fields are read.
    full=frozenset(atoms)
    minimal=full
    assert succeeds(full)
    stack=[atoms]
    while stack:
        group=stack.pop()
        candidate=minimal.difference(group)
        if succeeds(candidate):
            minimal=candidate
        elif len(group)>1:
            middle=len(group)//2
            stack.extend([group[:middle],group[middle:]])
    def observe(state):
        row=dict(id="probe"+str(len(samples)),action="alpha",before=encode(state))
        if succeeds(state):
            row["after"]=encode(op.apply(state))
        else:
            row["applicable"]=False
        samples.append(row)
    samples=[]
    observe(minimal)
    if full!=minimal:
        observe(full)
    for item in sorted(minimal):
        observe(minimal-{item})

    session=Session()
    response=session.submit({"world":{"actions":{"alpha":{}},"transitions":samples,
                                         "action_model":"alpha"}})
    learned=response["status"]=="learned"
    rules=response["rules"]
    if shared_names is not None:
        return rules if learned else None,len(probes),len(samples)
    required,adds,removes=(set(rules[k]) for k in ("requires","adds","removes"))
    matches,entire,positive=0,0,0
    cases=[]
    seen=set()
    for trial in range(100):
        # Half the evaluation states have all the necessary atoms by construction.
        for _ in range(1000):
            state=frozenset(x for x in atoms if rng.getrandbits(1))
            if trial%2:
                state|=minimal
            if state not in probes and state not in seen:
                break
        else:
            raise ValueError("Cannot generate enough distinct held-out states.")
        seen.add(state)
        test=set(encode(state))
        allowed=op.applicable(state)
        positive+=allowed
        guessed=required<=test
        correct=learned and allowed==guessed
        matches+=correct
        exact=correct and (not allowed or (test-removes)|adds==set(encode(op.apply(state))))
        entire+=exact
        cases.append(dict(hash=sha256(" ".join(sorted(test)).encode()).hexdigest(),
                          expected=allowed,predicted=guessed if learned else None,exact=exact))
    return dict(task=key,operator=op.name,atoms=len(atoms),queries=len(probes),training=len(samples),
                model=response,applicable=positive,applicability_correct=matches,
                exact=entire,n=len(cases),cases=cases)


if __name__=="__main__":
    with Path(sys.argv[1]).open("x") as file:
        for key,task in tasks(first=11,count=1):
            for i,op in enumerate(sorted(task.operators,key=lambda op:op.name)[:2]):
                try:
                    row=assess(key,task,op,i)
                except ValueError as exc:
                    row=dict(task=key,operator=op.name,n=100,error=str(exc),exact=0,applicability_correct=0)
                print(json.dumps(row,sort_keys=True),file=file,flush=True)
                print(key,i,row["exact"],row.get("error",""),flush=True)
