"""Validate saved Wikipedia passage citations without reading benchmark answer labels."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from benchmark_wiki import SETS
from wiki import INDEX


def check_prediction(record):
    rows = record["evidence"]
    answer = record["answer"]
    if len(rows) > 5 or [row["rank"] for row in rows] != list(range(1, len(rows)+1)):
        raise ValueError("Unexpected evidence ranking.")
    if answer != ((rows[0]["candidate"] or None) if rows else None):
        raise ValueError("Answer and selected passage disagree.")
    for row in rows:
        value, start = row["candidate"], row["start"]
        if value and (not isinstance(start, int) or start < 0 or row["body"][start:start+len(value)] != value):
            raise ValueError("Answer is not a contiguous span of this passage.")
    return rows


def verify(output):
    expected = {}
    records = answers = citations = 0
    for name, spec in SETS.items():
        with (output/f"{name}-wiki.jsonl").open() as stream:
            for index, line in zip(range(spec[3]), stream, strict=True):
                record = json.loads(line)
                if index != record["index"]:
                    raise ValueError("Prediction index mismatch.")
                records += 1
                answers += record["answer"] is not None
                for row in check_prediction(record):
                    citations += 1
                    key = row["page"], row["part"]
                    value = row["title"], row["body"], row["url"]
                    if expected.setdefault(key, value) != value:
                        raise ValueError("Inconsistent repeated passage.")
    wanted = len(expected)
    with closing(sqlite3.connect(INDEX.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        # Scan once. No new indexes or writes on the distributed database.
        for page, part, title, body in db.execute("SELECT page,part,title,body FROM passages"):
            if (page, part) not in expected:
                continue
            url, = db.execute("SELECT url FROM pages WHERE id=?", (page,)).fetchone()
            if len(url) > 512:
                url = "https://simple.wikipedia.org/?curid="+str(page)
            if expected.pop((page, part)) != (title[:512], body, url):
                raise ValueError("Source mismatch.")
    if expected:
        raise ValueError("Evidence cites missing pages.")
    return dict(questions=records, answer_spans=answers, citations=citations,
                unique_passages=wanted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(verify(parser.parse_args().output), indent=2))
