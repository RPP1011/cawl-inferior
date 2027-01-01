"""An external dependency, predictive background and two counterexamples. No tools run."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def demo():
    s=Session()
    registration={"scan":{"parameters":[{"name":"item","from":"items","field":"id"}],"scope":"learned"}}

    def trial(key,item,before,after=None):
        data=dict(id=key,action="scan",arguments=dict(item=item),before=before)
        if after is None:
            data["applicable"]=False
        else:
            data["after"]=after
        return data

    samples=[trial("a","lamp",["ready lamp","open hub","tag red"],["done lamp","busy hub","tag red"]),
             trial("b","box",["ready box","open hub","tag blue"],["done box","busy hub","tag blue"]),
             trial("c","box",["open hub"])]
    first=s.submit({"world":{"actions":registration,"transitions":samples,"action_scope":"scan"}})
    def forecast(*facts):
        return s.submit({"world":{"predict_action":{"action":"scan","arguments":{"item":"folder"},
                                                    "before":["ready folder",*facts]}}})
    ambiguous=forecast()
    assert ambiguous["applicable"] is None and ambiguous["minimal_forecast"]["applicable"]
    closed=trial("d","lamp",["ready lamp"])
    revised=s.submit({"world":{"transitions":[closed],"action_scope":"scan"}})
    rejected=forecast()
    assert rejected["status"]=="rejected"
    unseen=forecast("open hub","tag green")
    assert unseen["estimated_after"]==["busy hub","done folder","tag green"]
    assert unseen["after"] is None
    unknown=forecast("open hub","alarm")
    assert unknown["after"] is None and "estimated_after" not in unknown
    teaching=[["review","scan"],["red","lamp"],["blue","box"],["review red","scan lamp"]]
    plan=s.submit({"context":{"teach":teaching,"observe":{"items":[{"id":"folder"}]}},
                   "procedure":{"instructions":"review folder","initial":["ready folder","open hub"]}})
    assert plan["answer"]==["scan folder"]
    change=trial("e","crate",["ready crate","open hub","tag green"],["done crate","busy hub"])
    last=s.submit({"world":{"transitions":[change],"action_scope":"scan"}})
    yellow=forecast("open hub","tag yellow")
    assert "estimated_after" not in yellow and yellow["after"] is None
    return dict(registration=registration,examples=samples,initial_scope=first,
                ready_but_hub_closed=ambiguous,rejection=closed,revised_scope=revised,
                corrected_decision=rejected,unseen_tag=unseen,unseen_predicate=unknown,
                teaching=teaching,procedure=plan["answer"],changed_tag=change,
                final_scope=last,withdrawn_estimate=yellow)


if __name__=="__main__":
    print(json.dumps(demo(),indent=2,sort_keys=True))
