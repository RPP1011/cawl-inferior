"""Post-evaluation ablation. Replay the same image positions with manually supplied names."""
import argparse
import ast
from collections import Counter
import json
from pathlib import Path
from itertools import islice

import cv2
from benchmark_vision import ROOT, checked, records, train_marks, Session
from vision import decode


def diagnose(path, reader):
    session = Session()
    counts, confusions = Counter(), Counter()
    examples = []
    columns = ["question_direct", "image", "answer", "vertical_order"]
    for i, row in enumerate(records(path, columns)):
        question = row["question_direct"].splitlines()[-1].partition("?")[0] + "?"
        scene = reader(decode(row["image"]["bytes"]))
        original = session.submit({"scene": scene, "question": question})["answer"]
        # Consult annotated names only after recording the untouched prediction.
        names = ast.literal_eval(row["vertical_order"])
        objects = sorted(scene["instances"], key=lambda o: o["position"][1])
        counts["total"] += 1
        counts["original_correct"] += original == row["answer"]
        if len(objects) != len(names):
            counts["count_mismatch"] += 1
            continue
        corrected = []
        changed = []
        for obj, name in zip(objects, names):
            if obj["concept"] != name:
                pair = (obj["concept"], name)
                changed.append(pair)
                confusions[pair] += 1
            corrected.append(dict(obj, concept=name))
        altered = {"instances": corrected, "origin": "annotation"}
        replay = session.submit(dict(scene=altered, question=question))["answer"]
        counts["replayed"] += 1
        counts["correct_with_supplied_names"] += replay == row["answer"]
        counts["regressed"] += original == row["answer"] and replay != row["answer"]
        if original != row["answer"] and replay == row["answer"]:
            counts["recovered"] += 1
            if len(examples) < 3:
                examples.append(dict(index=i, changed=changed, before=original, after=replay))
    return {**counts, "label_confusions": [{"detected": a, "annotated": b, "n": c}
            for (a, b), c in confusions.most_common()], "examples": examples}


def check_labels(path, readers):
    # These 500 training rows were excluded from template fitting.
    rows = records(path, ["image", "vertical_order"])
    stats = {k: Counter() for k in readers}
    for row in islice(rows, 100, 600):
        im = decode(row["image"]["bytes"])
        expected = ast.literal_eval(row["vertical_order"])
        for k, reader in readers.items():
            got = [obj["concept"] for obj in reader(im)["instances"]]
            stats[k]["images"] += 1
            stats[k]["exact"] += got == expected
            stats[k]["objects"] += len(expected)
            stats[k]["count_mismatch"] += len(got) != len(expected)
            if len(got) == len(expected):
                stats[k]["name_errors"] += sum(a != b for a, b in zip(got, expected))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT/"data")
    data = parser.parse_args().data
    cv2.setNumThreads(1)
    train = checked(data, "maps-train.parquet", False)
    readers = {"fill": train_marks(train, False), "outline": train_marks(train)}
    report = {f: diagnose(checked(data, f+".parquet", False), readers["fill"])
              for f in ("maps", "maps-ood")}
    report["separate_train_slice"] = check_labels(train, readers)
    print(json.dumps(report, indent=2))
