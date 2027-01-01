"""Offline checks for single-sample accounting. No grader or dataset needed."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from plus_grade import digest, frozen, summarize


class ProtocolTests(unittest.TestCase):
    def test_both_suites_required_and_no_dropped_rows(self):
        trace = [dict(task_id=i, submitted=i!=4) for i in range(6)]
        grades = {0:["pass","pass"], 1:["fail","pass"], 2:["pass","fail"],
                  3:["timeout","pass"], 4:["pass","pass"]}
        result = summarize(trace,grades)
        self.assertEqual(result["passed"],dict(base=[0,2],plus=[0]))
        self.assertEqual(result["pass_at_1"],dict(base=2/6,plus=1/6))
        self.assertEqual(result["incomplete"],[5])
        self.assertEqual(result["timeouts"],[3])
        with self.assertRaises(ValueError):
            summarize(trace,{"unexpected":["pass","pass"]})

    def test_predictions_bound_to_replies_and_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace = root/"trace.jsonl"
            pred = root/"predictions.jsonl"
            trace.write_text(json.dumps(dict(task_id="a",submitted=True,reply_sha256=digest("source"))))
            pred.write_text(json.dumps(dict(task_id="a",solution="source")))
            def seal():
                (root/"inference.json").write_text(json.dumps(dict(
                    count=1,hashes={p.name:digest(p.read_text()) for p in (trace,pred)})))
            seal()
            self.assertEqual(frozen(root)[2],pred.read_text())
            pred.write_text(json.dumps(dict(task_id="a",solution="changed")))
            with self.assertRaisesRegex(ValueError,"Changed"):
                frozen(root)
            seal()
            with self.assertRaisesRegex(ValueError,"Unmatched"):
                frozen(root)
