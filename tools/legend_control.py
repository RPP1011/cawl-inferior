"""Derived paired tests. Never include these in unmodified SpatialEval scores."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from benchmark_spatialeval import dataset, observe, parse_prompt, Session


def assess(scene, facts, question):
    s = Session()
    s.submit({"world": {"scene": scene}})
    s.submit({"world": {"facts": facts}})
    return s.submit({"world": {"question": question}})["answer"]


def pair_counts(pairs):
    changed = [p for p in pairs if p["gold"][0] != p["gold"][1]]
    return {"pairs": len(pairs), "both_correct": sum(p["answers"] == p["gold"] for p in pairs),
            "changed_target": len(changed),
            "changed_both_correct": sum(p["answers"] == p["gold"] for p in changed),
            "no_image_answered": sum(p["no_image"] is not None for p in pairs),
            "no_legend_answered": sum(p["no_legend"] is not None for p in pairs)}


def evaluate(cache):
    maps, mazes = [], []
    totals = {}
    pending = []
    for row in dataset(False):
        kind, _, example, task = row["id"].split(".")
        if kind == "mazenav" and task == "1":
            totals[example] = row["oracle_option"], parse_prompt(row["text"])[1]
        if task != "0":
            continue
        pixels = row["image"]["bytes"]
        digest = sha256(pixels).hexdigest()
        scene = observe((kind, pixels, cache/(digest+".json") if cache else None))
        question, options, facts = parse_prompt(row["text"])
        if kind == "mazenav":
            pending.append((example, question, facts, scene, options, row["oracle_option"]))
            continue
        a, b = re.fullmatch(r"In which direction is (.+) relative to (.+)\?", question).groups()
        question = "Which direction should the truck travel to reach the hospital?"
        location = "The truck is currently at the warehouse."
        mappings = [f"{u} marks the hospital. {v} marks the warehouse. {location}"
                    for u, v in [(a, b), (b, a)]]
        answers = [assess(scene, m, question) for m in mappings]
        original = options[row["oracle_option"]]
        reverse = {"Northeast":"Southwest", "Northwest":"Southeast",
                   "Southwest":"Northeast", "Southeast":"Northwest"}[original]
        maps.append(dict(id=example, answers=answers, gold=[original, reverse],
                         no_image=assess({}, mappings[0], question),
                         no_legend=assess(scene, location, question)))
    for example, question, facts, scene, options, label in pending:
        # Swap S and E while keeping pixels, path and question identical.
        reverse = facts.replace("represents S.", "represents TEMP.").replace(
            "represents E.", "represents S.").replace("represents TEMP.", "represents E.")
        assert facts != reverse
        answers = [assess(scene, m, question) for m in (facts, reverse)]
        # Reversing a simple path turns every left into a right and vice versa.
        total_label, total_options = totals[example]
        right = int(options[label])
        left = int(total_options[total_label])-right
        mazes.append(dict(id=example, answers=answers, gold=[str(right), str(left)],
                          no_image=assess({}, reverse, question),
                          no_legend=assess(scene, "The Blue block marks the path.", question)))
    assert len(maps) == len(mazes) == 500
    return {"map": pair_counts(maps), "maze": pair_counts(mazes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    print(json.dumps(evaluate(parser.parse_args().cache), indent=2))
