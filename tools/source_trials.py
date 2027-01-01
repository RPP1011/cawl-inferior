"""Freeze a development cohort and an issue-cue-selected transfer cohort before grading."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re

from benchmark_swe import dataset, sources

CUES = {
    "keyword": r"""unexpected keyword argument ['`"]\w+""",
    "empty": r"(?is)\b(?:non[- ]?empty|empty)\b.{0,250}(?:ValueError|TypeError|raise an exception|reject)",
    "alias": r"(?is)(?:in[- ]place|same (?:list|object)|aliasing|cleared|decoupled).{0,300}(?:clear|reset|replac)",
    "diff": r"(?m)^-[^\n\-].*\n\+[^+]",
    "default": r"(?i)(?:default (?:value )?(?:of |for )?`?\w+.{0,40}(?:should|change|from)|(?:change|set) the default .{0,55} to )",
}


def cohorts(rows):
    seen = set()
    for row in rows:
        if row["repo"] not in seen:
            seen.add(row["repo"])
            yield "development", row
            continue
        matches = [name for name, cue in CUES.items() if re.search(cue, row["problem_statement"])]
        if matches:
            yield "diff" if "diff" in matches else "transfer", row


def fetch(case):
    cohort, row = case
    return cohort, row["instance_id"], len(sources(row, True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    cases = list(cohorts(dataset(args.download)))
    if args.download:
        with ThreadPoolExecutor(max_workers=3) as pool:
            for result in pool.map(fetch, cases):
                print(*result, flush=True)
    else:
        for cohort, row in cases:
            print(cohort, row["instance_id"])
