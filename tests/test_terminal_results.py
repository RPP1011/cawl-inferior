"""A stopped agent and a broken verifier should yield different outcomes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.terminal_results import trial


class ResultTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        (self.path/"agent").mkdir()
        (self.path/"verifier").mkdir()
        (self.path/"agent/cawl.json").write_text(json.dumps(dict(source="terminal", status="verified", commands=3)))
        data = dict(task_name="demo", task_checksum="hash", agent_info=dict(name="test"), reward_valid=True,
                    exception_info=None, verifier_result=dict(rewards=dict(reward=0.0)),
                    agent_execution=dict(started_at="2026-01-01T00:00:00", finished_at="2026-01-01T00:00:01"))
        (self.path/"result.json").write_text(json.dumps(data))
        (self.path/"verifier/reward.txt").write_text("0")
        self.checks = dict(tests=1, passed=0, failed=1, skipped=0, pending=0, other=0)

    def grade(self):
        data = dict(results=dict(summary=self.checks, tests=[dict(status="failed")]))
        (self.path/"verifier/ctrf.json").write_text(json.dumps(data))
        return trial(self.path)

    def test_grade_is_independent_of_readback(self):
        result = self.grade()
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["agent_seconds"], 1)
        self.assertEqual(result["reward"], 0)

    def test_reject_missing_skipped_and_contradictory_results(self):
        with self.assertRaises(FileNotFoundError):
            trial(self.path)
        self.checks.update(failed=0, skipped=1)
        with self.assertRaises(ValueError):
            self.grade()
        self.checks.update(skipped=0, passed=1)
        with self.assertRaises(ValueError):
            self.grade()
