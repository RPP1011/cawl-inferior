"""Exercise the local scoring protocol without downloading benchmark data."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.benchmark_tools import grade, predict


class BenchmarkTests(unittest.TestCase):
    def test_prediction_uses_only_prompt_and_supplied_signatures(self):
        row = {
            "question": [[{"role": "user", "content": "What is the square of 2.5?"}]],
            "function": [{
                "name": "numeric.square",
                "parameters": {
                    "type": "dict",
                    "properties": {"x": {"type": "float"}},
                    "required": ["x"],
                },
            }],
        }
        self.assertEqual(predict(row), ("numeric.square", {"x": 2.5}))

    def test_grading_omissions_extras_and_types(self):
        truth = {"f": {"items": [[1, 2]], "mode": ["", "fast"]}}
        self.assertEqual(grade(("f", {"items": [1, 2]}), truth), "match")
        self.assertEqual(grade(("f", {"items": [1, 2], "mode": "fast"}), truth), "match")
        for args in ({}, {"items": [True, 2]}, {"items": [2, 1]}, {"items": [1, 2], "x": 3}):
            self.assertEqual(grade(("f", args), truth), "wrong_arguments")
        self.assertEqual(grade(("g", {}), truth), "wrong_function")
        self.assertEqual(grade(None, truth), "no_call")
        self.assertEqual(grade(("g", {}), None), "false_call")
        self.assertEqual(grade(None, None), "correct_abstention")
