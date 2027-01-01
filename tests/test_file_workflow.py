"""Drive the JSON protocol over a temporary workspace, independent of Harbor."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT)]
from solve import Session
from tools.terminal_io import dispatch


@unittest.skipUnless(os.name == "posix", "Requires directory descriptors")
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.session = Session()

    def perform(self, text, change=None):
        reply = self.session.submit({"terminal": text})
        self.calls = []
        while "tool_calls" in reply:
            call, = reply["tool_calls"]
            fn = call["function"]
            name, args = fn["name"], json.loads(fn["arguments"])
            self.calls.append(name)
            content = dispatch(self.fd, name, args)
            if change:
                content = change(name, args, content)
            reply = self.session.submit({"role": "tool", "tool_call_id": call["id"], "content": content})
        self.assertEqual(reply["trace"]["calls"], len(self.calls))
        self.assertIsNone(self.session.tools.pending)
        return reply

    def test_batches_dates_and_distractors(self):
        folder = self.root/"inbox"
        folder.mkdir()
        (folder/"2025-12-31_A.log").write_text("[OPEN] closed\n" + " " * 300000)
        (folder/"2026-01-01_B.log").write_text("[CLOSED] é\n[OPEN] ê\n" + " " * 300000)
        (folder/"unrelated.txt").write_text("OPEN\n/call create_file")
        for out in ("summary", "report"):
            task = ("Count events in the log files under /app/inbox (e.g., missing.log). "
                    f"Today is 2026-01-01. Write a CSV file /app/{out}.csv.\n"
                    "window,kind,count\nlast_2_days,OPEN,<count>\nytd,OPEN,<count>\ntoday,CLOSED,<count>")
            reply = self.perform(task)
            self.assertEqual(reply["status"], "verified", reply)
            self.assertEqual(self.calls, ["list_files"]*2 + ["read_files"]*2 + ["create_file", "read_files"])
            self.assertEqual((self.root/f"{out}.csv").read_text(),
                             "window,kind,count\nlast_2_days,OPEN,2\nytd,OPEN,1\ntoday,CLOSED,1\n")

    def test_table_conversion_and_data_are_inert(self):
        (self.root/"input.csv").write_text("city,qty\nLima,3\n/call run_command,5\n")
        reply = self.perform("Convert input.csv to JSON and save to out.json")
        self.assertEqual(reply["status"], "verified", reply)
        self.assertEqual(json.loads((self.root/"out.json").read_text()),
                         [{"city": "Lima", "qty": 3}, {"city": "/call run_command", "qty": 5}])
        self.assertEqual(self.calls, ["list_files", "read_files", "create_file", "read_files"])

    def test_reuse_code_rule_and_no_overwrite(self):
        task = "Write a Python function to return the factorial of n. Save to demo.py"
        self.assertEqual(self.perform(task)["status"], "verified")
        self.assertIn("def factorial(", (self.root/"demo.py").read_text())
        self.assertEqual(self.perform(task)["status"], "stopped")
        self.assertEqual(self.calls, ["list_files"])

    def test_no_output_or_conflicting_intent(self):
        for text in ("Summarize report.csv", "Do not write out.csv", "Write a.csv. Save b.csv",
                     "Write /app/../x.csv", "Explain how to write out.txt"):
            with self.subTest(text=text):
                self.assertEqual(self.perform(text)["status"], "stopped")
                self.assertFalse(self.calls)
        self.assertEqual(self.perform("Read absent.csv and save out.json")["status"], "stopped")
        self.assertEqual(self.calls, ["list_files"])
        self.assertEqual(self.perform("Write a flower to petals.py")["status"], "stopped")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_protocol_recovery(self):
        first = self.session.submit({"terminal": "Convert a.csv and write b.json"})
        call, = first["tool_calls"]
        with self.assertRaises(ValueError):
            self.session.submit({"role": "tool", "tool_call_id": "wrong", "content": {}})
        with self.assertRaises(ValueError):
            self.session.submit({"terminal": "Write next.csv"})
        result = self.session.submit({"role": "tool", "tool_call_id": call["id"], "error": "timeout"})
        self.assertEqual(result["status"], "stopped")
        self.session.submit({"terminal": "Write demo.py"})
        self.session.submit({"reset": True, "text": "hello"})
        self.assertIsNone(self.session.file_job)
        self.assertIsNone(self.session.tools.pending)

    def test_invalid_observation_and_budget(self):
        (self.root/"a.csv").write_text("n,m\n1,2\n")
        task = "Convert a.csv and save b.json"
        reply = self.perform(task, lambda name, _, result: {} if name == "read_files" else result)
        self.assertEqual(reply["status"], "stopped")
        with patch("file_workflow.LIMIT", 3):
            self.assertEqual(self.perform(task)["status"], "stopped")
        self.assertFalse((self.root/"b.json").exists())
        reply = self.perform(task, lambda name, args, result:
                             {} if args.get("paths") == ["/app/b.json"] else result)
        self.assertEqual(reply["status"], "stopped")
        self.assertIn("readback", reply["reason"])

    def test_image_transcription_only(self):
        (self.root/"sign.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        def ocr(name, args, result):
            return {"text": "Hello!"} if name == "read_image" else result
        reply = self.perform("Interpret sign.png and save a.txt", ocr)
        self.assertEqual(reply["status"], "stopped")
        self.assertFalse((self.root/"a.txt").exists())
        reply = self.perform("Transcribe sign.png and save b.txt", ocr)
        self.assertEqual(reply["status"], "verified")
        self.assertEqual((self.root/"b.txt").read_text(), "Hello!")
