"""Check and summarize local, one-attempt Terminal-Bench jobs without raw task payloads."""
import argparse
from datetime import datetime
import json
from pathlib import Path

if __package__:
    from .terminal_pilot import REVISION, TASKS, TRANSFER
else:
    from terminal_pilot import REVISION, TASKS, TRANSFER


def read(path):
    return json.loads(path.read_text())


def trial(folder):
    data = read(folder/"result.json")
    agent = read(folder/"agent/cawl.json")
    checks = read(folder/"verifier/ctrf.json")["results"]
    counts = checks["summary"]
    reward = int((folder/"verifier/reward.txt").read_text())
    if (not data["reward_valid"] or data["exception_info"] or reward not in (0, 1)
            or reward != data["verifier_result"]["rewards"]["reward"]
            or counts["tests"] <= 0 or counts["tests"] != len(checks["tests"])
            or counts["passed"] + counts["failed"] != counts["tests"]
            or any(counts[k] for k in ("skipped", "pending", "other"))
            or bool(reward) != (counts["failed"] == 0)):
        raise ValueError(f"Missing, inconsistent or incomplete grade in {folder}")
    execution = data["agent_execution"]
    start, end = [datetime.fromisoformat(execution[k]) for k in ("started_at", "finished_at")]
    return dict(task=data["task_name"], checksum=data["task_checksum"], adapter=data["agent_info"]["name"],
                reward=reward, passed=counts["passed"], checks=counts["tests"],
                agent_seconds=round((end-start).total_seconds(), 4), calls=agent["commands"],
                status=agent.get("status", agent["source"]),
                observations={k: v for k, v in agent.get("trace", {}).items()
                              if k in ("files", "rows", "matches", "ocr_chars", "rule", "windows")},
                steps=agent.get("steps", []))


def job(folder):
    data = read(folder/"result.json")
    stats = data["stats"]
    if (not data["finished_at"] or stats["n_errored_trials"] or stats["n_retries"]
            or stats["n_completed_trials"] != data["n_total_trials"]):
        raise ValueError(f"Expected a completed job with one trial per task in {folder}")
    trials = [trial(f) for f in sorted(folder.glob("*__*")) if f.is_dir()]
    names = {t["task"] for t in trials}
    if (names not in (TASKS.keys(), TRANSFER.keys()) or len(names) != len(trials)
            or len(trials) != data["n_total_trials"] or len({t["adapter"] for t in trials}) != 1):
        raise ValueError(f"Unexpected task set, duplicate trial or mixed adapters in {folder}")
    return dict(job=folder.name, split="pilot" if names == TASKS.keys() else "transfer",
                tasks_passed=sum(t["reward"] for t in trials), tasks=len(trials),
                checks_passed=sum(t["passed"] for t in trials), checks=sum(t["checks"] for t in trials),
                trials=trials)


def summarize(folders):
    jobs = [job(f) for f in folders]
    checksums = {}
    for run in jobs:
        for t in run["trials"]:
            if checksums.setdefault(t["task"], t["checksum"]) != t["checksum"]:
                raise ValueError(f"Task changed across runs: {t['task']}")
    return {"upstream_revision": REVISION, "jobs": jobs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+", type=Path)
    print(json.dumps(summarize(parser.parse_args().jobs), indent=2))
