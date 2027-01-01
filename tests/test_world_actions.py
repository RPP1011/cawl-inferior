from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def examples(reverse):
    def pair(a,b):
        return b+" "+a if reverse else a+" "+b
    return [["review","inspect"],["send","dispatch"],["red","box"],["blue","crate"],
            ["review red","inspect box"],["send blue","dispatch crate"],
            ["send zorf review",pair("dispatch","inspect")],
            ["review zorf send",pair("inspect","dispatch")],
            ["send red zorf review",pair("dispatch box","inspect")],
            ["send zorf review red",pair("dispatch","inspect box")]]


def schemas():
    params=[dict(name="item",field="id",**{"from":"items"})]
    return {"inspect":dict(parameters=params,adds=["checked $item"],tool="scan"),
            "dispatch":dict(parameters=params,adds=["sent $item"])}


class LearnedActions(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        self.s.submit({"world":{"actions":schemas(),"observe":{"items":[{"id":"lamp"},{"id":"desk"}]}}})

    def test_same_input_opposite_order_and_grounded_arguments(self):
        text="send lamp zorf review desk"
        for reverse in [True,False]:
            self.assertTrue(self.s.submit({"teach":examples(reverse)})["accepted"])
            with patch("procedure_language.read_order", side_effect=AssertionError):
                r=self.s.submit({"procedure":text})
            expected=["dispatch lamp","inspect desk"]
            self.assertEqual(r["answer"],expected[::-1] if reverse else expected)
            reading=r["reading"]
            self.assertEqual(reading["grammar"]["grounded"],["desk","lamp"])
            self.assertTrue(reading["grammar"]["trace"])
            self.assertEqual(next(x for x in reading["nodes"] if x["action"]=="inspect")["tool"],"scan")
            self.assertNotIn("lamp",self.s.notebook.g.lex)
            self.assertIsNone(self.s.tools.pending)

    def test_unknown_or_ambiguous_never_falls_back(self):
        for phrase in ("review lamp","send lamp then review lamp"):
            r=self.s.submit({"plan":{"name":"job","create":phrase}})
            self.assertEqual(r["status"],"clarify")
        self.s.submit({"teach":examples(True)})
        for phrase in ("send lamp then review lamp","send red","send","send widget"):
            r=self.s.submit({"plan":{"name":"job","create":phrase}})
            self.assertEqual(r["status"],"clarify")
        self.s.submit({"world":{"observe":{"items":[{"id":"lamp"},{"id":"lamp"}]}}})
        self.assertEqual(self.s.submit({"procedure":"review lamp"})["matches"],2)
        self.assertFalse(self.s.world.plans)

    def test_real_preconditions_and_frozen_reading(self):
        rules=schemas()
        rules["dispatch"]["requires"]=["checked $item"]
        self.s.submit({"world":{"actions":rules}})
        self.s.submit({"teach":examples(True)})
        self.assertEqual(self.s.submit({"procedure":"send lamp zorf review desk"})["status"],"unreachable")
        result=self.s.submit({"plan":{"name":"job","create":"send lamp zorf review lamp"}})
        self.s.submit({"teach":examples(False)})
        self.assertEqual(self.s.submit({"plan":"job"})["remaining"],["inspect lamp","dispatch lamp"])
        self.assertEqual(result["reading"]["nodes"][0]["proof"],["/tables/items/0"])
        self.assertEqual(self.s.submit({"text":"Select value in action_rules where relation = requires"})["answer"],
                         ["checked $item"])
        with self.assertRaises(ValueError):
            self.s.submit({"world":{"actions":{"dispatch":{"adds":["sent $undeclared"]}}}})
        self.assertEqual(self.s.submit({"procedure":"send lamp zorf review lamp"})["status"],"unreachable")
        self.s.submit({"world":{"actions":{}}})
        self.assertEqual(self.s.submit({"procedure":"Wait. Then inspect."})["answer"],["Wait","Inspect"])

    def test_missing_inputs_become_evidence_questions_only_for_learned_plans(self):
        actions=schemas()
        actions["inspect"]["requires"]=["available $item"]
        actions["dispatch"]["requires"]=["checked $item"]
        self.s.submit({"world":{"actions":actions}})
        self.s.submit({"teach":examples(True)})
        r=self.s.submit({"plan":{"name":"job","create":"send lamp zorf review lamp"}})
        self.assertEqual(r["status"],"blocked")
        self.assertNotIn("proposed_tool",r)
        self.assertEqual(r["needs"],["available lamp"])
        self.assertTrue(r["next_question"]["inferred"])
        with self.assertRaises(ValueError):
            self.s.submit({"plan":{"name":"job","answer":{"checked lamp":True},"evidence":"guess"}})
        r=self.s.submit({"plan":{"name":"job","answer":{"available lamp":True},"evidence":"receipt"}})
        self.assertEqual(r["proposed_tool"],dict(name="scan",arguments={"item":"lamp"}))
        self.assertEqual(r["remaining"],["inspect lamp","dispatch lamp"])
        self.assertIsNone(self.s.tools.pending)

    def test_catalog_cannot_bypass_action_contract(self):
        self.s.submit({"teach":examples(True)})
        spec={"instructions":"review desk","catalog":[{"name":"inspect"}]}
        self.assertEqual(self.s.submit({"procedure":spec})["status"],"clarify")
        spec["catalog"]=[{"name":"scan"}]
        r=self.s.submit({"procedure":spec})
        self.assertIn("checked desk",[v["fact"] for v in r["trace"]["links"]])
        self.assertEqual(r["reading"]["nodes"][0]["arguments"],{"item":"desk"})
