"""Local single-call diagnostic on three BFCL v3 splits. Never execute the proposed calls."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tool_calls import ToolCalls


REVISION = "61fc0608cfd831fcfbbaa676ebdfef0ed963eeda"
DIGESTS = {
    "BFCL_v3_simple.json": "fbc37b2ad252bf9af985582e0e07b456173fe627d957491472ea9cef5fb83158",
    "BFCL_v3_multiple.json": "aef168155ebd74b7ac2401198b201343bc7d16d7a3d7e0d4e6d8ee82c6969b2a",
    "BFCL_v3_irrelevance.json": "975f51c51f688649fd190078efd87081241e0a326f9114a2ea3c1ca2440d8690",
    "possible_answer/BFCL_v3_simple.json": "2911a2bc00df82c4f999ffa64fedb0164cb88e96212ffa5972087eb91fd496ee",
    "possible_answer/BFCL_v3_multiple.json": "244e00ce9395df948bcafc7bee64e8f9c87ef70887587d83cae45b13699f3047",
}


def load(directory, name):
    data = (directory / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
        raise ValueError(f"Unexpected file {name}. Use BFCL revision {REVISION}.")
    rows = [json.loads(line) for line in data.splitlines()]
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError(f"Duplicate IDs in {name}")
    return by_id


def adapt(spec):
    """Map Python type names and remove annotations. Keep validation constraints."""
    result = {k: v for k, v in spec.items() if k not in ("default", "optional")}
    result["type"] = {"dict": "object", "float": "number"}.get(spec["type"], spec["type"])
    if "properties" in spec:
        result["properties"] = {k: adapt(v) for k, v in spec["properties"].items()}
    if "items" in spec:
        result["items"] = adapt(spec["items"])
    return result


def predict(row):
    # The planner sees only the prompt and supplied signatures, never IDs or labels.
    aliases = {}
    tools = []
    for fn in row["function"]:
        name = fn["name"].replace(".", "_")
        if name in aliases:
            raise ValueError("Indistinguishable function names.")
        aliases[name] = fn["name"]
        normalized = dict(fn, name=name, parameters=adapt(fn["parameters"]))
        tools.append({"type": "function", "function": normalized})
    reply = ToolCalls().plan(row["question"][0][0]["content"], tools)
    if not reply or "tool_calls" not in reply:
        return None
    call, = reply["tool_calls"]
    fn = call["function"]
    return aliases[fn["name"]], json.loads(fn["arguments"])


def equivalent(value, expected):
    if isinstance(value, list) and isinstance(expected, list):
        return len(value) == len(expected) and all(equivalent(a, b) for a, b in zip(value, expected))
    if isinstance(value, bool) != isinstance(expected, bool):
        return False
    return value == expected


def grade(prediction, truth):
    if truth is None:
        return "false_call" if prediction else "correct_abstention"
    if prediction is None:
        return "no_call"
    name, args = prediction
    if name not in truth:
        return "wrong_function"
    allowed = truth[name]
    if args.keys() - allowed.keys():
        return "wrong_arguments"
    for key, alternatives in allowed.items():
        if key not in args:
            if "" not in alternatives:
                return "wrong_arguments"
        elif not any(equivalent(args[key], v) for v in alternatives):
            return "wrong_arguments"
    return "match"


def evaluate(directory, split, log):
    filename = f"BFCL_v3_{split}.json"
    rows = load(directory, filename)
    labels = {}
    if split != "irrelevance":
        labels = load(directory, "possible_answer/" + filename)
        if labels.keys() != rows.keys():
            raise ValueError("Questions and answers have different IDs.")
    counts = Counter()
    calls = 0
    for key, row in rows.items():
        record = {"id": key}
        try:
            prediction = predict(row)
        except ValueError as exc:
            outcome = "unsupported"
            record["reason"] = str(exc)
        else:
            calls += int(prediction is not None)
            truth = labels[key]["ground_truth"][0] if labels else None
            outcome = grade(prediction, truth)
            record["prediction"] = prediction
        counts[outcome] += 1
        if log:
            print(json.dumps(dict(record, outcome=outcome), ensure_ascii=False), file=log)
    return dict(total=len(rows), supported=len(rows)-counts["unsupported"], calls=calls, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="BFCL root containing possible_answer/")
    parser.add_argument("--log", type=argparse.FileType("w", encoding="utf8"), help="Per-item JSON Lines")
    args = parser.parse_args()
    results = {s: evaluate(args.directory, s, args.log) for s in ("simple", "multiple", "irrelevance")}
    print(json.dumps(dict(revision=REVISION, splits=results), indent=2))


if __name__ == "__main__":
    main()
