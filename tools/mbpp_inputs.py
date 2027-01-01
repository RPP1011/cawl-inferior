"""Prepare two fixed prompt conditions. No calls or submitted code are executed here."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import textwrap

from plus_run import run

REVISIONS = {
    "start":"722ace07e0c980aa8a99bccc7a54ae63d5f5faa0",
    "grammar":"babb57149510147c9f8ad8dab64569a64be831b4",
    "planner":"12f0aabf361b2a7a981acadc392f978be8cc422b",
}
MODES = ("raw","signature")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def with_signature(prompt):
    """Read only a plain positional example call, never evaluate its arguments."""
    if re.search(r"(?m)^[ \t]*def\s+\w+\s*\(",prompt):
        return prompt
    for line in prompt.splitlines():
        example = re.match(r"^\s*(?:>>>|assert)\s+(.+)",line)
        if not example:
            continue
        try:
            node = ast.parse(example[1],mode="eval").body
        except (SyntaxError,ValueError,RecursionError):
            continue
        if isinstance(node,ast.Compare):
            node = node.left
        if (not isinstance(node,ast.Call) or not isinstance(node.func,ast.Name)
                or node.keywords or any(isinstance(v,ast.Starred) for v in node.args)):
            continue
        params = ", ".join(f"arg{i}" for i in range(len(node.args)))
        body = prompt.strip()
        if not body.startswith(('"""',"'''")):
            body = '"""\n' + body + '\n"""'
        return f"def {node.func.id}({params}):\n" + textwrap.indent(body,"    ")
    return prompt


def project(official,public):
    """Only these columns cross the grader boundary. The entry point validates replies."""
    with public.open("x") as out, official.open() as data:
        for line in data:
            r = json.loads(line)
            print(json.dumps({k:r[k] for k in ("task_id","prompt","entry_point")}),file=out)


def inputs(public,mode):
    rows = [json.loads(line) for line in public.read_text().splitlines()]
    if mode not in MODES or any(set(r)!={"task_id","prompt","entry_point"} for r in rows):
        raise ValueError("Unexpected public input format")
    if mode=="signature":
        for r in rows:
            r["prompt"] = with_signature(r["prompt"])
    return rows


def generate(public,engine,mode,out):
    commit = subprocess.check_output(["git","-C",engine,"rev-parse","HEAD"],text=True).strip()
    if commit not in REVISIONS.values():
        raise ValueError("Unregistered engine")
    protocol = dict(dataset="mbpp",version="v0.2.0",mode=mode,public_sha256=sha(public))
    run(engine,out,inputs(public,mode),protocol)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action",required=True)
    prep = sub.add_parser("project")
    prep.add_argument("official",type=Path)
    prep.add_argument("public",type=Path)
    gen = sub.add_parser("generate")
    gen.add_argument("public",type=Path)
    gen.add_argument("engine",type=Path)
    gen.add_argument("mode",choices=MODES)
    gen.add_argument("out",type=Path)
    args = cli.parse_args()
    if args.action=="project":
        project(args.official,args.public)
    else:
        generate(args.public,args.engine,args.mode,args.out)
