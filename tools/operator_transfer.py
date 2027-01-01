"""Targeted tests of compositions. Test oracles stay outside Cawl and the sandbox."""
import argparse
import json
import math
from pathlib import Path
from random import Random
import subprocess
import sys

from operator_trial import ENGINE


def specs():
    # No complete (projection, terminal) demonstrations appear in training.
    # Hold out all generated probes beyond a single illustrative call.
    return [
        ("rows","Order the ledger by the third column.",lambda a:sorted(a,key=lambda v:v[2])),
        ("rows","Return the first field for each record.",lambda a:[v[0] for v in a]),
        ("rows","Select the record with the minimum second component.",lambda a:min(a,key=lambda v:v[1])),
        ("rows","Sort in descending order by last column.",lambda a:sorted(a,key=lambda v:v[-1],reverse=True)),
        ("rows","Find the total of the fourth field.",lambda a:sum(v[3] for v in a)),
        ("rows","Sort according to the absolute value of the second column.",lambda a:sorted(a,key=lambda v:abs(v[1]))),
        ("rows","Rank by length of the first field.",lambda a:sorted(a,key=lambda v:len(v[0]))),
        ("rows","Collect the square of the third component for each record.",lambda a:[v[2]**2 for v in a]),
        ("lists","Return the row with the smallest sum.",lambda a:min(a,key=sum)),
        ("lists","Sort by the number of distinct entries.",lambda a:sorted(a,key=lambda v:len(set(v)))),
        ("lists","Order by product of entries.",lambda a:sorted(a,key=math.prod)),
        ("lists","Choose the longest row.",lambda a:max(a,key=len)),
        ("words","Sort labels ignoring case.",lambda a:sorted(a,key=str.lower)),
        ("words","Return the last character for every word.",lambda a:[v[-1] for v in a]),
        ("words","Find the total length of all names.",lambda a:sum(map(len,a))),
        ("words","Keep the shortest word.",lambda a:min(a,key=len)),
        ("numbers","Select the value of greatest magnitude.",lambda a:max(a,key=abs)),
        ("numbers","Sort by distance from zero.",lambda a:sorted(a,key=abs)),
        ("numbers","Return the sum of squares.",lambda a:sum(v*v for v in a)),
        ("numbers","Order by distance from ten.",lambda a:sorted(a,key=lambda x:abs(x-10))),
    ]


def sample(rng,kind,size):
    def word():
        return "".join(rng.choices("AaCbXpq",k=rng.randint(1,7)))
    def number():
        return rng.randint(-9,9)
    make = {"words":word, "numbers":number,
            "lists":lambda:[number() for _ in range(rng.randint(1,6))],
            "rows":lambda:[word(),number(),number(),number(),number()]}[kind]
    return [make() for _ in range(size)]


def run(engine):
    if subprocess.check_output(["git","-C",engine,"rev-parse","HEAD"],text=True).strip()!=ENGINE:
        raise ValueError("Wrong revision")
    sys.path.insert(0,str(engine.resolve()/"src"))
    from solve import Session
    from world_execution import Sandbox, validate
    rng = Random(23044)
    rows = []
    modes = ("disabled","uniform","learned")
    with Sandbox() as box:
        for kind,description,oracle in specs():
            example = sample(rng,kind,4)
            prompt = f'def process(data):\n    """{description}\n    process({example!r}) == {oracle(example)!r}\n    """'
            tests = [sample(rng,kind,1+i%9) for i in range(24)]
            memo = {}
            answers = {}
            for mode in modes:
                response = Session(ranking=mode).submit({"text":prompt})
                answer = response["answer"]
                try:
                    validate(answer,"process")
                except ValueError:
                    answers[mode] = dict(submitted=False,passed=0)
                    continue
                if answer not in memo:
                    correct = 0
                    for items in tests:
                        result = box.call(answer,"process",dict(args=[items]))
                        if ("value" in result and result["value"]==oracle(items)
                                and result["before"]==result["after"]):
                            correct += 1
                    memo[answer] = correct
                answers[mode] = dict(submitted=True,passed=memo[answer],program=answer)
            rows.append(dict(prompt=prompt,tests=len(tests),answers=answers))
    return dict(commit=ENGINE,solved={mode:sum(r["answers"][mode]["passed"]==r["tests"] for r in rows)
                                     for mode in modes},tasks=len(rows),results=rows)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("engine",type=Path)
    print(json.dumps(run(cli.parse_args().engine),indent=2))
