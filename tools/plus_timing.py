"""Interleave clean-process inference replays. Reject any change in emitted samples."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile


def measure(start, end, evidence):
    runs = []
    engines = {"baseline":start,"candidate":end}
    order = list(engines)
    with tempfile.TemporaryDirectory() as tmp:
        for pair in range(4):
            for label in order:
                out = Path(tmp)/f"{pair}-{label}"
                subprocess.run([sys.executable,"-B",Path(__file__).with_name("plus_run.py"),
                                engines[label], out],stdout=subprocess.DEVNULL,check=True)
                meta = json.loads((out/"inference.json").read_text())
                fixed = json.loads((evidence/label/"inference.json").read_text())
                digest = meta["hashes"]["predictions.jsonl"]
                if meta["commit"] != fixed["commit"] or digest != fixed["hashes"]["predictions.jsonl"]:
                    raise ValueError("Replayed predictions differ")
                samples = [1000*json.loads(line)["seconds"] for line in
                           (out/"trace.jsonl").read_text().splitlines()]
                runs.append(dict(pair=pair,arm=label,seconds=meta["elapsed"],
                                 median_ms=round(statistics.median(samples),3),
                                 predictions_sha256=digest))
            order.reverse()
    medians = {label:statistics.median(r["seconds"] for r in runs if r["arm"]==label)
               for label in engines}
    return dict(median_seconds=medians,runs=runs)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline_engine","candidate_engine","evidence"):
        cli.add_argument(name,type=Path)
    args = cli.parse_args()
    print(json.dumps(measure(args.baseline_engine,args.candidate_engine,args.evidence),indent=2))
