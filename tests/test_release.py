"""Offline regression tests for the public source tree."""

import ast
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from solve import Session
from demo import scene_groups
from concepts.induce import captions
from tools.clarify import run


class ReleaseTests(unittest.TestCase):
    def test_frozen_core(self):
        size = 0
        paths = set()
        for line in (ROOT / "benchmarks/core.sha256").read_text().splitlines():
            digest, name = line.split("  ")
            path = ROOT / name
            self.assertNotIn(path, paths)
            paths.add(path)
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, name)
            size += len(data)
        self.assertEqual(size, 373989)

    def test_contrastive_questions(self):
        self.assertEqual(
            run(), dict(languages=48, queries=48, cases=528, before=264, after=528)
        )

    def test_grammar_and_session_isolation(self):
        session = Session()
        result = session.submit(
            {
                "teach": [["dax", "R"], ["zup", "B"], ["dax twice", "R R"]],
                "run": "zup twice",
            }
        )
        self.assertEqual(result["answer"], "B B")
        self.assertEqual(session.submit({"run": "dax twice"})["answer"], "R R")
        with self.assertRaises(ValueError):
            Session().submit({"run": "dax twice"})
        session.submit({"reset": True})
        with self.assertRaises(ValueError):
            session.submit({"run": "dax twice"})

    def test_event_tracking(self):
        q = "Nora went to the garden. Nora went to the kitchen. Where is Nora?"
        self.assertEqual(Session().submit({"understand": q})["answer"], "kitchen")

    def test_concepts(self):
        observed = {tuple(sorted(group)) for group in captions(list(scene_groups()))}
        self.assertEqual(
            observed,
            {("dax", "kivo", "mep"), ("luno", "pav", "tem"), ("naro", "wug", "zil")},
        )

    def test_documented_examples(self):
        examples = re.findall(
            r"```jsonl\n(.*?)```", (ROOT / "docs/usage.md").read_text(), re.S
        )
        proc = subprocess.run(
            [sys.executable, "-BS", str(ROOT / "src/solve.py")],
            input="".join(examples),
            check=True,
            text=True,
            capture_output=True,
        )
        a, b, c, d, e, f = map(json.loads, proc.stdout.splitlines())
        self.assertEqual(
            (a["answer"], b["answer"], c["reset"], d["answer"], e["answers"]),
            ("B B", "R R", True, "7", ["12"]),
        )
        self.assertEqual(f["source"], "code")
        self.assertEqual(ast.parse(f["answer"]).body[0].name, "total")

    def test_readme_assets(self):
        for path in (ROOT / "README.md", ROOT / "README.zh-CN.md"):
            refs = re.findall(r"\]\(([^)]+)\)", path.read_text())
            self.assertEqual(refs.count("docs/assets/cover.png"), 1)
            self.assertIn("](docs/assets/cover.png)](src/)", path.read_text())
            for ref in refs:
                target = ROOT / ref
                if ref == "src/":
                    self.assertTrue((target / "solve.py").is_file(), ref)
                else:
                    self.assertTrue(target.is_file(), ref)

    def test_headline_scores(self):
        with (ROOT / "benchmarks/results.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        with (ROOT / "benchmarks/outcomes.csv").open() as f:
            scores = list(csv.reader(f))
        names = scores[0][2:]
        self.assertEqual(
            {r[0] for r in scores[1:]},
            {"BBH", "bAbI", "SCAN", "SICK", "PAWS", "HumanEval"},
        )
        for task in {r[0] for r in scores[1:]}:
            sample = [row for row in scores[1:] if row[0] == task]
            self.assertEqual(len(sample), len({row[1] for row in sample}))
            header = next(row for row in rows if task in row)
            results = {
                row[1].split(" (")[0]: row[header.index(task)]
                for row in rows
                if row and row[0] == header[0]
            }
            self.assertEqual(len(sample), int(results["Items"]))
            for i, name in enumerate(names):
                total = sum(int(r[i + 2]) for r in sample)
                self.assertEqual(total, int(results[name]), (task, name))
                if i:
                    self.assertLess(total, int(results[names[0]]), (task, name))


if __name__ == "__main__":
    unittest.main()
