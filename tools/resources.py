"""Build optional Cawl resources from local archives. Nothing is downloaded."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
KB = SRC / "kb"
CONCEPTS = SRC / "concepts"
STORE = CONCEPTS / "store"
INPUTS = {
    "library": {
        "simple.parquet": "31bded16768a47c286becd292079122f5d7d4397a17b87d4250a00ccd581e6f0",
        "wordnet.zip": "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59",
    },
    "semantic": {
        "captions.zip": "4cfd70132527b80933105e5829dc9034eaab9573482e2e680abbab6130244817"
    },
    "science": {
        "ARC.zip": "6d2d5ab50b2ceec6ba5f79c921be77cf2de712ea25a2b3f4fff3acc101cecfa0"
    },
}


INPUTS["relations"] = INPUTS["dictionary"] = {"wordnet.zip": INPUTS["library"]["wordnet.zip"]}


def run(*command, **kwargs):
    subprocess.run(
        command,
        cwd=SRC,
        check=True,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        **kwargs,
    )


def build(source, binary):
    run(os.environ.get("CXX", "c++"), "-std=c++17", "-O3", source, "-o", binary)


def semantic(data):
    if not (KB / "library.db").is_file():
        raise SystemExit("Build the library first.")
    STORE.mkdir(exist_ok=True)
    with (
        ZipFile(data / "captions.zip") as z,
        (STORE / "coco_train.jsonl").open("w", encoding="utf8") as out,
    ):
        for item in json.loads(z.read("dataset_coco.json"))["images"]:
            if item["split"] == "train":
                print(
                    json.dumps(
                        [s["raw"].strip() for s in item["sentences"]],
                        ensure_ascii=False,
                    ),
                    file=out,
                )
    for name in ("induce", "kinds", "families", "leads", "second_source"):
        run(sys.executable, "-B", CONCEPTS / (name + ".py"))
    for name in ("learn_spans", "neighborhood"):
        run(sys.executable, "-B", "-m", "concepts." + name)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "cooccur"
        build(CONCEPTS / "cooccur.cpp", binary)
        with (
            (STORE / "articles.tmp").open("rb") as articles,
            (STORE / "topics.json").open("wb") as out,
        ):
            run(binary, stdin=articles, stdout=out)
    (STORE / "articles.tmp").unlink()


def science(data):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "index"
        build(SRC / "index.cpp", src)
        build(SRC / "retrieve.cpp", KB / "retrieve")
        with ZipFile(data / "ARC.zip") as z:
            path = next(
                p
                for p in z.namelist()
                if "corpus" in p.lower() and p.lower().endswith(".txt")
            )
            with (
                z.open(path) as corpus,
                subprocess.Popen([src], cwd=SRC, stdin=subprocess.PIPE) as proc,
            ):
                with proc.stdin:
                    shutil.copyfileobj(corpus, proc.stdin)
                if proc.wait():
                    raise SystemExit("Indexing failed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=INPUTS)
    parser.add_argument("directory", type=Path, nargs="?", default=ROOT / "data")
    args = parser.parse_args()
    data = args.directory.resolve()
    for name, expected in INPUTS[args.profile].items():
        path = data / name
        if not path.is_file():
            raise SystemExit(f"Supply {path}. See docs/resources.md")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise SystemExit(f"Unexpected digest for {path}. See docs/resources.md")
    if args.profile=="relations":
        import sqlite3
        from contextlib import closing
        from library import relations
        target = KB/"library.db"
        if not target.is_file() or target.is_symlink():
            raise SystemExit("Supply a local dictionary or library build first.")
        with closing(sqlite3.connect(target)) as db, ZipFile(data/"wordnet.zip") as archive:
            if db.execute("select 1 from sqlite_master where name='wordnet_links'").fetchone():
                raise SystemExit("Relations already installed.")
            relations(db,archive)
    elif args.profile in ("dictionary", "library"):
        flags = ["--dictionary-only"] if args.profile == "dictionary" else []
        run(sys.executable, "-B", ROOT / "tools/library.py", data, *flags)
    elif args.profile == "science":
        science(data)
    else:
        semantic(data)
