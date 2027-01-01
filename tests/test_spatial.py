"""Regression tests for scene projection, grammar transfer and host boundaries."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from solve import Session
from tools.benchmark_vision import metrics, vqa_score
from tools.trace_request import trace


def panels(*rows):
    return {"structure": {"panels": [
        {"position": [x, y], "size": [w, h]} for x, y, w, h in rows]}}


PAIR = panels((80, 180, 70, 20), (170, 60, 20, 30))
THREE = panels((10, 50, 10, 20), (110, 50, 20, 20), (190, 50, 30, 20))


class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.session = Session()

    def ask(self, question, scene=PAIR):
        return self.session.submit(dict(scene=scene, question=question))

    def test_area_and_independent_axes(self):
        result = self.ask("Is the larger panel on the left?")
        self.assertEqual(result["answer"], "yes")
        self.assertEqual(result["objects"][0]["area"], 1400)
        self.assertEqual([s["query"][0] for s in result["steps"]], ["winner", "winner", "affect"])
        self.assertEqual(set(result["steps"][-1]["proof"]), {"/structure/panels/0", "/structure/panels/1"})
        self.assertEqual(self.ask("Which panel is smallest?")["answer"], "panel_2")
        self.assertEqual(self.ask("Is panel_2 above panel_1?")["answer"], "yes")
        self.assertEqual(self.ask("Is panel_2 larger than panel_1?")["answer"], "no")
        self.assertEqual(self.ask("Where is panel_1 relative to panel_2?")["answer"], "Southwest")
        self.assertEqual(self.ask("Is panel_1 left of panel_3?", THREE)["answer"], "yes")
        self.assertEqual(self.ask("What is right of panel_1?", THREE)["answer"], "panel_2")

    def test_abstain_on_ambiguous_or_missing_measurements(self):
        tied = panels((10, 20, 20, 10), (11, 20, 10, 20), (11, 80, 10, 10))
        for q, data in [("Is panel_2 left of panel_3?", tied),
                        ("What is right of panel_1?", tied),
                        ("Which panel is largest?", tied),
                        ("Is the larger panel above the smaller one?", THREE),
                        ("Which panel is widest?", PAIR),
                        ("Is panel_5 left of panel_1?", PAIR),
                        ("Which panel is biggest?", {}),
                        ("Where is panel_1 relative to panel_2?", THREE)]:
            with self.subTest(question=q):
                self.assertIsNone(self.ask(q, data)["answer"])

    def test_learned_navigation(self):
        self.session.submit({"teach": [["dax", "left"], ["zup", "right"],
                                       ["dax twice", "left left"], ["dax then zup", "left right"]]})
        for data, expected in [(THREE, "panel_3"),
                               (panels((1, 1, 1, 1), (3, 1, 1, 1), (2, 1, 1, 1)), "panel_2")]:
            out = self.session.submit(dict(scene=data, run="zup twice", start="panel_1"))
            self.assertEqual(out["grammar"]["answer"], "right right")
            self.assertTrue(out["grammar"]["trace"])
            self.assertEqual(out["answer"], expected)
        unknown = self.session.submit(dict(scene=PAIR, run="nonsense", start="panel_1"))
        self.assertIsNone(unknown["answer"])

    def test_taught_question_crosses_tool_boundary(self):
        self.session.submit({"teach": [["dax", "the largest panel"], ["zup", "the smallest panel"],
                                       ["west", "what is left of"], ["east", "what is right of"],
                                       ["dax ka west", "what is left of the largest panel"]]})
        call, = self.session.submit(dict(scene="frame", run="zup ka east"))["tool_calls"]
        self.assertEqual(call["function"]["name"], "inspect_scene")
        self.assertEqual(json.loads(call["function"]["arguments"]), {"asset_id": "frame"})
        with self.assertRaises(ValueError):
            self.session.submit(dict(role="tool", tool_call_id="wrong", content=PAIR))
        result = self.session.submit(dict(role="tool", tool_call_id=call["id"], content=json.dumps(THREE)))
        self.assertEqual(result["answer"], "panel_2")
        self.assertEqual(result["grammar"]["answer"], "what is right of the smallest panel")
        self.assertEqual(result["tool_call_id"], call["id"])

    def test_opaque_id_and_tool_lifecycle(self):
        with self.assertRaises(ValueError):
            self.ask("Which panel is largest?", "../unsafe")
        call = self.ask("Which panel is largest?", "image")["tool_calls"][0]
        with self.assertRaises(ValueError):
            self.ask("Which panel is smallest?")
        error = self.session.submit(dict(role="tool", tool_call_id=call["id"], error="Unavailable"))
        self.assertEqual(error["source"], "tool_error")
        call = self.ask("Which panel is largest?", "image")["tool_calls"][0]
        self.session.submit(dict(reset=True))
        with self.assertRaises(ValueError):
            self.session.submit(dict(role="tool", tool_call_id=call["id"], content=PAIR))
        self.assertEqual(self.ask("Which panel is largest?")["answer"], "panel_1")

    def test_named_detections(self):
        data = {"instances": [dict(concept="person", position=[5, 10]),
                              dict(concept="person", position=[20, 5]),
                              dict(concept="bus", color="red", position=[120, 40])]}
        self.assertEqual(self.ask("What color is the bus?", data)["answer"], "red")
        self.assertEqual(self.ask("How many people are in the image?", data)["answer"], "2")
        self.assertEqual(self.ask("Is there a bus?", data)["answer"], "yes")
        self.assertIsNone(self.ask("Is there a plane?", data)["answer"])
        self.assertIsNone(self.ask("Is the person left of the bus?", data)["answer"])
        self.assertEqual(self.ask("Is instance_1 left of the bus?", data)["answer"], "yes")

    def test_validation(self):
        for scene in [None, {"structure": []}, {"instances": [{}]*65},
                      panels((1, 1, 0, 1)), panels((True, 1, 2, 3)), panels((float("nan"), 1, 1, 1))]:
            with self.assertRaises(ValueError):
                self.ask("Which panel is smallest?", scene)
        with self.assertRaises(ValueError):
            self.session.submit(dict(scene=PAIR, question="Is panel_1 larger?", run="dax"))

    def test_tracing_preserves_session_and_profiler(self):
        previous = sys.getprofile()
        req = dict(scene=PAIR, question="Is panel_1 left of panel_2?")
        result = trace(self.session, req)
        self.assertEqual(result["response"], self.session.submit(req))
        self.assertIn("language.query", {row["function"] for row in result["returns"]})
        with self.assertRaises(ValueError):
            trace(self.session, {"scene": None})
        self.assertIs(sys.getprofile(), previous)

    def test_jsonl_with_no_site_packages(self):
        data = [dict(scene=PAIR, question="Is the larger panel left of the smaller one?"),
                dict(scene=PAIR, question="Is panel_2 right of panel_1?")]
        proc = subprocess.run([sys.executable, "-BS", str(ROOT / "src/solve.py")],
                              input="".join(json.dumps(x)+"\n" for x in data),
                              text=True, capture_output=True, check=True)
        self.assertEqual([json.loads(x)["answer"] for x in proc.stdout.splitlines()], ["yes", "yes"])

    def test_vqa_consensus_and_coverage(self):
        for n, expected in enumerate((0, .3, .6, .9, 1, 1)):
            gold = [{"answer": "two"}]*n + [{"answer": "zero"}]*(10-n)
            self.assertEqual(vqa_score("2", gold), expected)
            self.assertEqual(vqa_score(None, gold), 0)
        scored = metrics([dict(prediction="2", score=.9, ms=2),
                          dict(prediction=None, score=0, ms=4)])
        self.assertEqual((scored["score"], scored["coverage"], scored["conditional"]), (.45, .5, .9))
