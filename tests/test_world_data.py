"""Check the world through the public request protocol."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session

SCENE = {"instances": [{"concept": "star", "position": [2, 0], "color": "red"},
                       {"concept": "square", "position": [4, 1], "color": "blue"}]}
FACTS = ("The star marks the depot. The square marks the hospital. "
         "Mira is at the depot. Mira took the parcel. Eli is at the hospital.")
ROWS = [{"item": "parcel", "qty": 4}, {"item": "eli", "qty": 7}]


class DataTests(unittest.TestCase):
    def setUp(self):
        self.session = Session()
        self.world(scene=SCENE, facts=FACTS, observe={"orders": ROWS})

    def world(self, **data):
        return self.session.submit({"world": data})

    def rows(self, name):
        return self.world(collection=name)["rows"]

    def test_shared_views(self):
        self.assertEqual(self.rows("objects")[0]["x"], 2)
        self.assertEqual(self.rows("events")[-2]["op"], "take")
        self.assertEqual(self.rows("places")[0]["id"], "instance_1")
        self.assertEqual(self.rows("entities")[-1]["location"], "depot")
        self.world(facts="Mira gave the parcel to Eli.")
        self.assertEqual(self.rows("entities")[-1]["location"], "hospital")
        self.assertIn("/facts/5", self.world(collection="entities")["proof"][-1])
        self.assertEqual(self.rows("orders"), ROWS)
        self.assertEqual(self.world(inspect=True)["revision"], 2)

    def test_no_aliases_or_partial_observations(self):
        rows = [{"a": 1}]
        self.world(observe={"samples": rows})
        rows[0]["a"] = 99
        self.rows("samples")[0]["a"] = 3
        self.assertEqual(self.rows("samples")[0]["a"], 1)
        before = self.world(inspect=True)
        for obs in ({"objects": []}, {"x": [{}]}, {"a": [], "b": [{"key": []}]},
                    {"x": [{"n": float("inf")}]}, {"x": [{"n": 2}]*513}):
            with self.assertRaises(ValueError):
                self.world(facts="Mira went to the hospital.", observe=obs)
            self.assertEqual(self.world(inspect=True), before)
        self.world(clear=True, observe={"orders": []})
        self.assertEqual(self.rows("orders"), [])
        with self.assertRaises(ValueError):
            self.rows("objects")
        self.world(scene={"instances": []})
        self.assertEqual(self.rows("objects"), [])
        self.session.submit({"reset": True})
        self.assertEqual(self.world(inspect=True)["collections"], {})

    def test_program_rebinds_and_renders(self):
        import json
        import subprocess
        plan = {"from": "orders", "where": [["item", "left", "hospital"]], "op": "sum", "field": "qty"}
        out = self.world(program=plan, save="dispatch", expect=4, python=True)
        self.assertEqual(out["status"], "passed")
        self.assertEqual([n["op"] for n in out["graph"]], ["read", "filter", "project", "sum", "check"])
        self.assertEqual(out["graph"][1]["observed"], 1)
        self.assertTrue({"/facts/3", "/instances/0", "/tables/orders/0"} <= set(out["evidence"]))
        chain = out["groundings"]["parcel"]
        self.assertEqual(chain["object"], "instance_1")
        self.assertEqual([s["query"][0] for s in chain["steps"]], ["hold","place","represents"])
        chain["steps"][-1]["answer"] = "changed"
        self.assertEqual(self.world(program="dispatch")["groundings"]["parcel"]["steps"][-1]["answer"],
                         "instance_1")
        # Exercise only our fixed fixture and renderer in an isolated interpreter.
        script = out["python"] + "\nimport json, sys\nprint(compute(*json.load(sys.stdin)))"
        result = subprocess.run([sys.executable, "-IS", "-c", script], text=True, capture_output=True,
                                input=json.dumps([ROWS, out["positions"]]), check=True, timeout=5)
        self.assertEqual(int(result.stdout), out["answer"])
        plan["where"][0][1] = "right"
        out["graph"].clear()
        self.assertTrue(self.world(inspect=True)["last"]["graph"])
        self.assertEqual(self.world(program="dispatch", expect=0)["status"], "failed")
        changed = [dict(r, qty=9) for r in ROWS]
        self.assertEqual(self.world(program="dispatch", observe={"orders": changed})["answer"], 9)
        self.assertEqual(self.world(program="dispatch", facts="Mira gave the parcel to Eli.")["answer"], 0)
        self.world(facts="Eli went to the depot.")
        self.assertIsNone(self.world(inspect=True)["last"])
        self.assertEqual(self.world(program="dispatch")["answer"], 18)
        mirror = {"instances": [dict(o, position=[-o["position"][0], 1]) for o in SCENE["instances"]]}
        self.assertEqual(self.world(program="dispatch", scene=mirror)["answer"], 0)
        self.assertEqual(self.world(program="dispatch", scene={})["status"], "unknown")
        self.world(clear=True)
        with self.assertRaises(ValueError):
            self.world(program="dispatch")

    def test_controlled_language_and_taught_command(self):
        q = "Sum qty in orders where qty >= 3 and item is left of hospital"
        self.assertEqual(self.world(question=q)["answer"], 4)
        self.session.submit({"teach": [["dispatch", q]]})
        self.assertEqual(self.world(run="dispatch")["answer"], 4)
        for q, expected in [("Count events where op = take", 1), ("Count objects where color = red", 1),
                            ("Select name in entities where location = depot", ["mira", "parcel"]),
                            ("Min qty in orders", 4), ("Max x in objects", 4)]:
            self.assertEqual(self.world(question=q)["answer"], expected, q)

    def test_unknown_and_zero_are_different(self):
        for q in ("Sum label in orders", "Count orders where item = 3", "Count objects where area > 0"):
            self.assertEqual(self.world(question=q)["status"], "unknown")
        self.assertEqual(self.world(question="Count orders where qty < 0")["answer"], 0)
        self.assertIsNone(self.world(question="Max qty in orders where qty < 0")["answer"])
        before = self.world(inspect=True)
        for bad in ({"from":"orders", "op":"execute"}, {"op":"sum", "from":"orders"},
                    {"from":"orders", "op":"count", "where":[["qty","eval",1]]}):
            with self.assertRaises(ValueError):
                self.world(program=bad, observe={"orders":[]})
            self.assertEqual(self.world(inspect=True), before)

    def test_dialogue_and_tools_share_live_rows(self):
        self.assertEqual(self.session.submit({"text":"Where is the parcel?"})["answer"], "depot")
        request = {"text":"/call stock", "tools":[{"type":"function","function":{"name":"stock"}}],
                   "remember":"orders"}
        def begin():
            return self.session.submit(request)["tool_calls"][0]["id"]
        first = begin()
        with self.assertRaises(ValueError):
            self.session.submit({"role":"tool", "tool_call_id":"other", "content":[]})
        self.session.submit({"role":"tool", "tool_call_id":first, "content":[{"item":"mira","qty":8}]})
        self.assertIn(first, self.world(collection="orders")["origin"])
        question = {"text": "Sum qty in orders where item is left of hospital"}
        self.assertEqual(self.session.submit(question)["answer"], 8)
        with self.assertRaises(ValueError):
            self.session.submit({"role":"tool", "tool_call_id":begin(), "content":[{"item":{}}]})
        self.session.submit({"role":"tool", "tool_call_id":begin(), "error":"offline"})
        self.assertEqual(self.session.submit(question)["answer"], 8)
        self.session.submit({"teach":[["dax","count orders"]]})
        self.assertEqual(self.world(run="dax")["answer"], 1)
        self.assertEqual(self.world(clear=True, collection="rules")["rows"][0]["prompt"], "dax")
        with self.assertRaises(ValueError):
            self.session.submit(dict(request, remember="entities"))
        self.assertIsNone(self.session.tools.pending)

    def test_learning_uses_counterexamples_and_never_guesses_among_ties(self):
        candidates = {"from":"orders", "where":[["item","left","hospital"]], "fields":["qty"]}
        one = [{"item":"parcel","qty":1}]
        first = self.world(observe={"orders":one}, learn=candidates, save="load", expect=1)
        self.assertEqual((first["status"], first["remaining"]), ("ambiguous",4))
        with self.assertRaises(ValueError):
            self.world(program="load")
        probe = self.world(observe={"orders":ROWS}, learn="load")
        self.assertEqual({c["answer"] for c in probe["checks"]}, {1,2,4,11})
        self.assertEqual(self.world(learn="load", expect=999)["status"], "conflict")
        self.assertEqual(self.world(learn="load", scene={}, expect=2)["status"], "unknown")
        self.assertEqual(self.world(inspect=True)["searches"]["load"]["remaining"], 4)
        learned = self.world(scene=SCENE, learn="load", expect=4)
        self.assertEqual(learned["status"], "identified")
        self.assertEqual(learned["program"]["op"], "sum")
        self.assertEqual(self.world(question="Count feedback where name = load")["answer"], 2)
        self.assertEqual(self.world(program="load", facts="Eli went to the depot.")["answer"], 11)
        self.assertEqual(self.world(program="load", facts="Mira went to the hospital.")["answer"], 7)
        self.assertEqual(self.world(learn="load", expect=100)["status"], "conflict")
        self.assertEqual(self.world(program="load")["answer"], 7)
        with self.assertRaises(ValueError):
            self.world(program="load", save="load")
        self.assertEqual(self.world(clear=True, inspect=True)["searches"], {})

    def test_search_shape_and_limits(self):
        for spec in ({"from":"orders","where":[["item","eval",1]]},
                     {"from":"orders","fields":["qty","qty"]},
                     {"from":"orders","where":[["qty",">",i] for i in range(5)]},
                     {"from":"feedback"}):
            with self.assertRaises(ValueError):
                self.world(learn=spec, save="tryit", expect=0)
        self.assertEqual(self.world(inspect=True)["searches"], {})

    def test_published_walkthrough(self):
        import json
        import re
        guide = Path(__file__).resolve().parents[1]/"docs/world-programs.md"
        examples = re.findall(r"```jsonl\n(.*?)```", guide.read_text(), re.S)
        session = Session()
        results = [session.submit(json.loads(line)) for block in examples for line in block.splitlines()]
        self.assertEqual([r["answer"] for r in results if r.get("answer") is not None], [4,0,11,11,7])
        self.assertEqual([r["status"] for r in results if "remaining" in r],
                         ["ambiguous","probe","identified"])
