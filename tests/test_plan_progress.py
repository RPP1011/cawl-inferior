from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def probe(name):
    return dict(program={"from":name,"op":"count","where":[["ok","=",True]]},equals=1)


def packing():
    return dict(goal=["dispatched"],initial=["loose"],checks={"paid":probe("payments")},
                steps=["Dispatch when boxed and paid. Add dispatched. Remove boxed.",
                       "Seal when inspected and loose. Add boxed. Remove loose.",
                       "Inspect when loose. Add inspected."])


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()

    def plan(self,**command):
        return self.s.submit({"plan":dict(name="order",**command)})

    def observe(self,**values):
        self.s.submit({"world":{"observe":{name:[{"ok":ok}] for name,ok in values.items()}}})

    def finish(self,action):
        attempt=self.plan(begin=action)["attempt"]
        return self.plan(complete=attempt,evidence="record 42")

    def test_conditional_route_is_not_progress(self):
        r=self.plan(create=packing())
        self.assertEqual(r["remaining"],["Inspect","Seal","Dispatch"])
        self.assertEqual(r["confirmed"],["loose"])
        self.assertEqual(self.finish("Inspect")["done"],1)
        r=self.finish("Seal")
        self.assertEqual((r["status"],r["missing"]),("blocked",["paid"]))
        self.assertNotIn("loose",r["confirmed"])
        with self.assertRaises(ValueError):
            self.plan(begin="Dispatch")
        self.observe(payments=True)
        self.assertEqual(self.s.submit({"plan":"order"})["status"],"ready")
        self.s.submit({"world":{"facts":"Mira is at the park."}})
        self.assertEqual(self.s.submit({"text":"Select action in plan_steps where status = done"})["answer"],
                         ["Inspect","Seal"])
        attempt=self.plan(begin="Dispatch")["attempt"]
        self.observe(payments=False)
        with self.assertRaises(ValueError):
            self.plan(complete=attempt,evidence="too late")
        self.observe(payments=True)
        r=self.plan(complete=attempt,evidence="signed")
        self.assertEqual((r["done"],r["total"],r["status"]),(3,3,"complete"))
        r["completed"].clear()
        self.assertEqual(self.plan()["done"],3)
        self.assertNotIn("paid",self.plan()["confirmed"])

    def test_fail_retry_pause_and_isolation(self):
        self.plan(create=packing())
        self.s.submit({"plan":{"name":"other","create":packing()}})
        first=self.plan(begin="Inspect")["attempt"]
        for bad in ({"complete":first},{"complete":"wrong","evidence":"x"},{"begin":"Inspect"},
                    {"replan":True},{"cancel":True},{"pause":True}):
            old=self.s.world
            with self.assertRaises(ValueError):
                self.plan(**bad)
            self.assertIs(old,self.s.world)
        self.assertEqual(self.plan(fail=first,evidence="label missing")["status"],"failed")
        self.assertEqual(self.plan(pause=True)["status"],"paused")
        with self.assertRaises(ValueError):
            self.plan(begin="Inspect")
        self.plan(resume=True)
        second=self.plan(begin="Inspect")["attempt"]
        self.assertNotEqual(first,second)
        with self.assertRaises(ValueError):
            self.plan(complete=first,evidence="delayed reply")
        self.plan(complete=second,evidence="label fixed")
        with self.assertRaises(ValueError):
            self.plan(complete=second,evidence="duplicate reply")
        self.assertEqual(self.plan(history=True)["events"][2]["op"],"fail")
        self.assertEqual(self.s.submit({"plan":"other"})["done"],0)
        self.assertEqual(self.plan(cancel=True)["status"],"cancelled")

    def test_verification_must_be_fresh_and_passing(self):
        self.observe(receipts=True)
        self.plan(create=packing(),verify={"Inspect":probe("receipts")})
        active=self.plan(begin="Inspect")["attempt"]
        self.observe(other=True)
        self.assertFalse(self.plan()["verification"]["fresh"])
        for updates in ({},{"receipts":False}):
            if updates:
                self.observe(**updates)
            with self.assertRaises(ValueError):
                self.plan(complete=active,evidence="claim")
        self.observe(receipts=True)
        r=self.plan(complete=active)
        self.assertEqual(r["last_event"]["basis"],"observed")
        self.assertEqual(r["last_event"]["verification"]["proof"],["/tables/receipts/0"])
        self.assertEqual(self.s.submit({"text":"Count plan_events where op = complete"})["answer"],1)

    def test_dialogue_distinguishes_remaining_from_completed_and_explains_stops(self):
        def ask(text):
            return self.s.submit({"text":text})["answer"]
        self.plan(create=packing())
        self.finish("Inspect")
        self.assertIn("Inspect",ask("What have we done on order?"))
        left=ask("What’s left for order?")
        self.assertIn("Seal → Dispatch",left)
        self.assertNotIn("Inspect",left)
        attempt=self.plan(begin="Seal")["attempt"]
        self.plan(fail=attempt,evidence="damaged box")
        self.plan(pause=True)
        self.assertIn("paused before Seal",ask("What's our progress?"))
        self.plan(resume=True)
        answer=ask("Where did we leave off?")
        self.assertIn("Seal failed",answer)
        self.assertIn("damaged box",answer)
        self.assertEqual(self.plan()["done"],1)

    def test_replan_suffix_does_not_repeat_completed_effects(self):
        self.observe(payments=True)
        spec=packing()
        spec["steps"]+=["Request exemption when boxed. Add exempt.",
                       "Release when boxed and exempt. Add dispatched."]
        self.plan(create=spec)
        self.finish("Inspect")
        self.finish("Seal")
        self.observe(payments=False)
        r=self.plan(replan=True)
        self.assertEqual(r["completed"],["Inspect","Seal"])
        self.assertEqual(r["remaining"],["Request exemption","Release"])

    def test_malformed_and_circular(self):
        for malformed in (dict(create=packing(),verify={"typo":probe("ok")}),
                          dict(create=dict(packing(),checks={"paid":probe("plans")})),
                          dict(create=packing(),verify={"Inspect":probe("plan_events")}),
                          dict(create=packing(),pause=True)):
            with self.assertRaises(ValueError):
                self.plan(**malformed)
        self.assertFalse(self.s.world.plans)
        self.plan(create=packing())
        with self.assertRaises(ValueError):
            self.plan(create=packing())
        with self.assertRaises(ValueError):
            self.s.submit({"world":{"observe":{"plans":[]}}})
        self.s.submit({"reset":True})
        self.assertFalse(self.s.world.plans)
