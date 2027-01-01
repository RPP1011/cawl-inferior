"""Require complete paired Harbor grades with identical input and task checksums."""
import json
from pathlib import Path
import sys

from causal_data import FOLDER
from terminal_pilot import REVISION
from terminal_results import read, trial


def verify(folder):
    expected=set(read(FOLDER/"terminal.json"))
    result={"revision":REVISION}
    for agent in ("Matched","Intervention"):
        path=folder/("causal-"+agent)
        status=read(path/"result.json")
        stats=status["stats"]
        if (not status["finished_at"] or stats["n_completed_trials"]!=len(expected)
                or stats["n_errored_trials"] or stats["n_retries"] or status["n_total_trials"]!=len(expected)):
            raise ValueError("Expected one completed trial per task.")
        entries={}
        for t in sorted(path.glob("*__*")):
            record=trial(t)
            receipt=read(t/"agent/cawl.json")
            name=record["task"]
            if (record["adapter"]!="cawl-"+agent.lower() or name not in expected or name in entries
                    or receipt["repair"]["enabled"]!=(agent=="Intervention")):
                raise ValueError("Unexpected agent or task.")
            evidence=receipt["repair"].get("causality") or {}
            entries[name]=dict(record,reason=receipt.get("reason"),survey=receipt["survey"]["sha256"],
                               sources=receipt["repair"]["files"] if "files" in receipt["repair"] else 0,
                               repair=receipt["repair"]["route"],matched=evidence.get("matched",0),
                               linked=len(evidence.get("sites",[])),checks_run=len(evidence.get("checks",[])))
        if set(entries)!=expected:
            raise ValueError("Missing grade.")
        result["causal" if agent=="Intervention" else "baseline"]=dict(
            tasks=len(expected),solved=sum(r["reward"] for r in entries.values()),
            checks=sum(r["checks"] for r in entries.values()),passed=sum(r["passed"] for r in entries.values()),
            trials=entries)
    for name in expected:
        a,b=(result[k]["trials"][name] for k in ("baseline","causal"))
        if any(a[k]!=b[k] for k in ("checksum","survey","checks","sources")):
            raise ValueError("Mismatched environments, observations or tests.")
    return result


if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1])),indent=2,sort_keys=True))
