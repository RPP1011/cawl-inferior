"""One-off grammar, hypothetical evidence and passive learning from simulated tool results."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def demo():
    s=Session()
    base=[["dax","inspect"],["mip","seal"],["zor","dispatch"]]
    readings=[]
    for example in ("seal inspect","inspect seal"):
        request={"context":{"teach":base+[["dax aba mip",example]]},"procedure":"zor aba dax"}
        answer=s.submit(request)
        readings.append(dict(request=request,plan=answer["answer"]))
    assert not s.notebook.examples
    assert [r["plan"] for r in readings]==[["inspect","dispatch"],["dispatch","inspect"]]

    # The host supplies only an interface and an observation contract.
    setup={"actions":{"scan":{"tool":"try_scan","parameters":[{"name":"item","from":"items","field":"id"}]}},
           "watch":{"scan":{"from":"items","fields":["available","scanned"],"outcome":"accepted"}}}
    s.submit({"world":setup})
    tool={"type":"function","function":{"name":"try_scan","parameters":{"type":"object",
          "properties":{"item":{"type":"string"}},"required":["item"]}}}
    trials=[]
    receipts={}
    def host(item,ready,accepted):
        start=dict(id=item,available=ready,scanned=False)
        s.submit({"world":{"observe":{"items":[start]}}})
        request=dict(tools=[tool],remember="items",text="/call try_scan "+json.dumps(dict(item=item)))
        call=s.submit(request)["tool_calls"][0]
        after=dict(id=item,available=ready and not accepted,scanned=accepted,accepted=accepted)
        result=s.submit(dict(role="tool",tool_call_id=call["id"],content=after))
        assert result["learning"]["status"]=="recorded"
        receipts[call["id"]]=f"receipt{len(receipts)+1}"
        trials.append(dict(before=start,call=call["function"],reply=after,learning=result["learning"]))

    host("lamp",True,True)
    host("crate",True,True)
    hypotheses=s.submit({"world":{"hypotheses":"scan"}})
    missing={"world":{"predict_action":{"action":"scan","arguments":{"item":"folder"},"before":[]}}}
    hypothetical={"transitions":[{"id":"what_if","action":"scan","arguments":{"item":"lamp"},
                                  "before":[],"applicable":False}]}
    before=s.submit(missing)
    temporary=s.submit(dict(missing,context=hypothetical))
    restored=s.submit(missing)
    assert before==restored and before["status"]=="unknown" and temporary["status"]=="rejected"

    host("lamp",False,False)
    actual=s.submit(missing)
    assert actual["status"]=="rejected" and "what_if" not in actual["evidence"]
    model=s.submit({"world":{"action_model":"scan"}})
    # Combine a new word, a new object and the session's acquired rule.
    context={"teach":[["review","scan"],["red","lamp"],["blue","crate"],["review red","scan lamp"]],
             "observe":{"items":[dict(id="folder",available=True,scanned=False)]}}
    plan={"name":"tryout","create":{"instructions":"review folder","initial":["available folder"]}}
    result=s.submit({"context":context,"plan":plan})
    assert result["remaining"]==["scan folder"] and not s.world.plans and not s.tools.pending
    assert not s.notebook.examples
    report=dict(grammar=readings,setup=setup,simulated_calls=trials,after_two_successes=hypotheses,
                query=missing,baseline=before,hypothetical=hypothetical,temporary=temporary,restored=restored,
                after_observed_rejection=actual,model=model,
                transfer=dict(context=context,plan=plan,proposed_tool=result["proposed_tool"],
                              remaining=result["remaining"],committed=result["context"]["committed"]))
    # Make random protocol IDs stable only in this printed trace.
    return normalize(report,receipts)


def normalize(value,receipts):
    if isinstance(value,dict):
        return {k:normalize(v,receipts) for k,v in value.items()}
    if isinstance(value,list):
        return [normalize(v,receipts) for v in value]
    return receipts.get(value,value)


if __name__=="__main__":
    print(json.dumps(demo(),indent=2,sort_keys=True))
