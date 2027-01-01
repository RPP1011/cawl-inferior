"""Test opaque and original operators, validating each result outside Cawl."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import sys
import tarfile

from pyperplan.grounding import ground
from pyperplan.pddl.parser import Parser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from solve import Session

DOMAINS = "blocks gripper logistics miconic movie satellite".split()
DIGEST = "4d146e1b79f9c1542318acc415321b445f4644e4180887749c98fe7d747fc490"


def tasks(first=1,count=4):
    path = ROOT/"data/procedures.tar.gz"
    if sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("Wrong Pyperplan snapshot.")
    with tarfile.open(path) as archive:
        files = {m.name.partition("/")[2]:m for m in archive if m.isfile()}
        for domain in DOMAINS:
            def read(stem):
                return archive.extractfile(files[f"benchmarks/{domain}/{stem}.pddl"]).read().decode()
            for i in range(first,first+count):
                name = f"task{i:02}"
                parser = Parser("", "")
                parser.domInput = read("domain")
                parser.probInput = read(name)
                dom = parser.parse_domain(False)
                task = ground(parser.parse_problem(dom,False),remove_irrelevant_operators=False)
                yield f"{domain}/{name}",task


def encode(task, key, mode):
    rng = random.Random(key)
    operators = sorted(task.operators,key=lambda a:a.name)
    names = {f:f for f in sorted(task.facts | task.goals | task.initial_state)}
    if mode=="opaque":
        rng.shuffle(operators)
        codes = list(range(len(names)))
        rng.shuffle(codes)
        names = {k:f"f{i}" for k,i in zip(names,codes)}
    def facts(xs):
        return sorted(names[f] for f in xs)
    decode = {}
    rules = []
    for i,op in enumerate(operators):
        alias = f"a{i}" if mode=="opaque" else op.name
        assert alias not in decode
        decode[alias] = op
        rules.append(dict(name=alias,requires=facts(op.preconditions),adds=facts(op.add_effects),
                          removes=facts(op.del_effects-op.add_effects)))
    goal = facts(task.goals)
    if mode=="impossible":
        assert "never_supplied" not in names
        goal.append("never_supplied")
    return dict(steps=rules,initial=facts(task.initial_state),goal=goal),decode


def trial(task, key, mode):
    request,decode = encode(task,key,mode)
    try:
        result = Session().submit({"procedure":request})
    except ValueError as exc:
        return dict(status="unsupported",reason=str(exc),passed=False)
    sequence = result["answer"]
    state = task.initial_state
    steps = []
    for name in sequence or []:
        op = decode[name]
        if not op.applicable(state):
            return dict(status="invalid",passed=False)
        state = op.apply(state)
        steps.append(op.name)
    if mode=="impossible":
        passed = sequence is None and result["status"]=="unreachable"
    else:
        passed = sequence is not None and task.goal_reached(state)
    return dict(status=result["status"],passed=passed,actions=steps,states=result["trace"]["states"])


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path)
    cli.add_argument("--first", type=int, choices=[1,5], default=1)
    args = cli.parse_args()
    with args.output.open("x") as log:
        for key,task in tasks(args.first):
            modes = {m:trial(task,key,m) for m in ("original","opaque","impossible")}
            row = dict(task=key,operators=len(task.operators),**modes)
            print(json.dumps(row,sort_keys=True),file=log,flush=True)
            print(key,len(task.operators),[(s["status"],s["passed"]) for s in modes.values()],flush=True)
