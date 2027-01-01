"""Post-hoc checks of the two locked patches. Never import this from the solver."""
import json
from math import gcd
from benchmark_execution import ROOT, Sandbox, quix, patched, violations


def small_cases():
    # Independent of the public assertions. No input is sampled based on the outcome.
    yield "gcd", [dict(args=[a,b],expect=gcd(a,b)) for a in range(16) for b in range(16)]
    yield "sieve", [dict(args=[n],expect=[k for k in range(2,n+1)
                    if all(k%d for d in range(2,k))]) for n in range(101)]


if __name__=="__main__":
    out = ROOT/"benchmarks/execution"
    predictions = [json.loads(line) for line in (out/"predictions.jsonl").read_text().splitlines()]
    patches = {r["task"]:r["patch"] for r in predictions if r["patch"]}
    originals = {name:source for name,source,_ in quix() if name in patches}
    summary = {}
    with Sandbox() as box:
        for name,cases in small_cases():
            source = originals[name]
            fixed = patched(source,patches[name])
            row = dict(calls=len(cases),before=0,after=0,regressions=0,errors={})
            for case in cases:
                original = box.call(source["text"],name,case)
                changed = box.call(fixed,name,case)
                fail = bool(violations(case,[],original))
                bad = bool(violations(case,[],changed))
                row["before"] += fail
                row["after"] += bad
                row["regressions"] += bad and not fail
                for label,result in [("before",original),("after",changed)]:
                    if "error" in result:
                        key = label+"_"+result["error"]
                        row["errors"][key] = row["errors"].get(key,0)+1
            summary[name] = row
    print(json.dumps(summary,sort_keys=True,indent=2))

