from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def packing():
    return dict(initial=["loose"],goal=["dispatched"],steps=[
        "Dispatch when boxed and paid. Add dispatched. Remove boxed.",
        "Seal when inspected and loose. Add boxed. Remove loose.",
        "Inspect when loose. Add inspected."],
        checks={"paid":{"program":{"from":"payments","op":"sum","field":"amount"},"equals":10}})


class ProcedureTests(unittest.TestCase):
    def test_measurements_provenance_and_invalidation(self):
        s=Session()
        p=packing()
        for amount,status in [(None,"unknown"),(0,"fail"),(10,"pass")]:
            if amount is not None:
                s.submit({"world":{"observe":{"payments":[{"amount":amount}]}}})
                self.assertNotIn("procedure_steps",s.world.tables)
            r=s.submit({"procedure":p})
            self.assertEqual(r["trace"]["inputs"][0]["status"],status)
            if status!="pass":
                self.assertEqual(r["status"],"unreachable")
                self.assertIsNone(r["answer"])
        self.assertEqual(r["answer"],["Inspect","Seal","Dispatch"])
        self.assertEqual(s.submit({"text":"Select origin in procedure_links where step = 3 "
                                          "and fact = boxed and relation = requires"})["answer"],[2])
        self.assertIn("/tables/payments/0",s.world.tables["procedure_inputs"].proof[0])
        r["trace"]["steps"][0]["action"]="forged"
        self.assertEqual(s.world.tables["procedure_steps"].rows[0]["action"],"Inspect")

    def test_replay(self):
        s=Session()
        s.submit({"world":{"observe":{"payments":[{"amount":10}]}}})
        for steps,outcome in [(["Seal"],"blocked"),(["Inspect","Seal","Seal"],"blocked"),
                              (["Inspect"],"incomplete"),(["Inspect","Seal","Dispatch"],"validated")]:
            r=s.submit({"procedure":dict(packing(),replay=steps)})
            self.assertEqual(r["status"],outcome)
            if steps[-1]=="Seal" and len(steps)>1:
                self.assertEqual(r["trace"]["missing"],["loose"])

    def test_forged_and_bad_observations(self):
        p=packing()
        s=Session()
        original=s.world
        for bad in (dict(p,initial=["paid"]),dict(p,steps=["Forge when loose. Add paid."]),
                    dict(p,steps=["missing"]),dict(p,steps=p["steps"]*2),dict(p,budget=0),
                    dict(p,checks={"fake":{"program":{"op":"count","from":"procedure_steps"},"equals":2}})):
            with self.assertRaises(ValueError):
                s.submit({"procedure":bad})
            self.assertIs(original,s.world)

    def test_loop_and_budget(self):
        s=Session()
        job=dict(initial=["a"],goal=["b","a"],steps=[
            "Forward when a. Add b. Remove a.","Back when b. Add a. Remove b."])
        self.assertEqual(s.submit({"procedure":job})["status"],"unreachable")
        self.assertEqual(s.submit({"procedure":dict(job,budget=1)})["status"],"budget")
        self.assertEqual(s.submit({"procedure":dict(job,goal=["a"])})["answer"],[])

    def test_spatial_precondition(self):
        s=Session()
        s.submit({"world":{"scene":{"instances":[{"concept":"star","position":[2,0]},
                                                 {"concept":"square","position":[4,1]}]},
                           "facts":"The star marks the depot. The square marks the hospital. "
                                   "Mira is at the depot. Mira took the parcel.",
                           "observe":{"orders":[{"item":"parcel","qty":4}]}}})
        rule=dict(goal=["loaded"],steps=["Load when west. Add loaded."],
                  checks={"west":{"program":{"from":"orders","where":[["item","left","hospital"]],
                                             "op":"sum","field":"qty"},"equals":4}})
        self.assertEqual(s.submit({"procedure":rule})["answer"],["Load"])
        s.submit({"world":{"facts":"Mira went to the hospital."}})
        self.assertIsNone(s.submit({"procedure":rule})["answer"])
