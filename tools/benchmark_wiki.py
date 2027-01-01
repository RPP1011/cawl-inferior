"""Blind factoid QA on frozen splits. The model receives only each question."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import statistics
import string
import sys
from time import perf_counter

from wiki_index import DATA, ROOT, verified

sys.path.insert(0, str(ROOT / "src"))
from solve import Session

SETS = {
    "nq": ("google-research-datasets/nq_open/resolve/5dd9790a83002ad084ddeb7c420dc716852c6f28/"
           "nq_open/validation-00000-of-00001.parquet",
           "b074bed0bccb56fa1551a8ac1c9c51ce89bc11c7fbb6a9c713b2c33a98531e12", "answer", 3610),
    "webq": ("stanfordnlp/web_questions/resolve/0e473cbe21d1e91ec18da343644498be6a3f5454/"
             "data/test-00000-of-00001.parquet",
             "3c81463f22162f645bdbdc0d501cfee9ad7d31bee819b3226f734523741c9faa", "answers", 2032),
}


def rows(data, name, labels=False):
    import pyarrow.parquet as pq
    spec = SETS[name]
    path = verified(data/(name+".parquet"), spec[:2], False)
    cols = ["question"] + ([spec[2]] if labels else [])
    table = pq.read_table(path, columns=cols)
    if table.num_rows != spec[3]:
        raise ValueError("Unexpected data split.")
    return table.to_pylist()


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def predict(mode, data, output):
    if mode == "chat" and (ROOT/"src/kb/library.db").exists():
        raise ValueError("Unindexed baseline requires a checkout without library.db.")
    output.mkdir(parents=True, exist_ok=True)
    for name in SETS:
        with (output/f"{name}-{mode}.jsonl").open("x") as stream:
            for i, row in enumerate(rows(data, name)):
                question = row["question"]
                req = {"text": question} if mode == "chat" else {"wiki": {"question": question}}
                session = Session()
                start = perf_counter()
                result = session.submit(req)
                elapsed = perf_counter() - start
                record = dict(index=i, question_hash=digest(question), answer=result["answer"],
                              ms=round(1000*elapsed, 3), evidence=result.get("evidence", []))
                print(json.dumps(record, ensure_ascii=False), file=stream)
                if (i+1) % 500 == 0:
                    stream.flush()
                    print(name, mode, i+1, flush=True)


def norm(text):
    clean = str(text or "").lower().translate(str.maketrans("", "", string.punctuation))
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", clean).split())


def evaluate(pairs, field):
    total = exact = hits = title = answered = 0
    f1 = single_set_f1 = 0.
    times = []
    for i, (row, record) in enumerate(pairs):
        if record["index"] != i or record["question_hash"] != digest(row["question"]):
            raise ValueError("Prediction order or split mismatch.")
        total += 1
        times.append(record["ms"])
        refs = {norm(v) for v in row[field]} - {""}
        guess = norm(record["answer"])
        answered += bool(guess)
        exact += guess in refs
        if guess in refs:
            single_set_f1 += 2 / (1+len(refs))
        if guess and refs:
            tokens = guess.split()
            f1 += max(2 * sum((Counter(tokens) & Counter(target.split())).values())
                      / (len(tokens) + len(target.split())) for target in refs)
        evidence = record["evidence"]
        if evidence:
            title += norm(evidence[0]["title"]) in refs
            passages = [" "+norm(p[k])+" " for p in evidence[:5] for k in ("title", "body")]
            hits += any(" "+ref+" " in p for p in passages for ref in refs)
    return dict(total=total, answered=answered, exact=exact, em_pct=round(exact*100/total, 3),
                token_f1_pct=round(f1*100/total, 3), single_answer_set_f1_pct=round(single_set_f1*100/total, 3),
                top_title_exact=title, passage_hit_at_5=hits,
                mean_ms=round(statistics.mean(times), 3), median_ms=round(statistics.median(times), 3),
                p95_ms=sorted(times)[int(.95*total)])


def score(data, output):
    results = {}
    for name, spec in SETS.items():
        for mode in ("chat", "wiki"):
            path = output/f"{name}-{mode}.jsonl"
            with path.open() as stream:
                pairs = zip(rows(data, name, labels=True), map(json.loads, stream), strict=True)
                results[f"{name}-{mode}"] = evaluate(pairs, spec[2])
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("download", "chat", "wiki", "score"))
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=DATA/"wiki-run")
    args = parser.parse_args()
    if args.action == "download":
        for key, spec in SETS.items():
            verified(args.data/(key+".parquet"), spec[:2], True)
    elif args.action == "score":
        score(args.data, args.output)
    else:
        predict(args.action, args.data, args.output)
