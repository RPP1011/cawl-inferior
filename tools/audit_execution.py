"""Cross-check the saved trial traces, locked predictions, grades and report scan offline."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys

LOCK = Path(__file__).resolve().parents[1]/"benchmarks/execution"


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def audit(directory):
    path = directory/"quix"
    predicted = path/"predictions.jsonl"
    assert sha256(predicted.read_bytes()).hexdigest() == (LOCK/"predictions.sha256").read_text().strip()
    assert (path/"grades.jsonl").read_bytes() == (LOCK/"grades.jsonl").read_bytes()
    rows, traces, grades = map(read, (predicted,path/"trace.jsonl",path/"grades.jsonl"))
    assert len(set(r["task"] for r in rows)) == len(rows) == 31
    for row, wrapper, grade in zip(rows,traces,grades,strict=True):
        assert wrapper["task"] == row["task"] == grade["task"]
        trace = wrapper["trace"]
        assert row["status"] == trace["status"]
        assert row["tested"] == len(trace["branches"])-1
        assert set(trace["failing"]) == {
            c["case"] for c in trace["checks"] if c["branch"]==0 and not c["passed"]}
        assert len(trace["failing"]) == row["visible_failures"]
        rejected = {b["id"] for b in trace["branches"] if b["status"]=="rejected"}
        assert rejected == {c["branch"] for c in trace["checks"] if c["branch"] and not c["passed"]}
        selected = [b for b in trace["branches"] if b["status"]=="selected"]
        assert bool(row["patch"]) == bool(selected)
        if selected:
            branch, = selected
            assert branch["id"] == trace["selected"] and branch["rule"] == row["rule"]
            assert sorted(json.loads(branch["tested"])) == list(range(row["distinct"]))
            assert all(c["passed"] for c in trace["checks"] if c["branch"]==branch["id"])
        assert grade["confirmed"] == bool(row["patch"] and grade["fresh_failures"] and
                                           grade["after"]==0 and grade["visible_recheck"]==0)
        assert not grade["repeats"]
    summary = json.loads((LOCK/"reports.json").read_text())
    reports = directory/"reports.jsonl"
    assert sha256(reports.read_bytes()).hexdigest() == summary["reports_sha256"]
    scanned = read(reports)
    assert len(scanned)==summary["report_count"]
    assert Counter(r["status"] for r in scanned)==summary["status"]
    assert sum(bool(r["model_patch"]) for r in scanned)==summary["patches"]
    assert json.loads((directory/"extra.json").read_text()) == json.loads((LOCK/"small.json").read_text())
    print("Functions",len(rows),"edits",sum(r["tested"] for r in rows),
          "held-out calls",sum(r["held_out"] for r in grades),
          "confirmed",sum(r["confirmed"] for r in grades),"reports",len(scanned))


if __name__=="__main__":
    audit(Path(sys.argv[1]))
