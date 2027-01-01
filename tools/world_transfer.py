"""Learn from two tiny worlds, then test a fixed program on derived SpatialEval tasks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def train():
    session = Session()
    frame = {"instances": [{"concept":"star","position":[1,0]}, {"concept":"box","position":[2,0]}]}
    setup = dict(scene=frame, facts="The star marks the depot. The box marks the port.",
                 observe={"loads":[{"item":"depot", "kg":1}]},
                 learn={"from":"loads", "where":[["item","left","port"]], "fields":["kg"]},
                 save="shipment", expect=1)
    first = session.submit({"world":setup})
    rows = [{"item":"depot","kg":3}, {"item":"port","kg":7}]
    second = session.submit({"world":dict(observe={"loads":rows}, learn="shipment", expect=3)})
    assert first["remaining"] == 4 and second["status"] == "identified"
    return second["program"]


def predict(program, scene, facts, weight):
    session = Session()
    session.submit({"world":dict(scene=scene, facts=facts) if facts else {"scene":scene}})
    if weight is not None:
        tool = {"type":"function", "function":{"name":"cargo"}}
        request = {"text":"/call cargo", "tools":[tool], "remember":"loads"}
        call, = session.submit(request)["tool_calls"]
        rows = [{"item":"parcel", "kg":weight}, {"item":"crate", "kg":11-weight}]
        session.submit({"role":"tool", "tool_call_id":call["id"], "content":rows})
    return session.submit({"world":{"program":program}})


def evaluate(program, cache):
    from benchmark_spatialeval import dataset, observe, parse_prompt, REVISION
    trials = []
    for row in dataset(False):
        if not row["id"].startswith("spatialmap.") or not row["id"].endswith(".0"):
            continue
        raw = row["image"]["bytes"]
        path = cache/(sha256(raw).hexdigest()+".json") if cache else None
        scene = observe(("spatialmap", raw, path))
        question, options, _ = parse_prompt(row["text"])
        a, b = re.fullmatch(r"In which direction is (.+) relative to (.+)\?", question).groups()
        results = []
        for x, y in [(a,b),(b,a)]:
            facts = (f"{x} marks the depot. {y} marks the port. Mira is at the depot. "
                     "Mira took the parcel. Eli is at the port. Eli took the crate.")
            for weight in (3,8):
                results.append(predict(program, scene, facts, weight)["answer"])
        missing = [predict(program, {}, facts, 3), predict(program, scene, "", 3),
                   predict(program, scene, facts, None)]
        # The official label is used only here, after prediction.
        west = options[row["oracle_option"]].lower().endswith("west")
        gold = [3,8,0,0] if west else [0,0,3,8]
        trials.append((results, gold, missing))
    if len(trials) != 500:
        raise ValueError("Expected 500 distinct map questions.")
    return dict(spatialeval_revision=REVISION, maps=len(trials), predictions=len(trials)*4,
                correct=sum(a == b for x,y,_ in trials for a,b in zip(x,y)),
                abstained=sum(a is None for x,_,_ in trials for a in x),
                all_four_correct=sum(x == y for x,y,_ in trials),
                answered_when_removed={key:sum(t[2][i]["answer"] is not None for t in trials)
                                       for i,key in enumerate(["scene","story","tool"])})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maps", action="store_true")
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    program = train()
    if args.maps:
        result = evaluate(program, args.cache)
    else:
        scene = {"instances":[{"concept":"circle","position":[0,0]}, {"concept":"triangle","position":[3,1]}]}
        facts = ("The circle marks the depot. The triangle marks the port. "
                 "Mira is at the depot. Mira took the parcel. Eli is at the port. Eli took the crate.")
        result = predict(program, scene, facts, 8)
    print(json.dumps(dict(program=program, result=result), indent=2))
