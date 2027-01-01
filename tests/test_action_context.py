from itertools import combinations
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from test_action_semantics import transition


class PredictionTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        self.s.submit({"world":{"actions":{"scan":{}}}})

    def observe(self,*rows):
        return self.s.submit({"world":{"transitions":list(rows),"hypotheses":"scan"}})

    def predict(self,state):
        return self.s.submit({"world":{"predict_action":{"action":"scan","before":state}}})

    def test_joint_rejections_keep_alternatives_and_ask(self):
        data=self.observe(transition("success",["paid","local"],["sent"]),transition("failed",[]))
        self.assertEqual(data["count"],3)
        self.assertEqual(data["necessary"],[])
        self.assertEqual(data["constraints"],[dict(evidence="failed",at_least_one=["local","paid"])])
        self.assertEqual(data["distinguishing"]["rejecting"],2)
        self.assertEqual(self.predict(["paid"])["status"],"unknown")
        self.assertEqual(self.predict([])["applicable"],False)
        self.assertEqual(self.predict(["paid","local"])["after"],["sent"])
        # A forecast never supplies the missing evidence to the planner.
        self.assertEqual(self.s.submit({"procedure":{"use_actions":["scan"],"initial":["paid","local"],
                                                     "goal":["sent"]}})["status"],"clarify")
        learned=self.observe(transition("resolution",["paid"],["sent"]))
        self.assertEqual(learned["count"],1)
        self.assertEqual(learned["necessary"],["paid"])
        self.assertEqual(self.predict(["local"])["status"],"rejected")
        self.assertEqual(self.predict(["paid"])["after"],["sent"])
        self.assertEqual(self.s.submit({"procedure":{"use_actions":["scan"],"initial":["paid"],
                                                     "goal":["sent"]}})["answer"],["scan"])

    def test_exhaustive_interpretations_match_symbolic_decisions(self):
        rows=[transition("ok",["a","b","c"],["d"]),transition("no1",["a"]),transition("no2",["b"])]
        result=self.observe(*rows)
        possible=[set(s) for n in range(4) for s in combinations("abc",n)
                  if not set(s)<={"a"} and not set(s)<={"b"}]
        self.assertEqual(len(possible),result["count"])
        for n in range(4):
            for sample in combinations("abc",n):
                predictions={hyp<=set(sample) for hyp in possible}
                self.assertEqual(self.predict(list(sample))["applicable"],
                                 next(iter(predictions)) if len(predictions)==1 else None)

    def test_known_applicability_does_not_imply_known_effect(self):
        self.observe(transition("one",[],["seen"]))
        out=self.predict(["fragile"])
        self.assertTrue(out["applicable"])
        self.assertEqual(out["uncertain"],["fragile"])
        self.assertIsNone(out["after"])
        self.assertEqual(out["certain"]["present"],["seen"])
        self.observe(transition("two",["fragile"],["seen","fragile"]))
        self.assertEqual(self.predict(["fragile"])["after"],["fragile","seen"])
        self.assertIsNone(self.predict({"present":[]})["after"])

    def test_missing_contradictory_and_partial_evidence(self):
        self.assertEqual(self.predict([])["status"],"unknown")
        self.observe(transition("one",["a"],["b"]),transition("incomplete",{"present":[]}))
        self.assertEqual(self.predict({"present":[]})["check"],["a"])
        self.assertEqual(self.predict(["unrelated"])["status"],"unknown")
        self.observe(transition("two",["a"],["a"]))
        self.assertEqual(self.predict(["a"])["status"],"conflict")

    def test_large_symbolic_version_space(self):
        facts=["f"+str(i) for i in range(40)]
        out=self.observe(transition("one",facts,["ok"]),transition("rejected",[]))
        self.assertIsNone(out["count"])
        self.assertEqual(out["examples"],[])
        self.assertIsNotNone(out["distinguishing"])
        self.assertEqual(self.predict(facts)["after"],["ok"])
        self.assertIsNone(self.predict(["f8"])["applicable"])
