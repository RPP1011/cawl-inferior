"""Offline checks for single-sample accounting. No grader or dataset needed."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from plus_grade import digest, frozen, summarize


class ProtocolTests(unittest.TestCase):
    def test_loader_cannot_replace_engine_for_lazy_imports(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from plus_run import check_engine
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root/'src'
            src.mkdir()
            path = src/'demo_engine.py'
            path.write_text('x = 1')
            module = SimpleNamespace(__file__=str(path))
            with patch.dict(sys.modules,demo_engine=module), patch.object(sys,'path',[str(src),*sys.path]):
                import base_data
                self.assertEqual(check_engine(root),{'demo_engine':digest('x = 1')})
                module.__file__ = str(root/'demo_engine.py')
                with self.assertRaisesRegex(ValueError,'Mixed model'):
                    check_engine(root)
                sys.path.insert(0,str(root))
                with self.assertRaisesRegex(ValueError,'import path'):
                    check_engine(root)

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

    def test_repeated_grades_exclude_drift_and_one_off_gains(self):
        from unittest.mock import patch
        from plus_compare import repeated

        def report(gains):
            arm = dict(commit="stable",predictions_sha256="same")
            return dict(baseline=arm,candidate=arm,protocol={"count":164},changes={
                "plus":dict(gains=gains,regressions=["loss"],unchanged_output_flips=["drift"])})
        with patch("plus_compare.compare",side_effect=[report(["new","drift","once"]),
                                                       report(["new","drift"])]):
            delta = repeated(Path("a"),Path("b"),Path("repeat"))["repeated_changes"]["plus"]
        self.assertEqual(delta,dict(gains=["new"],regressions=["loss"],net=0))
