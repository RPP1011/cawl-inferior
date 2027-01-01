"""Reproducible offline example. All training observations and receipts are fictional."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def demo():
    s=Session()
    training=[["review","scan"],["send","dispatch"],["red","lamp"],["blue","parcel"],
              ["review red","scan lamp"],["send blue","dispatch parcel"],
              ["send after review","scan dispatch"],["review after send","dispatch scan"],
              ["send red after review","scan dispatch lamp"],["send after review red","scan lamp dispatch"]]
    teaching=s.submit({"teach":training})
    if not teaching["accepted"]:
        raise ValueError(teaching)
    param={"name":"item","from":"inventory","field":"id"}
    actions={"scan":{"parameters":[param],"tool":"barcode"},
             "dispatch":{"parameters":[param]}}
    observations=[]
    for item in ("lamp","parcel"):
        def record(action,before,after=None):
            row=dict(id=f"observation{len(observations)+1}",action=action,
                     arguments=dict(item=item),before=before)
            if after is None:
                row["applicable"]=False
            else:
                row["after"]=after
            observations.append(row)
        record("scan",["new "+item],["checked "+item])
        record("scan",[])
        record("dispatch",["checked "+item,"approved"],["sent "+item,"approved"])
        record("dispatch",["approved"])
        record("dispatch",["checked "+item])

    # No prerequisites or effects are stipulated in the signatures.
    learned=s.submit({"world":{"actions":actions,"transitions":observations,
                               "observe":{"inventory":[{"id":"folder"}]}}})
    models={k:s.submit({"world":{"action_model":k}}) for k in learned["models"]}
    direct=s.submit({"procedure":{"goal":["sent folder"],"initial":["new folder","approved"],
                                  "use_actions":["dispatch","scan"]}})
    def plan(**kwargs):
        return s.submit({"plan":dict(name="shipment",**kwargs)})

    initial=plan(create={"instructions":"send folder after review folder","initial":["new folder"]})
    if initial["status"]!="blocked" or initial["needs"]!=["approved"]:
        raise ValueError(initial)
    answer=plan(answer={"approved":True},evidence="Simulated approval #42")
    if direct["answer"]!=answer["remaining"] or direct["answer"]!=["scan folder","dispatch folder"]:
        raise ValueError("Goal search and the taught instruction did not agree.")
    route=answer["remaining"]
    transitions=[]
    for step in route:
        started=plan(begin=step)
        done=plan(complete=started["attempt"],evidence="Simulated receipt for "+step)
        transitions.append(dict(action=step,before=started["confirmed"],after=done["confirmed"],
                                status=done["status"],basis=done["last_event"]["basis"]))
    if done["status"]!="complete" or "sent folder" not in done["confirmed"]:
        raise ValueError("Unmet goal.")
    return dict(teach=training,signatures=actions,observations=observations,models=models,
                reading=initial["reading"]["grammar"],question=initial["next_question"],
                goal_plan=direct["answer"],instruction_plan=route,proposed_tool=answer["proposed_tool"],
                transitions=transitions)


if __name__=="__main__":
    print(json.dumps(demo(),indent=2,ensure_ascii=False,sort_keys=True))
