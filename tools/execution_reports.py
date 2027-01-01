"""Measure the path from problem statements to executable Python repairs on unseen SWE-bench IDs."""
import json
from pathlib import Path
import re
import sys

from execution_split import fresh_reports, ROOT
sys.path.insert(0,str(ROOT/"src"))
from issue_examples import calls, eligible
from solve import Session
from benchmark_swe import sources
from fresh_swe import fetch


def infer(report):
    groups = calls(report["problem_statement"])
    target = eligible(groups)
    row = dict(instance_id=report["instance_id"],base_commit=report["base_commit"],
               calls=sum(map(len,groups.values())),model_patch="",model_name_or_path="cawl-execution")
    if not target:
        return dict(row,status="insufficient_or_ambiguous" if groups else "no_literal_calls")
    name,cases = target
    if not fetch(report):
        return dict(row,status="archive_unavailable")
    files = sources(report,False)
    paths = [p for p,text in files.items() if re.search(r"^def\s+"+re.escape(name)+r"\s*\(",text,re.M)]
    if len(paths)!=1:
        return dict(row,status="unresolved_target",matches=len(paths))
    path, = paths
    source = dict(path=path,text=files[path],focus=name)
    try:
        result = Session().submit({"experiment":dict(source=source,cases=cases)})
        return dict(row,status=result["trace"]["status"],model_patch=result["answer"] or "",
                    trace=result["trace"])
    except ValueError as exc:
        return dict(row,status="unsupported",reason=str(exc))


if __name__=="__main__":
    out = Path(sys.argv[1])
    with out.open("x") as f:
        for report in fresh_reports():
            print(json.dumps(infer(report),sort_keys=True),file=f,flush=True)

