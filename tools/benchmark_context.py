"""Chronological passive logs from Pyperplan. Cawl never controls the workload."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

from benchmark_procedures import tasks, Session

CUTS=(0,16,64,256)
SIZE=128


def log(key,task,*,symbols=False):
    rng=random.Random("context-v1/"+key)
    atoms=sorted(task.facts)
    rng.shuffle(atoms)
    names={fact:f"p{i}" for i,fact in enumerate(atoms)}
    operators=sorted(task.operators,key=lambda op:op.name)
    rng.shuffle(operators)
    def encode(state):
        return sorted(names[f] for f in state)
    state=task.initial_state
    records=[]
    for i in range(max(CUTS)+SIZE):
        valid=[n for n,op in enumerate(operators) if op.applicable(state)]
        if not valid:
            state=task.initial_state
            valid=[n for n,op in enumerate(operators) if op.applicable(state)]
        j=rng.choice(valid) if i%2==0 else rng.randrange(len(operators))
        op=operators[j]
        row=dict(action=f"a{j}",id=f"e{i}",before=encode(state))
        if op.applicable(state):
            state=op.apply(state)
            row["after"]=encode(state)
        else:
            row["applicable"]=False
        records.append(row)
    if symbols:
        return records,{v:k for k,v in names.items()},{f"a{i}":op.name for i,op in enumerate(operators)}
    return records


def forecast(history,queries,schemas=None):
    # Partition only by action ID. The grouping allows more than 64 distinct
    # operators without leaking demonstrations between unrelated signatures.
    examples=defaultdict(list)
    cache={}
    for row in history:
        examples[row["action"]].append(row)
        cache[row["action"],tuple(row["before"])]=row
    sessions={}
    for query in queries:
        name=query["action"]
        if name not in sessions:
            training=dict(actions={name:schemas[name] if schemas is not None else {}})
            if name in examples:
                training["transitions"]=examples[name]
            s=Session()
            s.submit({"world":training})
            sessions[name]=s
        result=sessions[name].submit({"world":{"predict_action":query}})
        seen=cache.get((name,tuple(query["before"])))
        yield dict(status=result["status"],answer=result["applicable"],after=result["after"],
                   evidence=result["evidence"],repeated=seen is not None,
                   lookup=seen["id"] if seen is not None else None)


def score(record,guess):
    applicable="after" in record
    answered=guess["answer"] is not None
    decision=guess["answer"]==applicable
    full=guess["answer"] is False or guess["after"] is not None
    exact=decision and (not applicable or guess["after"]==record["after"])
    return dict(total=1,positive=int(applicable),answered=int(answered),correct=int(decision),
                predicted=int(full),exact=int(exact),next_state=int(exact and applicable),
                lookup=int(guess["repeated"]),novel_exact=int(exact and not guess["repeated"]),
                conflicts=int(guess["status"]=="conflict"))


def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    totals={n:Counter() for n in CUTS}
    domains={}
    digest=sha256()
    with (folder/"log.jsonl").open("w") as stream,(folder/"predictions.jsonl").open("w") as output:
        for key,task in tasks(first=13,count=1):
            rows=log(key,task)
            for row in rows:
                line=json.dumps(dict(task=key,**row),sort_keys=True)+"\n"
                stream.write(line)
                digest.update(line.encode())
            targets=rows[max(CUTS):]
            queries=[dict(action=r["action"],before=r["before"]) for r in targets]
            counts=domains[key]={}
            for cutoff in CUTS:
                history=rows[:cutoff]
                guesses=list(forecast(history,queries))
                assert len(guesses)==SIZE
                counter=counts[cutoff]=Counter()
                for record,guess in zip(targets,guesses,strict=True):
                    assert all(int(i[1:])<cutoff for i in guess["evidence"])
                    if guess["repeated"]:
                        old=rows[int(guess["lookup"][1:])]
                        assert old["action"]==record["action"] and old["before"]==record["before"]
                        assert old.get("after")==record.get("after")
                    result=score(record,guess)
                    counter.update(result)
                    print(json.dumps(dict(task=key,id=record["id"],context=cutoff,
                                          prediction=guess,score=result),sort_keys=True),file=output)
                totals[cutoff].update(counter)
            print(key,dict(counts[max(CUTS)]),flush=True)
    report=dict(sha256=digest.hexdigest(),domains=domains,totals=totals)
    (folder/"scores.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    for n,row in totals.items():
        print(n,dict(row))


if __name__=="__main__":
    run(Path(sys.argv[1]))
