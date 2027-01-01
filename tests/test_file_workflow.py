"""Drive the JSON protocol over a temporary workspace, independent of Harbor."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import random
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
    def test_two_verified_jobs_with_plan_checkpoint(self):
        from tools.plan_demo import demo
        trace = demo()
        self.assertEqual(trace["matching_rows"], 2)
        self.assertIn("1 of 2 steps complete", trace["after_restart"])
        self.assertIn(trace["steps"][1], trace["after_restart"])
        for i, key in enumerate(("first", "second"), 1):
            self.assertEqual(trace[key]["done"], i)
            self.assertTrue(trace[key]["evidence"]["fresh"])
            self.assertEqual(trace[key]["evidence"]["status"], "pass")
            self.assertEqual(trace[key]["calls"].count("create_file"), 1)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.session = Session()

    def perform(self, text, change=None,discover=False):
        reply = self.session.submit({"terminal": text,"discover":discover})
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

    def test_ground_an_unnamed_input_through_an_observed_field(self):
        files={"inventory.csv":"city,stock\nLima,3\nParis,8\n",
               "other.csv":"city,owner\nLima,Nia\nParis,Ed\n"}
        for name,content in files.items():
            (self.root/name).write_text(content)
        data={"/app/"+k:v for k,v in files.items()}
        self.session.submit({"world":{"raw":{"terminal":"\n".join(data),"files":data}}})
        job="Convert the CSV with stock to JSON and save to out.json"
        self.assertEqual(self.perform(job)["status"],"stopped")
        self.assertEqual(self.perform("Convert the CSV to JSON and save to out.json",discover=True)["status"],"stopped")
        result=self.perform(job,discover=True)
        self.assertEqual(result["status"],"verified",result)
        self.assertIn("stock",result["trace"]["inferred_input"]["evidence"])
        self.assertEqual(json.loads((self.root/"out.json").read_text())[1]["stock"],8)

    def test_clipped_evidence_cannot_decide_between_two_inputs(self):
        content="city,stock\nLima,3\nParis,8\n"
        for name in ("first.csv","last.csv"):
            (self.root/name).write_text(content)
        for text in ("x"*1025,"\n".join("/app/ref"+str(i)+".bin" for i in range(300))):
            files={"/app/first.csv":content,"/app/other.txt":text,"/app/last.csv":content}
            self.session.submit({"world":{"raw":{"files":files}}})
            result=self.perform("Convert the CSV with stock to JSON and save to out.json",discover=True)
            self.assertEqual(result["trace"]["inference_skipped"],"Incomplete observation")
            self.assertNotIn("inferred_input",result["trace"])
            self.assertEqual(result["status"],"stopped")
            self.assertFalse((self.root/"out.json").exists())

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
            plans = self.session.submit({"world":{"inspect":True}})["terminal"]["report_plans"]
            self.assertEqual([self.session.submit({"world":{"program":p}})["answer"] for p in plans], [2,1,1])
            self.assertEqual(self.session.submit({"text":"Sum count in buckets"})["answer"], 3)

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

    def test_counterfactual_event_streams(self):
        # The same prompt on each side of the pair, with one extra event on the second.
        rng = random.Random(131)
        for i in range(32):
            ref = rng.choice([date(2024, 3, 1), date(2027, 1, 1), date(2028, 2, 29), date(2029, 7, 10)])
            span = rng.randint(2, 19)
            kinds = [f"k{n}" for n in rng.sample(range(10000), 2)]
            labels = [f"past_{span}_days", "this_month", "today", "all"]
            rows = [(k, w) for k in kinds for w in labels]
            rng.shuffle(rows)
            fields = ["kind", "interval", "count"]
            rng.shuffle(fields)
            fmt, sep = ("csv", ",") if i % 2 else ("tsv", "\t")
            folder = self.root / f"bucket_{i}"
            folder.mkdir()
            output = self.root / f"totals_{i}.{fmt}"
            events = [(rng.randint(-2, 40), rng.choice([*kinds, "other"])) for _ in range(60)]
            events.extend([(span, kinds[1]), (span-1, kinds[1])])

            def table(fill):
                lines = [sep.join(fields)]
                for kind, window in rows:
                    days = {"all": None, "today": 1, "this_month": ref.day, labels[0]: span}[window]
                    value = sum(k == kind and (days is None or 0 <= age < days) for age, k in events)
                    row = {"kind": kind, "interval": window, "count": str(value) if fill else "?"}
                    lines.append(sep.join(row[key] for key in fields))
                return "\n".join(lines)+"\n"

            intent = rng.choice(["Export to", "Write the table to", "Save as", "Produce"])
            task = (f"As of {ref}, count events in /app/{folder.name}. "
                    f"{intent} /app/{output.name}.\n" + table(False))
            for extra in (False, True):
                if extra:
                    events.append((0, kinds[0]))
                lines = [f"{ref-timedelta(days=age)} [{k}]\n" for age, k in events]
                (folder/"a.txt").write_text("".join(lines[::2]))
                (folder/"b.txt").write_text("".join(lines[1::2]))
                with self.subTest(i=i, extra=extra):
                    result = self.perform(task)
                    self.assertEqual(result["status"], "verified", result)
                    self.assertEqual(output.read_text(), table(True))
                    output.unlink()

    def test_output_scope_and_constraints(self):
        from file_workflow import paths
        self.assertEqual(paths("See how to begin. Write an ID without spaces (e.g. 42) to /app/id.txt."),
                         ([], "/app/id.txt"))
        self.assertEqual(paths("Export to items.json. You do not need to sort the data."),
                         ([], "/app/items.json"))
        for text in ("Show me how to write out.csv", "How to write a.csv?", "Write one.csv or two.csv",
                     "Write one.csv and two.csv", "Do not need to create out.txt",
                     "Transcribe a.png without writing b.txt"):
            with self.subTest(text=text):
                self.assertEqual(self.perform(text)["status"], "stopped")
                self.assertFalse(self.calls)
        (self.root/"input.csv").write_text("item,price\ncarrot,1\n")
        reply = self.perform("Read input.csv. Write the table without commas to out.csv")
        self.assertIn("formatting constraint", reply["reason"])
        self.assertFalse((self.root/"out.csv").exists())

    def test_table_to_story_to_map_to_file(self):
        (self.root/"in.csv").write_text("item,kg\nparcel,7\nbox,3\n")
        self.assertEqual(self.perform("Convert in.csv to JSON and write out.json")["status"], "verified")
        def world(**kwargs):
            return self.session.submit({"world": kwargs})
        facts = ("The star marks the port. The circle marks the bank. "
                 "Eva is at the port. Eva took the parcel. The box is at the bank.")
        scene = {"instances":[{"concept":"star","position":[0,1]}, {"concept":"circle","position":[3,2]}]}
        query = {"from":"output", "op":"sum","field":"kg","where":[["item","left","bank"]]}
        answer = world(scene=scene, facts=facts, program=query, save="weight")
        self.assertEqual(answer["answer"], 7)
        self.assertTrue(answer["graph"][0]["origin"].startswith("terminal/"))
        self.assertEqual(world(question="Count operations where op = read_files")["answer"], 2)
        task = {"program":"weight", "output":"/app/weight.json", "expect":7}
        self.assertEqual(self.perform(task)["status"], "verified")
        self.assertEqual(json.loads((self.root/"weight.json").read_text()), 7)
        self.assertEqual(world(collection="artifacts")["rows"][0]["bytes"], 2)
        self.assertEqual(world(inspect=True)["terminal"]["execution"]["status"], "passed")
        self.assertEqual(world(question="Sum value in output")["answer"], 7)
        self.assertEqual(world(program="weight")["status"], "unknown")

    def test_constraint_blocks_writes_and_readback_failure_is_observable(self):
        self.session.submit({"world":{"observe":{"xs":[{"x":3}]}}})
        job = {"program":{"from":"xs","op":"sum","field":"x"}, "output":"/app/amount.txt", "expect":4}
        self.assertEqual(self.perform(job)["status"], "stopped")
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root/"amount.txt").exists())
        self.assertEqual(self.session.submit({"world":{"collection":"goals"}})["rows"][0]["constraint"], "failed")
        reply = self.perform(dict(job,expect=3), lambda name, _, value: {} if name=="read_files" else value)
        self.assertEqual(reply["status"], "stopped")
        state = self.session.submit({"world":{"inspect":True}})
        self.assertNotIn("artifacts", state["collections"])
        self.assertNotIn("output", state["collections"])
        self.assertEqual(state["terminal"]["goal"]["status"], "stopped")

    def test_terminal_can_emit_python_from_a_saved_plan(self):
        self.session.submit({"world":{"observe":{"samples":[{"a":2}]},
                                      "program":{"from":"samples","op":"max","field":"a"}, "save":"high"}})
        self.assertEqual(self.perform({"program":"high","output":"/app/high.py"})["status"], "verified")
        self.assertIn("return max(values)", (self.root/"high.py").read_text())
        for path in ("/tmp/anything.py", "/app/../escape.py", "/app/.secret", "/app/anything.sh"):
            with self.assertRaises(ValueError):
                self.perform({"program":"high", "output":path})
