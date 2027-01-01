"""A worked example. No replacement code is supplied to the learner."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def demo():
    experiment={"before":"a - b","examples":[
        {"inputs":{"a":9,"b":0},"expect":9},
        {"inputs":{"a":9,"b":3},"expect":12},
        {"inputs":{"a":9,"b":-4},"expect":5},
        {"inputs":{"a":1,"b":0},"expect":1}]}
    s=Session()
    s.submit({"world":{"interventions":[experiment]}})
    problem={"issue":"assert total(40, 6) == 46\nassert total(20, 0) == 20",
             "files":{"cost.py":"def total(base, tax):\n    return base - tax\n"},
             "discover":True,"causal":True}
    reply=s.submit({"repair":problem})
    output=dict(demonstration=experiment,problem=problem,patch=reply["answer"])
    for name in ("causal_hypotheses","causal_rules","causal_trials","causal_sites","causal_checks"):
        output[name]=s.submit({"world":{"collection":name}})["rows"]
    return output


if __name__=="__main__":
    print(json.dumps(demo(),indent=2))
