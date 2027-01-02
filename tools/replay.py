"""Replay Cawl with local, user-supplied public benchmark inputs."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import random
import re
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solve import Session


def bbh(path, ids):
    cache = {}
    for key in ids:
        task, index = key.split("/")
        if not re.fullmatch("[a-z0-9_]+", task):
            raise ValueError(task)
        if task not in cache:
            cache[task] = json.loads((path / (task + ".json")).read_text())["examples"]
        row = cache[task][int(index)]
        text = (
            row["input"]
            + "\nGive only the final answer"
            + (
                " as the option letter in parentheses."
                if "Options:" in row["input"]
                else "."
            )
        )
        random.seed("1234" + key)
        answer = Session().submit({"text": text})["answer"]
        yield key, answer is not None and grade(answer, row["target"])


def babi(path, ids):
    with tarfile.open(path) as archive:
        for task in range(1, 21):
            file = next(
                m
                for m in archive
                if f"/en/qa{task}_" in m.name and m.name.endswith("_test.txt")
            )
            if not file.isfile():
                raise ValueError(file.name)
            count = 0
            for raw in archive.extractfile(file):
                n, body = raw.decode().split(" ", 1)
                if n == "1":
                    story = []
                if "\t" not in body:
                    story.append(body.strip())
                    continue
                question, answer, _ = body.split("\t")
                key = f"qa{task:02d}_{count:04d}"
                count += 1
                if key in ids:
                    pred = (
                        Session()
                        .submit({"understand": " ".join(story + [question.strip()])})
                        .get("answer")
                    )
                    yield key, norm(pred, f"task{task}") == norm(answer, f"task{task}")


def humaneval(path, ids):
    # Check exact source regeneration without executing tests or generated programs.
    hashes = {
        k: h
        for h, k in (
            line.split()
            for line in (ROOT / "benchmarks/humaneval.sha256").read_text().splitlines()
        )
    }
    with gzip.open(path, "rt", encoding="utf8") as stream:
        for row in map(json.loads, stream):
            i = row["task_id"].split("/")[-1]
            if i not in ids:
                continue
            reply = Session().submit({"text": row["prompt"]})["answer"]
            yield i, hashlib.sha256(reply.encode()).hexdigest() == hashes[i]


def pairs(path, ids, name):

    if not (ROOT / "src/concepts/store/topics.json").is_file():
        raise SystemExit("Build the semantic tables first. See docs/resources.md.")
    session = Session()
    if name == "SICK":
        with zipfile.ZipFile(path) as source:
            lines = source.read("SICK.txt").decode().splitlines()
        rows = (
            (
                "s" + r["pair_ID"],
                r["sentence_A"],
                r["sentence_B"],
                ["ENTAILMENT", "NEUTRAL", "CONTRADICTION"].index(r["entailment_label"]),
            )
            for r in csv.DictReader(lines, delimiter="\t")
            if r["SemEval_set"] == "TEST"
        )
        relation = 'entailment'
    else:
        import pyarrow.parquet as pq

        rows = (
            ("p" + str(r["id"]), r["sentence1"], r["sentence2"], r["label"])
            for r in pq.read_table(path).to_pylist()
        )
        relation = 'equivalence'
    for key, left, right, gold in rows:
        if key in ids:
            reply = session.submit({'compare':dict(left=left,right=right,relation=relation)})
            yield key, reply['answer'] == gold


def main():
    jobs = {
        "BBH": bbh,
        "bAbI": babi,
        "HumanEval": humaneval,
        "SICK": pairs,
        "PAWS": pairs,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", choices=jobs)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    name = args.benchmark
    with (ROOT / "benchmarks/outcomes.csv").open() as f:
        reference = {
            r["id"]: int(r["Cawl Inferior"])
            for r in csv.DictReader(f)
            if r["benchmark"] == name
        }
    expected = reference if name != "HumanEval" else dict.fromkeys(reference, 1)
    ids = set(reference)
    replay = jobs[name]
    observations = dict(
        replay(args.source, ids, name) if replay is pairs else replay(args.source, ids)
    )
    if observations.keys() != ids:
        raise SystemExit("Input IDs differ from the recorded sample.")
    metric = "matching_source_hashes" if name == "HumanEval" else "correct"
    differences = [k for k, v in observations.items() if v != expected[k]]
    print(
        json.dumps(
            {
                "task": name,
                metric: sum(observations.values()),
                "total": len(ids),
                "changed_items": len(differences),
            }
        )
    )
    if differences:
        raise SystemExit(f"First mismatches: {differences[:5]}")


def normalize(x):
    return (
        re.sub(r"\s+", " ", x.replace("**", "").replace(chr(96), "").strip().lower())
        .rstrip(".")
        .strip()
    )


def grade(a, target):
    a = normalize(a)
    t = normalize(target)
    if re.fullmatch(r"\([a-z]\)", t):
        hit = re.fullmatch(
            r"(?:the (?:correct |final )?answer is:? |answer: |option )?[\(\[]?([a-z])[\)\]]?",
            a,
        )
        return bool(hit and t[1] == hit[1])
    if re.fullmatch(r"[\]})> ]+", t):
        return a.replace(" ", "") == t.replace(" ", "")
    return a == t


def clean(s):
    if s is None:
        return ""
    s = str(s).lower().replace(chr(96), "").replace("*", "").strip(" \t\r\n,.:!?'[]\"")
    s = re.sub("^(?:the |a |an |answer: |the answer is |final answer: )", "", s)
    return re.sub(" +", " ", s.strip(" ."))


def norm(s, group):
    s = clean(s)
    if group == "task7":
        return {
            "zero": "0",
            "none": "0",
            "nothing": "0",
            "one": "1",
            "two": "2",
            "three": "3",
        }.get(s, s)
    if group == "task8":
        return sorted(clean(x) for x in re.split(r",| and ", s))
    if group == "task19":
        return re.sub(r"[ ,]+", ",", s)
    return s


if __name__ == "__main__":
    main()
