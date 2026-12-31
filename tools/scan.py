"""Relearn a SCAN split, asking only for selected short training examples."""

import argparse
import hashlib
import json
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rulelab.elicitation import ask
from rulelab.rewrite import Grammar

SPLITS = ["addprim_jump", "length", "simple", "addprim_turn_left"]
LETTERS = dict(
    I_JUMP="J", I_LOOK="O", I_RUN="R", I_WALK="W", I_TURN_LEFT="L", I_TURN_RIGHT="T"
)


def load(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        src, dst = line.removeprefix("IN: ").split(" OUT: ")
        yield tuple(src.split()), tuple(dst.split())


def evaluate(directory, split, seed, comparison=False):
    digests = dict(
        line.split()[::-1]
        for line in (ROOT / "benchmarks/scan.sha256").read_text().splitlines()
    )

    def dataset(stage):
        filename = f"tasks_{stage}_{split}.txt"
        matches = list(directory.rglob(filename))
        if len(matches) != 1:
            raise SystemExit(f"Expected one {filename} under {directory}")
        if hashlib.sha256(matches[0].read_bytes()).hexdigest() != digests[filename]:
            raise SystemExit(
                f"Unexpected file digest for {filename}. Use the original LF files."
            )
        return load(matches[0])

    pool = {x: y for x, y in dataset("train") if len(x) <= 4}
    grammar, log = ask(list(pool), pool.__getitem__, seed=seed)
    total = hits = 0
    test = dataset("test")
    if comparison:

        def encode(tokens):
            return tuple(LETTERS[y] for y in tokens)

        grammar = Grammar(
            [
                (tuple(row["prompt"].split()), encode(row["reply"].split()))
                for row in log
            ]
        )
        test = [(x, encode(y)) for x, y in random.Random(193201).sample(list(test), 32)]
    for x, y in test:
        total += 1
        hits += grammar.predict(x) == y
    return {
        "split": split,
        "seed": seed,
        "candidates": len(pool),
        "asked": len(log),
        "correct": hits,
        "tested": total,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local copy of brendenlake/SCAN")
    parser.add_argument(
        "--split",
        default="addprim_jump",
        choices=SPLITS,
    )
    parser.add_argument("--seed", type=int, default=1024)
    parser.add_argument(
        "--table",
        action="store_true",
        help="Recreate the 128-command comparison, fixed seed and four splits",
    )
    args = parser.parse_args()
    if args.table:
        if "--split" in sys.argv or "--seed" in sys.argv:
            parser.error("--table selects all splits and fixes seed 1024")
        rows = [evaluate(args.directory, s, 1024, True) for s in SPLITS]
        print(
            json.dumps(
                {
                    "splits": rows,
                    "correct": sum(r["correct"] for r in rows),
                    "tested": sum(r["tested"] for r in rows),
                }
            )
        )
        raise SystemExit
    print(json.dumps(evaluate(args.directory, args.split, args.seed)))
