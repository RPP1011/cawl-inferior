"""Score full Spatial-Map and Maze-Nav VQA sections, with only prompt and pixels."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re

import cv2
from benchmark_vision import ROOT, FILES, checked, records, Session
from diagram_readers import markers, blocks
from vision import decode


REVISION = "59ce0450bf65ae8dfa3590062442cf642474d7fe"
URL = f"datasets/MilaWang/SpatialEval/resolve/{REVISION}/vqa/"
HASHES = ["624aad413e7eb5dbd4e234ac2a36945b9be2280a9d1c8972c1f2fc886b27b897",
          "b9301e70fd79ec1f828ad04100bb6b546a76bcdf15bae71b9aded77b98d27add"]
SLICES = {"spatialmap": ("bearing", "select", "count"),
          "mazenav": ("right_turns", "total_turns", "alignment")}


def dataset(download):
    for i, digest in enumerate(HASHES):
        name = f"spatialeval-vqa-{i}.parquet"
        FILES[name] = (URL + f"test-0000{i}-of-00002.parquet", digest)
        path = checked(ROOT/"data", name, download)
        for row in records(path, ["id", "image", "text", "oracle_option"]):
            if row["id"].split(".")[0] in SLICES:
                yield row


def parse_prompt(text):
    """Split the common instruction, natural-language legend and choices from the question."""
    intro, body = text.rsplit("provided information.", 1)
    question, choices = body.split("Available options:")
    options = {label: name.strip().rstrip(".") for label, name in
               re.findall(r"(?m)^\s*([A-Z])\.\s*([^\n]+)", choices)}
    legend = []
    for color, symbol in re.findall(r"(\w+) block (?:denotes|marks) the [^.\n]*?\((\w+)\)", intro):
        legend.append(f"The {color} block represents {symbol}.")
    if marked := re.search(r"path marked by (\w+)", intro):
        legend.append(f"The {marked[1]} block marks the path.")
    return question.strip(), options, " ".join(legend)


def infer(scene, text, use_legend=True):
    question, options, legend = parse_prompt(text)
    session = Session()
    session.submit({"world": {"scene": scene}})
    if use_legend and legend:
        session.submit({"world": {"facts": legend}})
    response = session.submit({"world": {"question": question, "options": list(options.values())}})
    answer = response["answer"]
    matches = [label for label, value in options.items()
               if answer is not None and value.casefold() == answer.casefold()]
    return matches[0] if len(matches) == 1 else None


def observe(job):
    kind, raw, cache = job
    if cache and cache.exists():
        return json.loads(cache.read_text())
    reader = markers if kind == "spatialmap" else blocks
    scene = reader(decode(raw))
    if cache:
        cache.write_text(json.dumps(scene))
    return scene


def stats(rows):
    n = len(rows)
    answered = sum(r["prediction"] is not None for r in rows)
    hits = sum(r["correct"] for r in rows)
    return {"n": n, "correct": hits, "abstain": n-answered, "wrong": answered-hits,
            "accuracy": hits/n, "coverage": answered/n, "unique_images": len({r["image"] for r in rows}),
            "uniform_guess_expected": sum(1/r["choices"] for r in rows)/n}


def run(download, cache):
    if cache:
        cache.mkdir(exist_ok=True, parents=True)
    problems, jobs = [], {}
    for row in dataset(download):
        image = row.pop("image")["bytes"]
        digest = sha256(image).hexdigest()
        kind, _, _, task = row["id"].split(".")
        path = cache/(digest+".json") if cache else None
        jobs[digest] = (kind, image, path)
        problems.append((kind, SLICES[kind][int(task)], digest, row))
    with ThreadPoolExecutor(max_workers=3) as pool:
        scenes = dict(zip(jobs, pool.map(observe, jobs.values())))
    outcomes = []
    for kind, family, digest, row in problems:
        text = row["text"]
        scene = scenes[digest]
        modes = {"full": infer(scene, text), "without_pixels": infer({}, text)}
        if kind == "mazenav":
            modes["without_legend"] = infer(scene, text, False)
        for mode, pred in modes.items():
            outcomes.append(dict(id=row["id"], image=digest, kind=kind, family=family,
                                 choices=len(parse_prompt(text)[1]), mode=mode, prediction=pred,
                                 correct=pred == row["oracle_option"]))
    summary = {}
    for kind, families in SLICES.items():
        summary[kind] = {}
        for mode in sorted({r["mode"] for r in outcomes if r["kind"] == kind}):
            rows = [r for r in outcomes if r["kind"] == kind and r["mode"] == mode]
            if len(rows) != 1500:
                raise RuntimeError("Unexpected slice size")
            summary[kind][mode] = dict(**stats(rows), families={
                family: stats([r for r in rows if r["family"] == family]) for family in families})
    return summary, outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--cache", type=Path, help="Local trusted pixel observations, keyed by image digest")
    parser.add_argument("--outcomes", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    result, rows = run(args.download, args.cache)
    if args.outcomes:
        args.outcomes.write_text("".join(json.dumps(row)+"\n" for row in rows))
    print(json.dumps(dict(revision=REVISION, scores=result), indent=2))
