"""Score optional image hosts and ground-truth box reasoning separately. See docs/spatial.md."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solve import Session

MAP = "datasets/rosieyzh/synthetic_spatialmap/resolve/aa000617f588bc23d98f8cfe1a79b739f92b7721/data/"
VQA = "datasets/Multimodal-Fatima/VQAv2_sample_validation/resolve/99487d2651df3799002b2fb3e455741744514a02/data/"
FILES = {
    "vsr-test.jsonl": ("datasets/tomhodemon/grounded-visual-spatial-reasoning/resolve/"
                       "14e3b3488fb61009e0d8eb7c0e387dfcc005b093/random/test.jsonl",
                       "d0b91f0159502cb323dddcc7237a9f8608dec5ee25f7875dbe7de285bc566f59"),
    "maps-train.parquet": (MAP + "train-00000-of-00001.parquet",
                           "a3761b9d8c6f3efadf493f881ea93e1727f10cb50cf09e608d41351986a9fe99"),
    "maps.parquet": (MAP + "test-00000-of-00001.parquet",
                     "9a7146f53541dcb81dbbb7890e5be1d9826ad964e815fd76be5fb680d21d2cc9"),
    "maps-ood.parquet": (MAP + "test_ood-00000-of-00001.parquet",
                         "0596ea5809a01d1037f3d99efcebc694ea30a56d318002dbf330bb6c980ef761"),
    "vqa-0.parquet": (VQA + "validation-00000-of-00002-7ed3098ce14bd077.parquet",
                      "4a6ec78d0cb6c7690a94b83ee493158c9fb92dbb1b5dae3de55f5510da137965"),
    "vqa-1.parquet": (VQA + "validation-00001-of-00002-24d6e8cfac6e32a8.parquet",
                      "36df67f00eb7e41b6d1d849ee855e361cea4423907464e5dbb8deb2981261131"),
    "nanodet.onnx": ("opencv/object_detection_nanodet/resolve/5bfd47077350a726ad440dd7bd1e1e35e8ebcfb2/"
                     "object_detection_nanodet_2022nov.onnx",
                     "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186"),
}


def checked(data, name, fetch):
    path = data / name
    url, digest = FILES[name]
    if fetch and not path.exists():
        from urllib.request import urlopen
        from shutil import copyfileobj
        data.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with urlopen("https://huggingface.co/" + url, timeout=120) as src, tmp.open("wb") as dst:
            copyfileobj(src, dst)
        if fingerprint(tmp) != digest:
            raise ValueError(f"Bad download of {name}")
        tmp.replace(path)
    if fingerprint(path) != digest:
        raise ValueError(f"Wrong hash for {path}")
    return path


def fingerprint(path):
    digest = sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def records(path, columns):
    import pyarrow.parquet as pq
    for batch in pq.ParquetFile(path).iter_batches(batch_size=32, columns=columns):
        yield from batch.to_pylist()


def vqa_score(pred, answers):
    # VQA leave-one-out consensus. Only simple color words, yes/no and digits are emitted.
    if pred is None:
        return 0.0
    if len(answers) != 10:
        raise ValueError("Expected ten answers.")
    digits = "zero one two three four five six seven eight nine ten".split()

    def normalize(text):
        text = re.sub(r"\b(a|an|the)\b", " ", text.lower().strip(" .!?\n"))
        text = " ".join(text.split())
        return str(digits.index(text)) if text in digits else text

    matches = sum(normalize(a["answer"]) == normalize(pred) for a in answers)
    return (0.0, 0.3, 0.6, 0.9)[matches] if matches < 4 else 1.0


def predict(session, reader, image, **command):
    # No access to annotations, captions, choices, filenames or answer keys.
    from vision import decode
    start = perf_counter_ns()
    call = session.submit({"scene": "frame", **command})["tool_calls"][0]
    scene = reader(decode(image))
    response = session.submit({"role": "tool", "tool_call_id": call["id"], "content": scene})
    return response, (perf_counter_ns()-start)/1e6


def record(index, result, ms, score, group, **extra):
    return dict(index=index, group=group, prediction=result["answer"], score=score,
                ms=round(ms, 4), detections=len(result["objects"]), steps=result["steps"], **extra)


def vqa(paths, reader):
    session = Session()
    for path in paths:
        for row in records(path, ["question_id", "question", "image", "answers_original", "answer_type"]):
            result, ms = predict(session, reader, row["image"]["bytes"], question=row["question"])
            score = vqa_score(result["answer"], row["answers_original"])
            yield record(row["question_id"], result, ms, score, row["answer_type"])


def train_marks(path, outline=True):
    from itertools import islice
    from vision import Marks, decode
    rows = records(path, ["image", "vertical_order"])
    samples = ((decode(r["image"]["bytes"]), ast.literal_eval(r["vertical_order"]))
               for r in islice(rows, 100))
    return Marks(samples, outline=outline)


def diagrams(path, reader, mirror=False):
    session = Session()
    for i, row in enumerate(records(path, ["image", "question_direct", "answer"])):
        # Drop the object list and the four option names, retaining only the question.
        question = row["question_direct"].splitlines()[-1].partition("?")[0] + "?"
        result, ms = predict(session, reader, row["image"]["bytes"], question=question)
        gold = row["answer"]
        if mirror:
            gold = gold[:5] + ("east" if gold.endswith("west") else "west")
        yield record(i, result, ms, int(result["answer"] == gold), gold)


def learned_walk(path, reader):
    """Derived test. Give only the start name, then score the reached object by name."""
    session = Session()
    taught = session.submit({"teach": [["dax", "left"], ["zup", "right"],
                                        ["dax twice", "left left"], ["dax then zup", "left right"]]})
    if not taught["accepted"]:
        raise ValueError("Navigation examples conflicted.")
    for i, row in enumerate(records(path, ["image", "horizontal_order"])):
        names = ast.literal_eval(row["horizontal_order"])
        result, ms = predict(session, reader, row["image"]["bytes"], run="zup twice", start=names[0])
        if result["grammar"]["answer"] != "right right":
            raise RuntimeError("The learned rewrite did not transfer.")
        objects = {item["id"]: item["name"] for item in result["objects"]}
        result["answer"] = objects.get(result["answer"])
        yield record(i, result, ms, int(result["answer"] == names[2]), "right twice")


RELATIONS = {"left of", "right of", "at the left side of", "at the right side of",
             "above", "below", "over", "under"}


def grounded(path):
    session = Session()
    for i, line in enumerate(path.read_text().splitlines()):
        row = json.loads(line)
        if row["relation"] not in RELATIONS:
            continue
        ref = row["ref_exp"]
        objects = []
        for label, (x, y, w, h) in zip(ref["labels"], ref["bboxes"]):
            objects.append(dict(concept=label, position=[x+w/2, y+h/2]))
        subject, _, predicate = row["caption"].rstrip(".").partition(" is ")
        predicate = re.sub(r"at the (left|right) side of", r"\1 of", predicate)
        question = f"Is {subject} {predicate}?"
        start = perf_counter_ns()
        result = session.submit({"scene": {"instances": objects, "origin": "annotation"}, "question": question})
        ms = (perf_counter_ns()-start)/1e6
        gold = "yes" if row["label"] else "no"
        yield record(i, result, ms, int(result["answer"] == gold), row["relation"], gold=gold)


def metrics(rows):
    total = len(rows)
    covered = sum(r["prediction"] is not None for r in rows)
    points = round(sum(r["score"] for r in rows), 4)
    return dict(n=total, answered=covered, abstained=total-covered, points=points,
                coverage=round(covered/total, 5), score=round(points/total, 5),
                conditional=round(points/covered, 5) if covered else None,
                median_ms=round(median(r["ms"] for r in rows), 3),
                p95_ms=sorted(r["ms"] for r in rows)[(95*total-1)//100])


def generate(seed, contrast):
    """Two rectangles on gray, or blank when contrast is zero."""
    import random
    import numpy as np
    rng = random.Random(seed)
    rgb = np.full((256, 256, 3), 100, dtype="u1")
    if not contrast:
        return rgb, None
    large_left = bool(seed % 2)
    for small, x in [(True, 194 if large_left else 62), (False, 62 if large_left else 194)]:
        width = rng.randint(24, 40) if small else rng.randint(64, 84)
        height = rng.randint(24, 40) if small else rng.randint(44, 72)
        cx, cy = x + rng.randint(-7, 7), rng.randint(60, 196)
        value = 100 + rng.choice([-1, 1]) * contrast
        rgb[cy-height//2:cy+height//2, cx-width//2:cx+width//2] = value
    return rgb, "yes" if large_left else "no"


def panel_probe(reader, contrast):
    session = Session()
    for i in range(100):
        image, gold = generate(i, contrast)
        start = perf_counter_ns()
        result = session.submit(dict(scene=reader(image), question="Is the larger panel left of the smaller one?"))
        ms = (perf_counter_ns()-start)/1e6
        yield record(i, result, ms, int(result["answer"] == gold), gold or "blank")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=ROOT/"data", type=Path)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--latent-programs", type=Path, help="Also run the external panel reader on VQAv2")
    parser.add_argument("--suite", choices=["all", "vsr", "maps", "vqa", "panels"], default="all")
    parser.add_argument("--fill-only", action="store_true", help="Use the original diagram reader")
    parser.add_argument("--outcomes", type=Path)
    args = parser.parse_args()
    if args.suite != "vsr":
        import cv2
        cv2.setNumThreads(1)
        from vision import Photos, panels
    if args.suite == "panels" and not args.latent_programs:
        parser.error("Specify --latent-programs for the external detector.")
    if args.latent_programs:
        sys.path.insert(0, str(args.latent_programs.resolve()))
    summary = {}
    output = []

    def source(name):
        return checked(args.data, name, args.download)

    def score(name, stream):
        rows = list(stream)
        summary[name] = metrics(rows)
        summary[name]["groups"] = {g: metrics([r for r in rows if r["group"] == g])
                                   for g in sorted({r["group"] for r in rows})}
        output.extend(dict(suite=name, **r) for r in rows)
        print(name, metrics(rows), file=sys.stderr, flush=True)

    if args.suite in ("vsr", "all"):
        path = source("vsr-test.jsonl")
        score("vsr-boxes", grounded(path))
        summary["vsr-boxes"]["split_size"] = len(path.read_text().splitlines())
    if args.suite in ("maps", "all"):
        reader = train_marks(source("maps-train.parquet"), outline=not args.fill_only)
        score("maps", diagrams(source("maps.parquet"), reader))
        score("maps-ood", diagrams(source("maps-ood.parquet"), reader))
        score("maps-learned-walk", learned_walk(source("maps.parquet"), reader))
        score("maps-mirrored", diagrams(source("maps.parquet"), lambda im: reader(im[:, ::-1]), True))
    if args.suite in ("vqa", "all"):
        paths = [source(f"vqa-{i}.parquet") for i in range(2)]
        score("vqa-nanodet", vqa(paths, Photos(source("nanodet.onnx"))))
        if args.latent_programs:
            score("vqa-panels", vqa(paths, panels))
    if args.suite in ("panels", "all") and args.latent_programs:
        for contrast in (100, 25, 8, 0):
            score(f"panels-{contrast}", panel_probe(panels, contrast))
    if args.outcomes:
        with args.outcomes.open("w") as out:
            for row in output:
                print(json.dumps(row), file=out)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
