from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from source_report import render


class SourceReportTests(unittest.TestCase):
    def test_escaped_patch_and_mismatched_grades(self):
        with TemporaryDirectory() as d:
            path = Path(d)
            patch = "+print('<script>')\n"
            trial = dict(instance_id="x", cohort="development", rule="guard",
                         status="ungraded", patch_sha256=sha256(patch.encode()).hexdigest())
            trace = dict(instance_id="x", cohort="development", route="guard", files=1,
                         base_commit="abc", ranking=[], skipped=[], scope="X", bindings={},
                         queries=[], candidates=1, rules={})
            (path/"trace.jsonl").write_text(json.dumps(trace))
            (path/"grades.json").write_text(json.dumps(dict(trials=[trial])))
            predictions = path/"predictions.jsonl"
            predictions.write_text(json.dumps(dict(instance_id="x", model_patch=patch)))
            report = render(path)
            self.assertIn("&lt;script&gt;", report)
            self.assertNotIn("<script>", report)
            self.assertIn("0/1 resolved", report)
            self.assertIn("ungraded", report)
            predictions.write_text(json.dumps(dict(instance_id="x", model_patch=patch+"+other")))
            with self.assertRaises(ValueError):
                render(path)
