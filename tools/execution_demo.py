"""Reproduce the controlled sorting example and a same-session transfer check."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def task(function="process", seq="items", count="limit"):
    text = f"def {function}({seq}, {count}=None):\n    {seq}.sort()\n    return {seq}\n"
    return dict(source=dict(path="demo.py", focus=function, text=text),
                issue="Limit the number of results. Preserve the original list. Return a copy.",
                cases=[dict(args=[[3,1,2],1],expect=[1]), dict(args=[[4,3,2],2],expect=[2,3]),
                       dict(args=[[2,1],0],expect=[]), dict(args=[[3,2]],expect=[2,3])])


def run():
    session = Session()
    def observe(request):
        response = session.submit({"experiment":request})
        tables = {key:list(t.rows) for key,t in session.world.tables.items()}
        return dict(request=request, reply=response, world=tables)

    yield observe(dict(task(), issue="Limit the number of results."))
    yield observe(dict(task(), learn=True))
    renamed = task("ranked", "values", "size")
    yield observe(renamed)
    yield observe(dict(renamed, issue="Preserve the original list. Return a copy.",
                       cases=[dict(args=[[3,1,2],1],expect=[2,3]),dict(args=[[4,3,2],2],expect=[4]),
                              dict(args=[[4,2],0],expect=[2,4])]))


if __name__=="__main__":
    for row in run():
        print(json.dumps(row,allow_nan=False),flush=True)

