"""Exercise a checkpoint between two verified file jobs in a disposable directory."""
import csv
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT)]
from solve import Session
from tools.terminal_io import dispatch


# Only these two fixed instructions can reach the host.
JOBS = {
    "Convert orders.csv to JSON and save to orders.json": "/app/orders.json",
    "Convert orders.json to CSV and save to restored.csv": "/app/restored.csv",
}


def perform(session, root, action):
    if action not in JOBS:
        raise ValueError("Unknown job.")
    started = session.submit({"plan": {"name": "report", "begin": action}})
    reply = session.submit({"terminal": action})
    calls = []
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        while "tool_calls" in reply:
            call, = reply["tool_calls"]
            fn = call["function"]
            calls.append(fn["name"])
            content = dispatch(fd, fn["name"], json.loads(fn["arguments"]))
            reply = session.submit({"role": "tool", "tool_call_id": call["id"], "content": content})
    finally:
        os.close(fd)
    if reply["status"] != "verified":
        raise RuntimeError(reply)
    done = session.submit({"plan": {"name": "report", "complete": started["attempt"]}})
    return dict(action=action, calls=calls, readback=reply["status"], done=done["done"],
                total=done["total"], status=done["status"], evidence=done["last_event"]["verification"])


def demo():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"files"
        root.mkdir()
        db = Path(tmp)/"progress.sqlite"
        (root/"orders.csv").write_text('item,units\n"Paper, blue",2\nPencil,6\n', encoding="utf-8")
        session = Session(plan_db=db)
        verify = {
            action: {"program": {"from": "artifacts", "op": "count",
                                 "where": [["path", "=", path], ["verified", "=", True]]}, "equals": 1}
            for action, path in JOBS.items()
        }
        plan = session.submit({"plan": {"name": "report", "create": ". Then ".join(JOBS)+".",
                                        "verify": verify}})
        if plan["remaining"] != list(JOBS):
            raise RuntimeError(plan)
        first = perform(session, root, plan["current"])
        session = Session(plan_db=db)
        resumed = session.submit({"text": "Where did we leave off?"})
        if resumed["done"] != 1 or resumed["remaining"] != list(JOBS)[1:]:
            raise RuntimeError(resumed)
        second = perform(session, root, resumed["current"])

        def rows(name):
            with (root/name).open(newline="", encoding="utf-8") as f:
                return list(csv.DictReader(f))

        original = rows("orders.csv")
        if second["status"] != "complete" or original != rows("restored.csv"):
            raise RuntimeError("The round trip did not reproduce the original records.")
        return dict(steps=plan["remaining"], first=first, after_restart=resumed["answer"],
                    second=second, matching_rows=len(original))


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
