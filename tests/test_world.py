"""Two sources of evidence can be changed independently."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from shared_world import SharedWorld, clauses


MAP = {"origin": "test", "instances": [
    {"concept": "red circle", "position": [40, 80], "color": "red"},
    {"concept": "green star", "position": [90, 20]},
    {"concept": "blue square", "position": [160, 120]},
]}
KEY = ("The red circle represents a warehouse. The blue square marks a hospital. "
       "The green star stands for a station.")
START = "A truck is currently at the warehouse."
ROUTE = "Which direction should the truck travel to reach the hospital?"


class SharedWorldTests(unittest.TestCase):
    def test_direction_and_evidence(self):
        w = SharedWorld(MAP, clauses(KEY + " " + START))
        out = w.respond(None, question=ROUTE)
        self.assertEqual(out["answer"], "Southeast")
        self.assertEqual(out["evidence"]["/facts/3"], START.rstrip("."))
        self.assertEqual(out["evidence"]["/instances/2"]["name"], "blue square")
        self.assertEqual(w.respond(None, question="Is the truck left of the hospital?")["answer"], "yes")
        self.assertIsNone(w.respond(None, question="What color is the truck?")["answer"])

    def test_partial_information(self):
        for w in [SharedWorld(MAP), SharedWorld(None, clauses(KEY+" "+START)),
                  SharedWorld(MAP, clauses(START)), SharedWorld(MAP, clauses(KEY))]:
            self.assertIsNone(w.respond(None, question=ROUTE)["answer"])
        repeated = {"instances": MAP["instances"] + [MAP["instances"][0]]}
        w = SharedWorld(repeated, clauses(KEY+" "+START))
        self.assertIsNone(w.respond(None, question=ROUTE)["answer"])
        self.assertIsNone(w.snapshot()["bindings"]["warehouse"])

    def test_transfer_and_move(self):
        w = SharedWorld(MAP, clauses(KEY + " Eva is at the warehouse. Eva took the parcel. "
                                    "Omar is at the hospital. Eva gave the parcel to Omar. "
                                    "Omar went to the station."))
        result = w.respond(None, question="Where is the parcel relative to the hospital?")
        self.assertEqual(result["answer"], "Northwest")
        self.assertIn("/facts/6", result["evidence"])
        self.assertIn("/facts/7", result["evidence"])
        self.assertNotIn("/facts/5", result["evidence"])
        self.assertEqual(w.respond(None, question="Where is the parcel?")["answer"], "station")
        self.assertEqual(w.respond(None, question="Who has the parcel?")["answer"], "omar")

    def test_aligned_panels_and_symbolic_size(self):
        scene = {"structure": {"panels": [
            {"position": [44, 50], "size": [20, 20]},
            {"position": [101, 50], "size": [10, 15]}]}}
        text = "The larger panel represents a warehouse. The smaller panel represents a hospital."
        w = SharedWorld(scene, clauses(text + " " + START))
        self.assertEqual(w.respond(None, question=ROUTE)["answer"], "East")
        self.assertEqual(w.respond(None, question="What is left of the hospital?")["answer"], "warehouse")

    def test_invalid_updates(self):
        for bad in ["The blue square marks a warehouse.", "The station went to Rome."]:
            with self.assertRaises(ValueError):
                SharedWorld(MAP, clauses(KEY + " " + bad))

    def test_unrecognized_fact_is_kept_without_changing_the_map(self):
        w = SharedWorld(MAP, clauses(KEY + " " + START + " The moon shines."))
        self.assertEqual(w.respond(None, question=ROUTE)["answer"],
                         SharedWorld(MAP, clauses(KEY + " " + START)).respond(None, question=ROUTE)["answer"])
        self.assertEqual([w.facts[int(path.rsplit("/", 1)[1])] for path, _ in w.unread], ["The moon shines"])


class WorldSessionTests(unittest.TestCase):
    def setUp(self):
        from solve import Session
        self.session = Session()

    def world(self, **kwargs):
        return self.session.submit({"world": kwargs})

    def test_incremental_and_isolated(self):
        from solve import Session
        self.world(facts=KEY)
        self.world(scene=MAP)
        self.world(facts=START)
        self.assertEqual(self.world(question=ROUTE)["answer"], "Southeast")
        self.assertEqual(self.world(facts="The truck went to the station.", question=ROUTE)["answer"],
                         "Southeast")
        self.assertEqual(self.world(question="Where is the truck?")["answer"], "station")
        self.assertIsNone(Session().submit({"world": {"question": ROUTE}})["answer"])
        self.assertIsNone(self.session.submit({"scene": MAP, "question": ROUTE})["answer"])
        self.session.submit({"reset": True})
        self.assertIsNone(self.world(question=ROUTE)["answer"])

    def test_atomic_update_and_rebinding(self):
        self.world(scene=MAP, facts=KEY+" "+START)
        before = self.world(inspect=True)
        with self.assertRaises(ValueError):
            self.world(scene={}, facts="The green star marks a warehouse.")
        self.assertEqual(before, self.world(inspect=True))
        changed = {"instances": [dict(x, position=[200-x["position"][0], x["position"][1]])
                                 for x in reversed(MAP["instances"])]}
        self.assertEqual(self.world(scene=changed, question=ROUTE)["answer"], "Southwest")
        self.assertIsNone(self.world(scene={}, question=ROUTE)["answer"])
        self.assertEqual(self.world(clear=True, inspect=True)["facts"], ())

    def test_world_tool_suspends_and_commits_once(self):
        import json
        pending = self.world(scene="map", facts=KEY+" "+START, question=ROUTE)
        call, = pending["tool_calls"]
        self.assertEqual(json.loads(call["function"]["arguments"]), {"asset_id": "map"})
        with self.assertRaises(ValueError):
            self.session.submit({"role": "tool", "tool_call_id": "other", "content": MAP})
        with self.assertRaises(ValueError):
            self.world(inspect=True)
        out = self.session.submit(dict(role="tool", tool_call_id=call["id"], content=json.dumps(MAP)))
        self.assertEqual(out["answer"], "Southeast")
        self.assertEqual(self.world(question=ROUTE)["answer"], out["answer"])
        with self.assertRaises(ValueError):
            self.session.submit(dict(role="tool", tool_call_id=call["id"], content=MAP))

    def test_tool_error_or_malformed_scene_does_not_commit(self):
        self.world(scene=MAP, facts=KEY+" "+START)
        for failure in (dict(error="no image"), dict(content={"instances": [None]})):
            pending = self.world(clear=True, scene="bad", facts="Ada is at the park.")
            response = dict(role="tool", tool_call_id=pending["tool_calls"][0]["id"], **failure)
            if "error" in response:
                self.assertEqual(self.session.submit(response)["source"], "tool_error")
            else:
                with self.assertRaises(ValueError):
                    self.session.submit(response)
            self.assertEqual(self.world(question=ROUTE)["answer"], "Southeast")

    def test_learned_command_resolves_landmark(self):
        self.session.submit({"teach": [["dax", "left"], ["zup", "right"], ["dax twice", "left left"]]})
        self.world(facts=KEY+" "+START, scene=MAP)
        result = self.world(run="zup twice", start="truck")
        self.assertEqual(result["grammar"]["answer"], "right right")
        self.assertEqual(result["answer"], "hospital")
        self.assertIn("/facts/1", result["evidence"])


class MapTests(unittest.TestCase):
    def test_count_and_candidate_set(self):
        w = SharedWorld(MAP, clauses(KEY))
        self.assertEqual(w.respond(None, question="How many objects are in the Northwest of the hospital?")["answer"], "2")
        q = "Which landmark is in the Northwest of the hospital?"
        self.assertIsNone(w.respond(None, question=q)["answer"])
        self.assertEqual(w.respond(None, question=q, options=("warehouse", "hospital"))["answer"], "warehouse")
        self.assertEqual(w.respond(None, question="In which direction is the hospital relative to the station?")["answer"], "Southeast")
        self.assertEqual(w.respond(None, question="Is the hospital directly below the station?")["answer"], "no")

    def test_turns_depend_on_legend_and_pixels(self):
        data = {"instances": [dict(concept=c+" block", color=c, position=[x,y]) for c,x,y in
                              [("red",0,0),("blue",1,0),("blue",2,0),("green",2,1)]]}
        q = "How many right turns are there in the path from S to E?"
        for a,b,gold in [("red","green","1"),("green","red","0")]:
            facts = clauses(f"The {a} block marks S. The {b} block marks E. The blue block marks the path.")
            self.assertEqual(SharedWorld(data, facts).respond(None, question=q)["answer"], gold)
            self.assertIsNone(SharedWorld({}, facts).respond(None, question=q)["answer"])
        self.assertIsNone(SharedWorld(data).respond(None, question=q)["answer"])


class DemoTests(unittest.TestCase):
    def test_offline_script_and_dialogue(self):
        import json
        import subprocess
        questions = [{"world": {"question": ROUTE}},
                     {"world": {"facts": "The truck went to the station.", "question": ROUTE}}]
        output = subprocess.run([sys.executable, "-BS", str(ROOT/"tools/world_demo.py"), "--jsonl"],
                                input="".join(json.dumps(q)+"\n" for q in questions),
                                text=True, capture_output=True, check=True)
        self.assertEqual([json.loads(line)["answer"] for line in output.stdout.splitlines()],
                         ["Southeast", "Southwest"])
