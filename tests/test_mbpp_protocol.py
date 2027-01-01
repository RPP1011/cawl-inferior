"""Protocol checks with artificial examples. No benchmark data or external calls."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from mbpp_inputs import inputs, project, with_signature
from mbpp_grade import statuses
from mbpp_report import verify_replay


class PublicInputs(unittest.TestCase):
    def test_project_and_ignore_private_fields(self):
        with TemporaryDirectory() as tmp:
            official,public = Path(tmp)/"all",Path(tmp)/"public"
            r = dict(task_id="toy",prompt="assert inspect_item(9) == 2",
                     entry_point="other_name",canonical_solution="forbidden",plus_input=["private"])
            official.write_text(json.dumps(r)+"\n")
            project(official,public)
            self.assertNotIn("forbidden",public.read_text())
            self.assertNotIn("private",public.read_text())
            self.assertEqual(inputs(public,"raw")[0]["prompt"],r["prompt"])
            # The grading name may not repair or supply the inferred header.
            prefix = inputs(public,"signature")[0]["prompt"].splitlines()[0]
            self.assertEqual(prefix,"def inspect_item(arg0):")
            public.write_text(official.read_text())
            with self.assertRaises(ValueError):
                inputs(public,"raw")

    def test_adapter_reads_shape_only(self):
        prompt = '"""Desc\nassert paint([1,2,3], (4,5)) == 7\n"""'
        self.assertTrue(with_signature(prompt).startswith("def paint(arg0, arg1):"))
        self.assertTrue(with_signature(">>> quote(unknown())\n2").startswith("def quote(arg0):"))
        for text in ("def f(a):\n    pass","no call here","assert x(y=4) == 9",
                     "assert obj.f(y) == 2","assert star(*a) == 0"):
            self.assertEqual(with_signature(text),text)


class PairedGrades(unittest.TestCase):
    def test_replay_only_accepts_timing_variation(self):
        def replay(seconds,route):
            return {"arm":({"hashes":{"predictions.jsonl":"a"}},
                           [dict(seconds=seconds,route=route)],{"task":"solution"})}
        verify_replay(replay(1,"code"),replay(2,"code"))
        with self.assertRaises(ValueError):
            verify_replay(replay(1,"code"),replay(1,"clarify-code"))

    def test_match_by_id_and_source_digest(self):
        # Identical sources on different tasks still have independent grades.
        samples = {("a","source"):None,("b","source"):None}
        rows = [["b","source","fail","fail"],["a","source","pass","fail"]]
        self.assertEqual(statuses(rows,samples)["a","source"],["pass","fail"])
        for invalid in (rows[:1],rows+rows,rows+[["b","other","fail","fail"]],
                        [rows[0],["a","source","pass",None]]):
            with self.assertRaises(ValueError):
                statuses(invalid,samples)
