"""Metamorphic checks on predicted edits. Does not run repository code or read gold patches."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from benchmark_swe import Session, dataset, sources


def apply_patch(path, text, patch):
    with TemporaryDirectory() as folder:
        target = Path(folder)/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=folder,
                       input=patch, text=True, check=True, timeout=10)
        return target.read_text()


def repair(path, text, description):
    return Session().submit({"repair":{"files":{path:text}, "issue":description}})["answer"]


def controls(directory):
    issues = {r["instance_id"]:r for r in dataset(False)}
    patches = {r["instance_id"]:r["model_patch"] for r in map(
        json.loads,(directory/"predictions.jsonl").read_text().splitlines())}
    results = []
    for trace in map(json.loads, (directory/"trace.jsonl").read_text().splitlines()):
        key = trace["instance_id"]
        if trace["cohort"] != "development" or not patches[key]:
            continue
        path = trace["path"]
        row = issues[key]
        problem = row["problem_statement"]
        source = sources(row, False)[path]
        changed = apply_patch(path, source, patches[key])
        # Keep the structure, change the file name and the enclosing class or function.
        outer = trace["scope"].split(".")[0]
        pattern = re.compile(r"\b"+re.escape(outer)+r"(?=s?\b)")
        def rename(text):
            return pattern.sub("AlternateUnit", text.replace(path, "module.py"))
        test_path = "module.py"
        altered = rename(source)
        proposal = repair(test_path, altered, rename(problem))
        equivalent = bool(proposal and apply_patch(test_path, altered, proposal) == rename(changed))
        results.append(dict(instance_id=key, renamed_equivalent=equivalent,
                            abstained_without_issue=repair(path, source, "Review this module.") is None,
                            abstained_after_change=repair(path,changed,problem) is None))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(controls(parser.parse_args().directory),indent=2))
