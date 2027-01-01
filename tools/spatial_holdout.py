"""Out-of-sample checks of the frozen SpatialMap reader and spatial grammar.

No changes to the model or its first 100 fit examples. See docs/holdout.md.
"""
import ast
from collections import Counter
from hashlib import sha256
from itertools import islice, product
import json
from math import cos, pi, sin
import random

import cv2
import numpy as np

from benchmark_vision import ROOT, Session, checked, records, train_marks
from vision import decode


def solver():
    session = Session()
    learned = session.submit({"teach": [["dax", "left"], ["zup", "right"],
                                        ["dax twice", "left left"], ["dax then zup", "left right"]]})
    assert learned["accepted"]
    return session


def walk(session, scene, start):
    result = session.submit({"scene": scene, "start": start, "run": "zup twice"})
    assert result["grammar"]["answer"] == "right right"
    names = {obj["id"]: obj["name"] for obj in result["objects"]}
    return names.get(result["answer"])


def score(scores, condition, actual, expected):
    bucket = scores.setdefault(condition, Counter(correct=0, wrong=0, abstained=0))
    bucket["abstained" if actual is None else "correct" if actual == expected else "wrong"] += 1


def sentence(row):
    return row["question_direct"].splitlines()[-1].partition("?")[0] + "?"


def fingerprint(rgb):
    return sha256(rgb.tobytes()).digest()


def same_generator(train, tests, old, current):
    # Rows 0..99 trained the reader, 100..599 were consulted during development.
    used, prompts = set(), set()
    for path, limit in [(train, 600)] + [(path, None) for path in tests]:
        for row in islice(records(path, ["image", "question_direct"]), limit):
            used.add(fingerprint(decode(row["image"]["bytes"])))
            prompts.add(sentence(row))
    s, stats, audit = solver(), {}, Counter(prior_pixel_duplicates=0, repeated_prompt=0)
    cols = ["image", "question_direct", "answer", "horizontal_order"]
    for i, row in enumerate(islice(records(train, cols), 600, None), 600):
        rgb = decode(row["image"]["bytes"])
        image_id = fingerprint(rgb)
        if image_id in used:
            audit["prior_pixel_duplicates"] += 1
            continue
        used.add(image_id)
        question = sentence(row)
        audit["repeated_prompt"] += question in prompts
        for tag, reader in (("fill", old), ("outline", current)):
            scene = reader(rgb)
            prediction = s.submit({"scene": scene, "question": question})["answer"]
            score(stats, tag, prediction, row["answer"])
        # This derived task supplies only the start name. Gold order stays in the scorer.
        names = ast.literal_eval(row["horizontal_order"])
        score(stats, "walk_from_leftmost", walk(s, scene, names[0]), names[2])
        audit["images"] += 1
        if audit["images"] == 1000:
            audit["last_row"] = i
            break
    assert audit["images"] == 1000
    return {"counts": stats, "audit": audit}


# Independent synthetic test fixtures. No crops, masks or coordinates from SpatialMap.
PALETTE = {"red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
           "orange": (255, 165, 0), "purple": (128, 0, 128), "cyan": (0, 255, 255),
           "yellow": (255, 255, 0), "brown": (165, 42, 42), "pink": (255, 192, 203)}
POLYGONS = {"triangle": 3, "pentagon": 5, "hexagon": 6, "octagon": 8, "star": 10}
KINDS = [*POLYGONS, "circle", "diamond", "square", "cross"]


def fixture(objects, background):
    rgb = np.full((480, 480, 3), background, np.uint8)
    for name, x, y, r in objects:
        color, kind = name.split()
        tint = PALETTE[color]
        if kind == "circle":
            cv2.circle(rgb, (x, y), r, tint, -1, cv2.LINE_AA)
        elif kind in ("square", "cross"):
            d = r if kind == "square" else r // 3
            cv2.rectangle(rgb, (x-r, y-d), (x+r, y+d), tint, -1)
            cv2.rectangle(rgb, (x-d, y-r), (x+d, y+r), tint, -1)
        else:
            n = POLYGONS.get(kind, 4)
            points = []
            for j in range(n):
                theta = 2*pi*j/n - pi/2
                radius = r * (0.44 if kind == "star" and j % 2 else 1)
                points.append([x+round(radius*cos(theta)), y+round(radius*sin(theta))])
            cv2.fillPoly(rgb, [np.array(points, np.int32)], tint, lineType=cv2.LINE_AA)
    return rgb


def new_layouts(readers):
    # Each group uses the identical text and object names four times. A text-only
    # deterministic answer can earn at most one point per group.
    rng = random.Random(6419)
    session, scores, perfect_groups = solver(), {}, Counter()
    vocabulary = [f"{c} {k}" for c, k in product(PALETTE, KINDS)]
    for _ in range(125):
        n = rng.randint(6, 10)
        names = rng.sample(vocabulary, n)
        xs = rng.sample(range(38, 450, 44), n)
        ys = rng.sample(range(38, 450, 44), n)
        radii = [rng.randint(10, 17) for _ in names]
        a, b = names[:2]
        q = f"Where is the {a} relative to the {b}?"
        paraphrase = f"In which direction is the {a} from the {b}?"
        binary = f"Is the {a} left of the {b}?"
        hits = Counter()
        for flip_x, flip_y in product([False, True], repeat=2):
            objects = [(name, 480-x if flip_x else x, 480-y if flip_y else y, r)
                       for name, x, y, r in zip(names, xs, ys, radii)]
            scene = {"instances": [dict(concept=name, position=[x, y]) for name, x, y, _ in objects]}
            _, x1, y1, _ = objects[0]
            _, x2, y2, _ = objects[1]
            expected = ("North" if y1 < y2 else "South") + ("east" if x1 > x2 else "west")
            order = [o[0] for o in sorted(objects, key=lambda o: o[1])]
            start = rng.randrange(n-2)
            for label, question, answer in (("facts_paraphrase", paraphrase, expected),
                                            ("facts_binary", binary, "yes" if x1 < x2 else "no")):
                score(scores, label, session.submit(dict(scene=scene, question=question))["answer"], answer)
            scenes = {"facts": scene}
            for bg, variant in [(255, "white"), (230, "light_gray")]:
                pixels = fixture(objects, bg)
                for tag, reader in readers.items():
                    scenes[tag+"_"+variant] = reader(pixels)
            for label, data in scenes.items():
                pred = session.submit(dict(scene=data, question=q))["answer"]
                score(scores, label, pred, expected)
                hits[label] += pred == expected
                score(scores, label+"_walk", walk(session, data, order[start]), order[start+2])
        for label, n_correct in hits.items():
            perfect_groups[label] += n_correct == 4
    return {"counts": scores, "all_four_quadrants_correct_of_125": perfect_groups}


if __name__ == "__main__":
    cv2.setNumThreads(1)
    train, *tests = [checked(ROOT/"data", name+".parquet", False)
                     for name in ("maps-train", "maps", "maps-ood")]
    old, current = train_marks(train, False), train_marks(train)
    print(json.dumps({"same_generator": same_generator(train, tests, old, current),
                      "new_layouts": new_layouts({"fill": old, "outline": current})}, indent=2))
