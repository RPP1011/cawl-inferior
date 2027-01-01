"""Pinned data for the intervention trial. Fetches environment fixtures, never solutions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from raw_data import ROOT, retrieve
from terminal_pilot import BASE

FOLDER=ROOT/"benchmarks/causal"
REVISION="dab87cb04e8200db52ed385e6cb91af853a29595"
LIVE=ROOT/"data/causal-live.parquet"
URL="https://huggingface.co/datasets/SWE-bench-Live/SWE-bench-Live/resolve/"+REVISION+"/data/verified-00000-of-00001.parquet"


def live(fields=()):
    import pyarrow.parquet as pq
    if sha256(LIVE.read_bytes()).hexdigest()!="f2817a7366127c0f151ebd41190b2b65c995a9f4566d27b5255da873b1eb250f":
        raise ValueError("Unexpected Live Verified snapshot")
    manifest=(FOLDER/"live.txt").read_text()
    repos={s.split()[2] for s in manifest.splitlines()}
    rows=[r for r in pq.read_table(LIVE,columns=["instance_id","base_commit","repo",*fields]).to_pylist()
          if r["repo"] in repos]
    if "".join(f'{r["instance_id"]} {r["base_commit"]} {r["repo"]}\n' for r in rows)!=manifest:
        raise ValueError("Changed Live task order or membership")
    return rows


def swe():
    from fresh_swe import fetch
    retrieve(URL,LIVE)
    commits={r["base_commit"]:r for r in live()}
    with ThreadPoolExecutor(6) as workers:
        if not all(workers.map(fetch,commits.values())):
            raise ValueError("Some base files missing.")


WHEELS={"one":"numpy==2.3.0","graph":"rdflib==7.1.4",
        "stack":"numpy==2.3.2 pandas==2.3.2 matplotlib==3.10.6 scipy==1.16.1",
        "check":"numpy==2.3.4 pandas==2.3.3 matplotlib==3.10.7 scipy==1.16.3",
        "common":"pytest==8.4.1 pytest-json-ctrf==0.3.5"}


def terminal(root):
    packages=root/"packages"
    for key,requirements in WHEELS.items():
        path=packages/key
        if not path.exists():
            subprocess.run([sys.executable,"-m","pip","download","--dest",str(path),
                "--only-binary=:all:","--python-version","3.13","--abi","cp313",
                "--platform","manylinux_2_28_x86_64","--platform","manylinux_2_27_x86_64",
                "--platform","manylinux2014_x86_64",*requirements.split()],check=True)
    source=root/"upstream"
    tasks=json.loads((FOLDER/"terminal.json").read_text())
    def fetch(item):
        name,size=item
        dest=source/name
        if size:
            retrieve(BASE+name,dest)
        else:
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.touch()
        if dest.stat().st_size!=size:
            raise ValueError("Unexpected fixture size "+name)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch,[(t+"/"+f,n) for t,m in tasks.items() for f,n in m.items()]))
    for name in tasks:
        target=root/"offline"/name
        shutil.copytree(source/name,target)
        env=target/"environment"
        dockerfile=env/"Dockerfile"
        text=dockerfile.read_text()
        lines=[s for s in text.splitlines() if s.startswith("#")]
        lines+=["FROM python:3.13-slim-bookworm","WORKDIR /app"]
        for key in ("one","stack"):
            if WHEELS[key].split()[0] in text:
                shutil.copytree(packages/key,env/"wheels")
                lines.extend(["COPY wheels /tmp/wheels",
                              "RUN python -m pip install --no-index --find-links=/tmp/wheels "+WHEELS[key]])
        lines.extend(s for s in text.splitlines() if s.startswith(("COPY ","ENV ")))
        dockerfile.write_text("\n".join(lines)+"\n")
        tests=target/"tests"
        script=tests/"test.sh"
        text=script.read_text()
        pins=re.findall(r"[\w-]+==[\d.]+",text)
        if not set(WHEELS["common"].split())<=set(pins):
            raise ValueError("Unrecognized grader pins.")
        for key in ("common","check","graph"):
            if WHEELS[key].split()[0] in pins:
                shutil.copytree(packages/key,tests/"wheels",dirs_exist_ok=True)
        start=text.index("# Check if")
        prefix=text[:text.index("# Install curl")] if "# Install curl" in text else text[:start]
        preflight=text[start:text.index("fi\n",start)+3]
        setup="python3 -m pip install --no-index --find-links=/tests/wheels "+" ".join(pins)+" || exit 2\n"
        script.write_text(prefix+preflight+setup+"python3 -m "+text[text.index("pytest --ctrf"):])
        for rel in tasks[name]:
            if rel not in ("environment/Dockerfile","tests/test.sh"):
                if (target/rel).read_bytes()!=(source/name/rel).read_bytes():
                    raise ValueError("Task changed during setup.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--swe",action="store_true")
    parser.add_argument("--terminal",type=Path)
    args=parser.parse_args()
    if args.swe:
        swe()
    if args.terminal:
        terminal(args.terminal)
