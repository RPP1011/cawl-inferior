from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from test_world_actions import schemas,examples


def decision(**source):
    return dict(initial=["open"],goal=["closed"],
                questions={"paid":dict(ask="Has the invoice been paid?",otherwise="owed",**source)},
                steps=["Check when open. Add checked.",
                       "Deliver when checked and paid. Add closed.",
                       "Hold when checked and owed. Add closed."])


def lookup():
    return {"from":"invoices","where":[["id","=","x"]],"field":"paid"}


class QuestionTests(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)/"plan.db"
        self.s=Session(plan_db=self.path)

    def plan(self, **values):
        return self.s.submit({"plan":dict(name="order",**values)})

    def finish(self,action):
        token=self.plan(begin=action)["attempt"]
        return self.plan(complete=token,evidence="tick")

    def answer(self, value):
        return self.plan(answer={"paid":value},evidence="review")

    def test_prefix_and_corrections_persist(self):
        r=self.plan(create=decision())
        self.assertEqual(r["remaining"],["Check"])
        self.assertIsNone(r["total"])
        self.assertEqual(r["needs"],["paid"])
        self.assertEqual(r["supported"],[])
        self.assertEqual(self.finish("Check")["status"],"blocked")
        self.assertEqual([c["steps"] for c in self.plan()["alternatives"]],[["Hold"],["Deliver"]])
        msg=self.s.submit({"text":"What do we need to know?"})["answer"]
        self.assertIn("Has the invoice been paid?",msg)
        self.assertNotIn("None",msg)
        for a in ("Hold","Deliver"):
            with self.assertRaises(ValueError):
                self.plan(begin=a)
        self.assertEqual(self.answer(False)["remaining"],["Hold"])
        self.s=Session(plan_db=self.path)
        self.assertEqual(self.plan()["supported"],["owed"])
        self.assertEqual(self.answer(None)["status"],"blocked")
        self.assertEqual(self.answer(True)["remaining"],["Deliver"])
        result=self.finish("Deliver")
        self.assertEqual(result["completed"],["Check","Deliver"])
        self.assertEqual(result["status"],"complete")
        self.assertNotIn("paid",result["confirmed"])
        self.assertEqual(self.s.submit({"text":"Select status in plan_questions"})["answer"],["yes"])

    def test_unresolved_data_and_revocation_mid_attempt(self):
        self.plan(create=decision(**lookup()))
        self.finish("Check")

        def evidence(rows):
            self.s.submit({"world":{"observe":{"invoices":rows}}})
            return self.plan()

        yes={"id":"x","paid":True}
        no={"id":"x","paid":False}
        for rows in ([],[{"id":"y","paid":True}],[{"id":"x"}],[{"id":"x","paid":1}],
                     [yes,dict(no,paid=None)]):
            self.assertEqual(evidence(rows)["questions"][0]["status"],"unknown")
        self.assertEqual(evidence([yes,no])["next_question"]["status"],"conflict")
        self.assertIn("disagree",self.s.submit({"text":"What's next?"})["answer"])
        self.assertEqual(evidence([no])["current"],"Hold")
        token=self.plan(begin="Hold")["attempt"]
        self.assertEqual(evidence([yes])["status"],"blocked")
        with self.assertRaises(ValueError):
            self.plan(complete=token,evidence="wrong branch")
        self.plan(fail=token,evidence="changed")
        self.assertEqual(self.plan(replan=True)["current"],"Deliver")
        self.s=Session(plan_db=self.path)
        self.assertEqual(self.plan()["status"],"blocked")
        self.assertEqual(self.plan()["completed"],["Check"])

    def test_use_real_tool_protocol(self):
        self.plan(create=decision(tool="lookup",**lookup()))
        self.s.submit({"world":{"observe":{"invoices":[{"id":"x","paid":True}]}}})
        self.assertEqual(self.plan()["supported"],[])
        args={"id":"x"}
        schema={"type":"object","properties":{"id":{"type":"string"}},"required":["id"]}
        def request(name,arguments):
            tool={"type":"function","function":{"name":name,"parameters":schema}}
            return self.plan(gather={"fact":"paid","tool":tool,"arguments":arguments})
        with self.assertRaises(ValueError):
            self.answer(True)
        with self.assertRaises(ValueError):
            request("pay",args)
        with self.assertRaises(ValueError):
            request("lookup",{})
        reply=request("lookup",args)
        call=reply["tool_calls"][0]
        with self.assertRaises(ValueError):
            self.s.submit({"role":"tool","tool_call_id":"wrong","content":{"id":"x","paid":True}})
        self.s.submit({"role":"tool","tool_call_id":call["id"],"content":{"id":"x","paid":False}})
        self.assertEqual(self.plan()["remaining"],["Check","Hold"])
        self.assertEqual(self.plan()["questions"][0]["origin"],"tool/lookup/"+call["id"])

    def test_unknown_does_not_license_branch_specific_preparation(self):
        spec=decision()
        spec["steps"]=["Wrap when open. Add wrapped. Remove open.",
                       "File when open. Add filed. Remove open.",
                       "Deliver when wrapped and paid. Add closed.",
                       "Hold when filed and owed. Add closed."]
        self.assertEqual(self.plan(create=spec)["status"],"blocked")
        with self.assertRaises(ValueError):
            self.plan(begin="Wrap")
        self.assertEqual(self.answer(False)["remaining"],["File","Hold"])

    def test_prioritize_known_alternative_and_drop_irrelevant_questions(self):
        spec=decision()
        spec["questions"]["urgent"]="Is this urgent?"
        spec["steps"].append("Close when open. Add closed.")
        r=self.plan(create=spec)
        self.assertEqual(r["remaining"],["Close"])
        self.assertFalse(r["needs"])

    def test_two_questions_and_bound(self):
        spec=decision()
        spec["questions"]["approved"]="Approved?"
        spec["steps"][1]="Deliver when checked and paid and approved. Add closed."
        self.assertEqual(len(self.plan(create=spec)["alternatives"]),4)
        self.assertEqual(self.answer(False)["needs"],[])
        spec["questions"].update({f"x{i}":f"Fact {i}?" for i in range(6)})
        spec["steps"].append("Other when "+" and ".join(f"x{i}" for i in range(6))+". Add closed.")
        r=self.s.submit({"plan":{"name":"large","create":spec}})
        self.assertEqual((r["route_status"],r["current"]),("deferred",None))
        self.assertFalse(r["alternatives"])

    def test_checked_learning_with_unanswered_condition(self):
        actions=schemas()
        actions["dispatch"]["requires"]=["paid","checked $item"]
        self.s.submit({"world":{"actions":actions,"observe":{"items":[{"id":"lamp"}]}}})
        self.s.submit({"teach":examples(True)})
        r=self.plan(create={"instructions":"send lamp zorf review lamp","questions":{"paid":"Paid?"}})
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(r["reading"]["nodes"][0]["arguments"],{"item":"lamp"})
        self.assertIn("paid",self.s.submit({"text":"Select fact in plan_rules where relation = requires"})["answer"])
        self.assertEqual(self.answer(True)["remaining"],["inspect lamp","dispatch lamp"])

    def test_reject_impossible_and_circular_specs(self):
        for spec in (dict(decision(),initial=["paid"]),dict(decision(),initial=["owed"]),
                     dict(decision(),steps=["Forge when open. Add owed."]),
                     decision(otherwise2="other"),decision(**{"from":"plan_rules","field":"paid"})):
            with self.assertRaises(ValueError):
                self.plan(create=spec)
        self.assertFalse(self.s.world.plans)
        self.plan(create=decision())
        for reply in (0,"no",[],{}):
            with self.assertRaises(ValueError):
                self.answer(reply)
        with self.assertRaises(ValueError):
            self.plan(answer={"paid":True})
        self.assertEqual(self.plan()["version"],1)
