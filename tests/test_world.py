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
        for bad in ["The moon shines.", "The blue square marks a warehouse.", "The station went to Rome."]:
            with self.assertRaises(ValueError):
                SharedWorld(MAP, clauses(KEY + " " + bad))
