"""Counterfactual tests for a shared world. Freeze the solver before running this file."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import random

import cv2

from benchmark_vision import ROOT, Session, checked, train_marks
from spatial_holdout import KINDS, PALETTE, fixture


PLACES = ("station", "harbor", "cafe", "warehouse")
DIRECTIONS = ("Northwest", "Northeast", "Southeast", "Southwest")
TEACH = [["dax", "left"], ["zup", "right"], ["dax twice", "left left"],
         ["dax then zup", "left right"]]
ROUTE = "Which direction should the truck travel to reach the plaza?"
RELATIVE = "Where is the parcel relative to the plaza?"
MODES = ("pixels", "exact_symbols", "no_pixels", "no_legend", "no_events", "no_facts")


def legend(names, shift):
    clauses = [f"The {names[(i+shift)%4]} represents the {p}." for i, p in enumerate(PLACES)]
    return " ".join(clauses + [f"The {names[4]} marks the plaza."])


def layouts(seed, groups):
    # Four arrangements and four independent legends. Directly derive targets
    # from the random construction, never from reader predictions or world state.
    rng = random.Random(seed)
    vocabulary = [f"{c} {k}" for c, k in product(PALETTE, KINDS)]
    for group in range(groups):
        names = rng.sample(vocabulary, 5)
        radii = [rng.randint(10, 18) for _ in names]
        xs = [rng.randint(38, 92), rng.randint(120, 185), rng.randint(290, 347), rng.randint(376, 434)]
        ys = [rng.randint(38, 92), rng.randint(120, 185), rng.randint(290, 347), rng.randint(376, 434)]
        rng.shuffle(names)
        rng.shuffle(radii)
        # Keep the named reference in the center, with one mark in each quadrant.
        xr = [xs[0], xs[2], xs[3], xs[1]]
        if rng.getrandbits(1):
            xr[1], xr[2] = xr[2], xr[1]
        coords = list(zip(xr, [ys[1], ys[0], ys[2], ys[3]]))
        for view in range(4):
            objects = [(names[k], *coords[(k+view)%4], radii[k]) for k in range(4)]
            objects.append((names[4], 240, 240, radii[4]))
            rng.shuffle(objects)
            visual = fixture(objects, 255)
            exact = {"instances": [dict(concept=n, position=[x,y]) for n,x,y,_ in objects]}
            cases = []
            for j in range(4):
                updates = [
                    f"Eva is at the {PLACES[j-1]}. Eva picked up the parcel. "
                    f"Omar is at the {PLACES[j]}.",
                    "Eva gave the parcel to Omar.",
                    f"Omar went to the {PLACES[(j+1)%4]}.",
                ]
                gold = {"truck": DIRECTIONS[(view+j+2)%4],
                        "walk": PLACES[(xr.index(max(xr))-view-j)%4]}
                for offset, task in enumerate(("pickup", "handoff", "move"), -1):
                    gold[task] = DIRECTIONS[(view+j+offset)%4]
                cases.append((legend(names, j), legend(names, 0), updates, gold))
            yield group, view, visual, exact, cases


def open_world(scene, facts):
    s = Session()
    if scene is not None:
        call, = s.submit({"world": {"scene": "view"}})["tool_calls"]
        s.submit({"role": "tool", "tool_call_id": call["id"], "content": scene})
    if facts:
        s.submit({"world": {"facts": facts}})
    return s


def predict(scene, map_key, fixed_key, updates, mode):
    if mode == "no_pixels":
        scene = None
    if mode in ("no_legend", "no_facts"):
        map_key = fixed_key = ""
    include_events = mode not in ("no_facts", "no_events")
    s = open_world(scene, map_key)
    if include_events:
        s.submit({"world": {"facts": "The truck is at the station."}})
    out = {"truck": s.submit({"world": {"question": ROUTE}})}
    s.submit({"teach": TEACH})
    out["walk"] = s.submit({"world": {"run": "zup twice", "start": "plaza"}})
    # This second dialogue changes the history only. Its legend is held fixed.
    s = open_world(scene, fixed_key)
    for task, event in zip(("pickup", "handoff", "move"), updates):
        if include_events:
            s.submit({"world": {"facts": event}})
        out[task] = s.submit({"world": {"question": RELATIVE}})
    return out


def summarize(rows):
    summary = {}
    for mode in MODES:
        part = [row for row in rows if row["mode"] == mode]
        groups = {r["group"] for r in part}
        result = {}
        for task in ("truck", "walk", "pickup", "handoff", "move"):
            sample = [r for r in part if r["task"] == task]
            failed = {r["group"] for r in sample if not r["correct"]}
            result[task] = dict(n=len(sample), correct=sum(r["correct"] for r in sample),
                                abstain=sum(r["answer"] is None for r in sample),
                                perfect_groups=len(groups-failed))
        sequences = Counter((r["group"],r["view"],r["variant"]) for r in part
                            if r["task"] in ("pickup", "handoff", "move") and r["correct"])
        result["all_three_events"] = sum(n == 3 for n in sequences.values())
        summary[mode] = result
    return summary


def evaluate(groups, seed):
    reader = train_marks(checked(ROOT/"data", "maps-train.parquet", False))
    rows = []
    balance = Counter()
    for group, view, visual, exact, cases in layouts(seed, groups):
        observation = reader(visual)
        for j, (key, fixed_key, updates, gold) in enumerate(cases):
            for task, value in gold.items():
                for axis, index in (("image", view), ("text", j)):
                    balance[group, axis, index, task, value] += 1
            for mode in MODES:
                scene = exact if mode == "exact_symbols" else observation
                responses = predict(scene, key, fixed_key, updates, mode)
                for task, response in responses.items():
                    answer = response["answer"]
                    if answer is not None:
                        evidence = response["evidence"]
                        assert any(p.startswith("/instances/") for p in evidence)
                        assert any(p.startswith("/facts/") for p in evidence)
                    rows.append(dict(group=group, view=view, variant=j, task=task, mode=mode,
                                     answer=answer, expected=gold[task], correct=answer==gold[task]))
    # Every fixed input on one side must see four distinct targets on the other.
    assert len(balance) == groups*2*4*5*4 and set(balance.values()) == {1}
    return dict(seed=seed, groups=groups, cases_per_task=groups*16, results=summarize(rows)), rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outcomes", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    result, rows = evaluate(100, 382799)
    if args.outcomes:
        with args.outcomes.open("w") as f:
            for row in rows:
                print(json.dumps(row), file=f)
    print(json.dumps(result, indent=2))
