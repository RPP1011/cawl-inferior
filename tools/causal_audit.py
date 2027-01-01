"""Measure which evidence survives the frozen input contract. No grades are read."""
import ast
from collections import Counter
from pathlib import Path
import re
import json
import sys

from causal_swe import records, live
from causal_repair import examples


def audit(folder):
    metrics=Counter()
    syntax=Counter()
    detail=[]
    for row,(_,trace) in zip(live(["problem_statement"]),records(folder,"causal"),strict=True):
        text=row["problem_statement"]
        assertions=[]
        for line in text.splitlines():
            line=line.strip().strip(chr(96)).removeprefix(">>> ").strip()
            if not line.startswith("assert "):
                continue
            try:
                node,=ast.parse(line).body
                if isinstance(node,ast.Assert):
                    assertions.append(node.test)
            except (SyntaxError,ValueError,RecursionError):
                pass
        calls=[n for expr in assertions for n in ast.walk(expr) if isinstance(n,ast.Call)]
        edges=trace.get("causality",{}).get("sites",[])
        syntax.update(n["rule"] for n in edges)
        flags=dict(word_assert=bool(re.search(r"\bassert\b",text)),standalone_assertion=bool(assertions),
                   assertion_calls=bool(calls),simple_name_call=any(isinstance(c.func,ast.Name) for c in calls),
                   accepted_assertion=bool(examples(text)),file_frame=bool(re.search(r'File .+?, line \d+, in ',text)),
                   candidate_frame=any(n["frame"] for n in edges),linked=bool(edges))
        metrics.update({k:int(v) for k,v in flags.items()})
        detail.append(dict(instance_id=row["instance_id"],**flags))
    (folder/"evidence.jsonl").write_text("".join(json.dumps(r)+"\n" for r in detail))
    return dict(issues=len(detail),reports_with=metrics,linked_sites_by_rule=syntax)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
