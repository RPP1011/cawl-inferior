"""Compare learned relevance, supplied object scope, full agreement and inertia."""
from collections import Counter, defaultdict
import argparse
from hashlib import sha256
import json
from pathlib import Path

from benchmark_context import CUTS, SIZE, log, score, tasks, Session
from benchmark_context_roles import key_of, representations


MODES=("full","arguments","learned","inertia")


def bind(facts,args):
    slots={"$"+k:v for k,v in args.items()}
    return {" ".join(slots.get(x,x) for x in f.split()) for f in facts}


def train(history,schemas):
    """Build separate sessions once from the prefix only."""
    groups=defaultdict(list)
    for row in history:
        groups[row["action"]].append(row)
    sessions={}
    for name,rows in groups.items():
        for mode in MODES[:-1]:
            schema={"parameters":schemas[name]["parameters"]}
            if mode!="full":
                schema["scope"]=mode
            s=Session()
            s.submit({"world":{"actions":{name:schema},"transitions":rows}})
            sessions[mode,name]=s
    return sessions


def predict(sessions,query,followup=False):
    name=query["action"]
    predictions={}
    minimal=None
    for mode in MODES[:-1]:
        session=sessions.get((mode,name))
        if session is None:
            predictions[mode]=dict(answer=None,status="unknown",after=None,evidence=[])
            continue
        r=session.submit({"world":{"predict_action":query}})
        if mode=="learned":
            minimal=r.get("minimal_forecast")
        p=dict(answer=r["applicable"],status=r["status"],after=r["after"],evidence=r["evidence"])
        if "estimated_after" in r:
            assert mode=="learned" and p["after"] is None
            p.update(after=r["estimated_after"],assumptions=r["assumptions"])
        if r.get("uncertain"):
            p["uncertain"]=r["uncertain"]
        if r.get("reason"):
            p["reason"]=r["reason"]
        predictions[mode]=p
    plain=predictions["full"]
    learned=predictions["learned"]
    assert plain["answer"]==learned["answer"]
    if not learned.get("assumptions"):
        assert plain["after"]==learned["after"]
    baseline=dict(plain)
    if plain["answer"] is True:
        model=sessions["full",name].world.models[name]
        rules=model["rules"]
        args=query["arguments"]
        baseline["after"]=sorted((set(query["before"])-bind(rules["removes"],args))|bind(rules["adds"],args))
    predictions["inertia"]=baseline
    if followup:
        conditional=dict(learned)
        if minimal:
            assert learned["answer"] is None
            conditional=dict(minimal,answer=True,status="conditional",evidence=learned["evidence"])
        predictions["minimum"]=conditional
    return predictions


def grade(row,pred,repeat,unseen):
    result=score(row,dict(pred,repeated=repeat))
    estimated=bool(pred.get("assumptions"))
    return dict(result,errors=result["predicted"]-result["exact"],
                decision_errors=result["answered"]-result["correct"],
                unseen_action=int(unseen),unseen_action_exact=int(unseen and result["exact"]),
                estimated=int(estimated),estimated_exact=int(estimated and result["exact"]))


def run(folder,number=15):
    folder.mkdir(parents=True,exist_ok=False)
    digest=sha256()
    followup=number==16
    modes=(*MODES,"minimum") if followup else MODES
    totals={mode:{n:Counter() for n in CUTS} for mode in modes}
    scores={}
    with (folder/"log.jsonl").open("w") as events,(folder/"predictions.jsonl").open("w") as out,\
         (folder/"models.jsonl").open("w") as trace:
        for key,task in tasks(first=number,count=1):
            raw,facts,operators=log(key,task,symbols=True)
            schemas,convert=representations(facts,operators,True)
            for r in raw:
                line=json.dumps(dict(task=key,ground=r,encoded=convert(r)),sort_keys=True)+"\n"
                events.write(line)
                digest.update(line.encode())
            targets=raw[max(CUTS):]
            assert len(targets)==SIZE
            queries=[convert(dict(action=t["action"],before=t["before"])) for t in targets]
            scores[key]={}
            for n in CUTS:
                counts=scores[key][n]={mode:Counter() for mode in modes}
                prefix=raw[:n]
                sessions=train([convert(r) for r in prefix],schemas)
                known={r["action"] for r in prefix}
                lookup={key_of(r):r for r in prefix}
                for (mode,name),s in sessions.items():
                    if mode=="learned":
                        model=s.submit({"world":{"action_model":name}})
                        print(json.dumps(dict(task=key,context=n,model=model),sort_keys=True),file=trace)
                results=[predict(sessions,q,followup) for q in queries]
                for target,batch in zip(targets,results,strict=True):
                    ref=lookup.get(key_of(target))
                    if ref is not None:
                        assert ref.get("after")==target.get("after")
                    for mode,pred in batch.items():
                        assert all(int(x[1:])<n for x in pred["evidence"])
                        counts[mode].update(grade(convert(target),pred,ref is not None,target["action"] not in known))
                        if mode=="minimum":
                            extra=pred["status"]=="conditional"
                            counts[mode].update(extra=int(extra),
                                extra_rejected=int(extra and "after" not in target),
                                extra_unfinished=int(extra and pred["after"] is None))
                    print(json.dumps(dict(task=key,context=n,id=target["id"],predictions=batch),
                                     sort_keys=True),file=out)
                for mode,count in counts.items():
                    totals[mode][n].update(count)
            print(key,{m:c["exact"] for m,c in counts.items()},flush=True)
    report=dict(task=number,sha256=digest.hexdigest(),domains=scores,totals=totals)
    (folder/"scores.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    for mode in totals:
        print(mode,dict(totals[mode][max(CUTS)]))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Use assertions for benchmark runs.")
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("--task",type=int,choices=(15,16),default=15)
    args=cli.parse_args()
    run(args.folder,args.task)
