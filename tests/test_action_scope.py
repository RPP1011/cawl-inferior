from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from action_scope import pattern
from solve import Session
from test_action_semantics import transition

PARAM={"name":"item","from":"items","field":"id"}
SIGNATURE={"parameters":[PARAM],"scope":"learned"}


def observations():
    return [
        transition("first",["ready a","open hub","color red","route a east"],
                   ["done a","busy hub","color red","route a east"],item="a"),
        transition("second",["ready b","open hub","color blue"],
                   ["done b","busy hub","color blue"],item="b"),
        transition("closed",["ready a"],item="a"),
        transition("unready",["open hub"],item="b")]


class LearnedScopeTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        self.s.submit({"world":{"actions":{"scan":SIGNATURE},"transitions":observations(),
                                "observe":{"items":[{"id":"c"}]}}})

    def scope(self):
        return self.s.submit({"world":{"action_scope":"scan"}})

    def predict(self,before,item="c"):
        return self.s.submit({"world":{"predict_action":{"action":"scan","arguments":{"item":item},
                                                          "before":before}}})

    def test_read_write_and_background_are_separate(self):
        scope=self.scope()
        self.assertEqual(scope["reads"]["required"],{"open hub":["closed"],"ready $item":["unready"]})
        self.assertEqual(scope["reads"]["excluded"]["color red"],"second")
        self.assertEqual(scope["writes"]["adds"]["busy hub"],["first","second"])
        self.assertEqual(set(scope["persistence"]),{"color ?0","route $item ?0"})
        self.assertEqual(self.s.submit({"text":"Select writes in action_models where action = scan"})["answer"],[4])
        self.assertEqual(self.s.submit({"text":"Sum persistent_patterns in action_models"})["answer"],2)
        self.assertEqual(self.predict(["ready c"])["status"],"rejected")
        self.assertEqual(self.predict(["ready c","open hub"])["after"],["busy hub","done c"])
        scope["writes"]["adds"].clear()
        self.assertIn("busy hub",self.scope()["writes"]["adds"])
        self.s.submit({"teach":[["check","scan"],["red","a"],["blue","b"],["check red","scan a"]]})
        plan={"instructions":"check c","initial":["ready c","open hub"]}
        self.assertEqual(self.s.submit({"procedure":plan})["answer"],["scan c"])
        self.assertEqual(self.s.submit({"procedure":dict(plan,initial=["ready c"])})["status"],"unreachable")

    def test_persistence_is_explicit_and_tentative(self):
        before=["ready c","open hub","color green","route c north"]
        p=self.predict(before)
        self.assertIsNone(p["after"])
        self.assertEqual(p["estimated_after"],["busy hub","color green","done c","route c north"])
        self.assertEqual(p["uncertain"],["color green","route c north"])
        self.assertEqual(p["certain"]["present"],["busy hub","done c"])
        self.assertEqual({a["fact"] for a in p["assumptions"]},set(p["uncertain"]))
        for a in p["assumptions"]:
            self.assertEqual({a["witness"]["present"],a["witness"]["absent"]},{"first","second"})
        for other in ("unfamiliar","color c","route north c","route east north"):
            self.assertNotIn("estimated_after",self.predict(before+[other]))
        self.assertNotIn("estimated_after",self.predict({"present":before}))

    def test_pattern_respects_equality_direction_and_bound_roles(self):
        self.assertEqual(pattern("links p p q $src $dst"),"links ?0 ?0 ?1 $src $dst")
        self.assertNotEqual(pattern("links p p"),pattern("links p q"))
        self.assertNotEqual(pattern("links $src p"),pattern("links p $src"))

    def test_argument_overlaps_learned_constant_or_old_background(self):
        r=self.predict(["open hub","ready hub"],item="hub")
        self.assertEqual(r["status"],"unknown")
        self.assertEqual(r["overlapping"],["hub"])
        self.s.submit({"world":{"observe":{"items":[{"id":"hub"}]}}})
        result=self.s.submit({"procedure":{"initial":["ready hub","open hub"],
                                           "goal":["done hub"],"use_actions":["scan"]}})
        self.assertEqual(result["status"],"clarify")
        p=self.predict(["open hub","ready red","color red"],item="red")
        self.assertIn("color red",p["uncertain"])
        self.assertNotIn("color red",p["certain"]["absent"])

    def test_new_effect_stops_a_running_plan(self):
        goal=dict(use_actions=["scan"],initial=["ready c","open hub"],goal=["done c"])
        self.s.submit({"plan":{"name":"task","create":goal}})
        step=self.s.submit({"plan":{"name":"task","begin":"scan c"}})
        self.s.submit({"world":{"transitions":[transition("change",["ready d","open hub","color green"],
                                                          ["done d","busy hub"],item="d")]}})
        self.assertEqual(self.s.submit({"plan":"task"})["status"],"blocked")
        with self.assertRaises(ValueError):
            self.s.submit({"plan":{"name":"task","complete":step["attempt"],"evidence":"obsolete"}})
        self.assertNotIn("done c",self.s.submit({"plan":"task"})["confirmed"])

    def test_lifting_an_object_does_not_prove_a_background_fact_disappeared(self):
        rows=[transition("s1",["near b"],["near b"],item="a"),
              transition("s2",["near b"],["near b"],item="b")]
        self.s.submit({"world":{"actions":{"scan":SIGNATURE},"transitions":rows}})
        scope=self.scope()
        self.assertNotIn("near ?0",scope["persistence"])
        self.assertNotIn("near b",scope["reads"]["excluded"])
        self.assertEqual(scope["reads"]["possible"],["near b"])
        self.assertIsNone(self.predict([])["applicable"])
        self.s.submit({"world":{"actions":{"scan":SIGNATURE},"transitions":rows[::-1]}})
        self.assertEqual(self.scope()["reads"]["possible"],["near b"])
        self.assertIsNone(self.predict([])["applicable"])
        self.assertTrue(self.predict(["near b"],item="b")["applicable"])
        self.s.submit({"world":{"transitions":[transition("s3",[],[],item="c")]}})
        self.assertEqual(self.scope()["persistence"]["near ?0"]["absent"],"s3")

    def test_rejection_keeps_aliased_prerequisite_present(self):
        trials=[transition("t1",["near b","safe"],[],item="a"),
                transition("t2",["near b","safe"],[],item="b"),
                transition("t3",["near b"],item="b")]
        # Use unchanged successes so the shared object is a read only.
        for t in trials[:2]:
            t["after"]=t["before"]
        self.s.submit({"world":{"actions":{"scan":SIGNATURE},"transitions":trials}})
        self.assertEqual(self.scope()["reads"]["required"],{"safe":["t3"]})
        self.assertEqual(self.predict(["near b"])["status"],"rejected")

    def test_counterexample_retracts_copy_in_context_and_in_session(self):
        extra={"transitions":[transition("change",["ready d","open hub","color green"],
                                        ["done d","busy hub"],item="d")]}
        temporary=self.s.submit({"context":extra,"world":{"action_scope":"scan"}})
        self.assertNotIn("color ?0",temporary["persistence"])
        self.assertEqual(temporary["changed_patterns"]["color ?0"]["evidence"],"change")
        self.assertIn("color ?0",self.scope()["persistence"])
        self.s.submit({"world":extra})
        self.assertNotIn("estimated_after",self.predict(["ready c","open hub","color yellow"]))
        self.assertEqual(self.predict(["ready c","open hub","color green"])["after"],["busy hub","done c"])
        self.s.submit({"world":{"transitions":[transition("invalid",["ready d","open hub"],
                                                           ["ready d","open hub"],item="d")]}})
        self.assertEqual(self.predict(["ready c","open hub"])["status"],"conflict")

    def test_constant_correlates_and_partial_data_are_not_dropped(self):
        s=Session()
        first=transition("s",["paid","online","mark east"],["done","mark east"])
        second=transition("s2",["paid","online"],["done"])
        failure=transition("r",["online"])
        s.submit({"world":{"actions":{"scan":{"scope":"learned"}},"transitions":[first,second,failure]}})
        model=s.submit({"world":{"action_scope":"scan"}})
        self.assertEqual(model["reads"]["required"],{"paid":["r"]})
        self.assertIn("online",model["reads"]["possible"])
        self.assertIsNone(s.submit({"world":{"predict_action":{"action":"scan","before":["paid"]}}})["applicable"])
        partial=transition("p",{"present":["mark west"]},{"absent":["mark west"]})
        self.assertEqual(s.submit({"world":{"transitions":[partial],"action_scope":"scan"}})["persistence"],{})

    def test_unknown_scope_and_insufficient_data(self):
        for schema in (dict(scope="madeup"),dict(scope="learned",requires=["a"])):
            with self.assertRaises(ValueError):
                self.s.submit({"world":{"actions":{"scan":schema}}})
        s=Session()
        self.assertEqual(s.submit({"world":{"actions":{"scan":{"scope":"learned"}},
                                             "action_scope":"scan"}})["status"],"no_examples")
        self.assertEqual(s.submit({"procedure":{"use_actions":["scan"],"goal":["ok"]}})["status"],"clarify")
        model=s.submit({"world":{"transitions":[transition("r",["busy"])],"action_scope":"scan"}})
        self.assertIsNone(model["reads"]["possible"])
        self.assertFalse(model["persistence"])
        with self.assertRaises(ValueError):
            self.s.submit({"world":{"actions":{"scan":{}},"action_scope":"scan"}})
        self.assertEqual(self.scope()["status"],"learned")

    def test_minimum_is_a_forecast_only_and_new_evidence_can_refute_it(self):
        s=Session()
        trials=[transition("a",["key","guard","lit"],["ok","lit"]),
                transition("b",["key","guard"],["ok"]),
                transition("c",["guard"])]
        scope=s.submit({"world":{"actions":{"scan":{"scope":"learned"}},"transitions":trials,
                                   "action_scope":"scan"}})
        self.assertEqual(scope["reads"]["minimum"],dict(requires=["key"],rejections={"c":["key"]}))
        def ask(before):
            return s.submit({"world":{"predict_action":{"action":"scan","before":before}}})
        r=ask(["key"])
        self.assertIsNone(r["applicable"])
        self.assertIsNone(r["after"])
        self.assertEqual(r["minimal_forecast"]["unverified"],["guard"])
        self.assertEqual(r["minimal_forecast"]["after"],["ok"])
        self.assertNotIn("minimal_forecast",ask({"present":["key"],"absent":["guard"]}))
        spec=dict(use_actions=["scan"],initial=["key"],goal=["ok"])
        self.assertEqual(s.submit({"procedure":spec})["status"],"clarify")
        s.submit({"world":{"transitions":[transition("d",["key"])]}})
        self.assertEqual(ask(["key"])["status"],"rejected")
        self.assertNotIn("minimal_forecast",ask(["key"]))

    def test_minimum_requires_varied_successes_and_explains_all_rejections(self):
        rows=[transition("a",["key","guard","online"],["ok"]),
              transition("b",["key","guard","online"],["ok"]),
              transition("c",["guard","online"])]
        base={"actions":{"scan":{"scope":"learned"}},"transitions":rows,"action_scope":"scan"}
        self.assertIsNone(self.s.submit({"world":base})["reads"]["minimum"])
        rows.append(transition("d",["key","guard","online","lit"],["ok","lit"]))
        rows.append(transition("e",["key"]))
        self.assertIsNone(self.s.submit({"world":base})["reads"]["minimum"])
