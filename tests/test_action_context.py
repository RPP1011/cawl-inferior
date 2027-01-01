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


class TemporaryContextTests(unittest.TestCase):
    def test_scoped_teaching_composes_and_disappears(self):
        s=Session()
        s.submit({"teach":[["dax","old"]]})
        examples=[["dax","inspect"],["mip","seal"],["zor","dispatch"],["dax aba mip","seal inspect"]]
        query={"context":{"teach":examples},"procedure":"zor aba dax"}
        self.assertEqual(s.submit(query)["answer"],["inspect","dispatch"])
        examples[-1]=["dax aba mip","inspect seal"]
        self.assertEqual(s.submit(query)["answer"],["dispatch","inspect"])
        self.assertEqual(s.submit({"run":"dax"})["answer"],"old")
        self.assertFalse(s.submit({"run":"mip"})["known"])

    def test_transition_and_plan_isolation_even_with_sqlite(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            path=Path(root)/"plans.db"
            s=Session(plan_db=path)
            s.submit({"world":{"actions":{"scan":{}}}})
            s.submit({"world":{"transitions":[transition("one",["available"],["checked"])]}})
            context={"transitions":[transition("no",[])]}
            spec={"name":"demo","create":{"use_actions":["scan"],"initial":["available"],"goal":["checked"]}}
            before=s.world
            r=s.submit({"context":context,"plan":spec})
            self.assertEqual(r["remaining"],["scan"])
            self.assertFalse(r["context"]["committed"])
            self.assertIs(s.world,before)
            self.assertNotIn("demo",Session(plan_db=path).world.plans)
            self.assertEqual(s.submit({"world":{"action_model":"scan"}})["status"],"needs_data")
            self.assertEqual(s.submit({"plan":spec})["status"],"clarify")

    def test_temporary_calls_are_proposals_only(self):
        s=Session()
        tool={"type":"function","function":{"name":"fetch","parameters":{"type":"object",
              "properties":{"item":{"type":"string"}},"required":["item"]}}}
        context={"teach":[["dax","fetch"],["lamp","bulb"],["chair","seat"],["dax lamp","fetch bulb"]]}
        r=s.submit({"context":context,"text":"dax chair","tools":[tool]})
        self.assertEqual(r["proposal"],dict(name="fetch",arguments=dict(item="seat")))
        self.assertNotIn("tool_calls",r)
        self.assertIsNone(s.tools.pending)
        self.assertFalse(s.notebook.examples)
        with self.assertRaises(ValueError):
            s.submit({"context":context,"terminal":"Save a file."})
        with self.assertRaises(ValueError):
            s.submit({"context":context,"world":{"scene":"asset"}})
        s.submit({"text":'/call fetch {"item":"seat"}',"tools":[tool]})
        with self.assertRaises(ValueError):
            s.submit({"context":context,"reset":True})
        self.assertIsNotNone(s.tools.pending)

    def test_one_off_facts_do_not_modify_or_erase_live_observations(self):
        s=Session()
        s.submit({"world":{"observe":{"orders":[{"qty":2}]}}})
        query={"world":{"program":{"op":"sum","field":"qty","from":"orders"}}}
        self.assertEqual(s.submit(dict(query,context={"observe":{"orders":[{"qty":9}]}}))["answer"],9)
        self.assertEqual(s.submit(query)["answer"],2)


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        p={"name":"item","from":"goods","field":"id"}
        self.actions={"scan":{"parameters":[p],"scope":"arguments"}}
        self.s.submit({"world":{"actions":self.actions,"transitions":[
            transition("a",["new red","idle","locked green"],["checked red","locked green"],item="red"),
            transition("b",["new blue","idle","route red green"],["checked blue","route red green"],item="blue"),
            transition("c",["idle"],item="red"),transition("d",["new blue"],item="blue")]}})

    def test_scope_transfers_and_preserves_unrelated_facts(self):
        query=dict(action="scan",arguments={"item":"amber"},
                   before=["new amber","idle","locked jade","route amber green"])
        r=self.s.submit({"world":{"predict_action":query}})
        self.assertEqual(r["after"],["checked amber","locked jade","route amber green"])
        rules=self.s.submit({"world":{"action_model":"scan"}})["rules"]
        self.assertEqual(rules["requires"],["idle","new $item"])
        self.assertEqual(rules["removes"],["idle","new $item"])
        self.assertEqual(self.s.submit({"world":{"predict_action":dict(query,before=["idle","new jade"])}})["status"],
                         "rejected")

    def test_out_of_scope_change_is_rejected_atomically(self):
        old=self.s.world
        with self.assertRaisesRegex(ValueError,"outside"):
            self.s.submit({"world":{"transitions":[transition("bad",["new red","idle"],["checked green"],item="red")]}})
        self.assertIs(self.s.world,old)

    def test_negative_without_positive_does_not_transfer(self):
        self.s.submit({"world":{"actions":self.actions,"transitions":[transition("bad",[],item="lamp")]}})
        for name,answer in [("lamp",False),("hat",None)]:
            q={"action":"scan","arguments":{"item":name},"before":[]}
            self.assertIs(self.s.submit({"world":{"predict_action":q}})["applicable"],answer)
