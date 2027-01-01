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
