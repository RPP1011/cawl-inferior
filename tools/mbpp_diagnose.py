"""Post-freeze coverage audit. Only public prompts and inference traces are read."""
import argparse
from collections import Counter
from itertools import islice
import json
from pathlib import Path
import subprocess
import sys

from mbpp_grade import PUBLIC
from mbpp_inputs import inputs, sha, REVISIONS
from plus_grade import frozen
from plus_run import function_names


def overlap(engine,rows):
    """Literal strings only. This cannot detect paraphrases or prior evaluation."""
    def normalize(s):
        return " ".join(s.lower().split())
    files = subprocess.check_output(["git","-C",engine,"ls-files","--","src/*.py"],
                                    text=True).splitlines()
    code = normalize("\n".join((engine/name).read_text() for name in files))
    hits = Counter(python_files=len(files),descriptions=0,assertions=0)
    for row in rows:
        text = row["prompt"].strip().strip('"').strip()
        desc,sep,test = text.partition("assert")
        if sep and desc.strip() and test.strip():
            hits["checked"] += 1
            hits["descriptions"] += normalize(desc) in code
            hits["assertions"] += normalize(sep+test) in code
    return dict(hits)


def coverage(root,engine):
    public = root/"public.jsonl"
    revision = subprocess.check_output(["git","-C",engine,"rev-parse","HEAD"],text=True).strip()
    if sha(public)!=PUBLIC or revision!=REVISIONS["planner"]:
        raise ValueError("Expected the frozen planner and public projection")
    sys.path.insert(0,str(engine.resolve()/"src"))
    from compositional_code import parse_prompt,Search
    from world_synthesis import proposals
    meta,trace,_ = frozen(root/"signature"/"planner")
    if meta["commit"]!=revision:
        raise ValueError("Mismatched traces")
    counts,case_counts = Counter(),Counter()
    evidence = []
    for t,r,raw in zip(trace,inputs(public,"signature"),inputs(public,"raw"),strict=True):
        if t["task_id"]!=r["task_id"]:
            raise ValueError("Mismatched tasks")
        counts["has_raw_header"] += bool(function_names(raw["prompt"]))
        counts["added_header"] += raw["prompt"]!=r["prompt"]
        if r["entry_point"] not in function_names(r["prompt"]):
            counts["unmatched_header"] += 1
            continue
        counts["matched_header"] += 1
        parsed = parse_prompt(r["prompt"])
        if not parsed or not parsed[5]:
            counts["no_parsed_examples"] += 1
            counts["submitted_without_examples"] += t["submitted"]
            continue
        case_counts[len(parsed[5])] += 1
        if t["submitted"]:
            counts["submitted_with_examples"] += 1
            continue
        counts["unanswered_with_examples"] += 1
        # Enumerate operation labels, never run or grade another answer.
        plans = list(islice(proposals(Search(parsed)),129))
        if not plans:
            counts["empty_search"] += 1
            continue
        if len(plans)>128:
            counts["over_budget"] += 1
            continue
        current = t["trace"]
        if current["considered"]!=len({p.body for p in plans}):
            raise ValueError("Proposal count changed")
        counts["nonempty_search"] += 1
        evidence.append(dict(task_id=t["task_id"],function=current["function"],
                             tried=current["considered"],exact=current["exact"],
                             first_operations=dict(Counter(p.steps[0].split()[0] for p in plans)),
                             final_operations=dict(Counter(p.steps[-1] for p in plans))))
    return dict(counts=dict(counts),parsed_examples_histogram=dict(case_counts),
                literal_overlap=overlap(engine,inputs(public,"raw")),
                unsuccessful_searches=evidence)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("engine",type=Path)
    args = cli.parse_args()
    print(json.dumps(coverage(args.root,args.engine),indent=2))
