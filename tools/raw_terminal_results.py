"""Validate paired Harbor trials and retain task-level diagnostics without fixtures."""
import json
from pathlib import Path
import sys

from terminal_results import trial, read
from terminal_pilot import REVISION

ROOT=Path(__file__).resolve().parents[1]


def job(path,agent):
    status=read(path/"result.json")
    stats=status["stats"]
    names=set(read(ROOT/"benchmarks/raw/terminal-files.json"))
    if (not status["finished_at"] or stats["n_errored_trials"] or stats["n_retries"]
            or stats["n_completed_trials"]!=len(names) or status["n_total_trials"]!=len(names)):
        raise ValueError("Expected one cleanly graded trial per selected task.")
    records={}
    for folder in sorted(path.glob("*__*")):
        result=trial(folder)
        report=read(folder/"agent/cawl.json")
        task=result["task"]
        if (task not in names or task in records or result["adapter"]!="cawl-"+agent.lower()
                or report["survey"]["enabled"]!=(agent=="Discovery")):
            raise ValueError("Incorrect task or agent")
        records[task]=dict(result,survey=report["survey"],reason=report.get("reason"),
                           inferred_input=report.get("trace",{}).get("inferred_input"))
    if set(records)!=names:
        raise ValueError("Missing trial")
    return dict(tasks=len(records),solved=sum(t["reward"] for t in records.values()),
                checks=sum(t["checks"] for t in records.values()),
                passed=sum(t["passed"] for t in records.values()),trials=records)


def verify(folder):
    baseline=job(folder/"raw-Survey","Survey")
    discovery=job(folder/"raw-Discovery","Discovery")
    for task,old in baseline["trials"].items():
        new=discovery["trials"][task]
        if (new["checksum"]!=old["checksum"] or new["checks"]!=old["checks"] or
                new["survey"]["sha256"]!=old["survey"]["sha256"]):
            raise ValueError(f"Unpaired observations or verifiers for {task}")
    return dict(revision=REVISION,baseline=baseline,discovery=discovery)


if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1])),indent=2,sort_keys=True))
