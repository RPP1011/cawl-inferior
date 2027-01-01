from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def transition(key,before,after=None,action="scan",**args):
    row=dict(id=key,action=action,arguments=args,before=before)
    if after is None:
        row["applicable"]=False
    else:
        row["after"]=after
    return row


class SemanticsTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        self.s.submit({"world":{"actions":{"scan":{}}}})
        self.s.submit({"teach":[["check","scan"]]})

    def observe(self,*examples):
        return self.s.submit({"world":{"transitions":list(examples),"action_model":"scan"}})

    def test_success_alone_does_not_identify_a_prerequisite(self):
        m=self.observe(transition("one",["available","bright"],["read","bright"]))
        self.assertEqual(m["status"],"needs_data")
        self.assertEqual(m["rules"],dict(requires=[],adds=["read"],removes=["available"]))
        self.assertEqual(self.s.submit({"procedure":"check"})["status"],"clarify")
        m=self.observe(transition("two",["available"],["read"]),transition("three",[]))
        self.assertEqual(m["status"],"learned")
        self.assertEqual(m["rules"]["requires"],["available"])
        self.assertEqual(m["witnesses"]["requires"]["available"],["three"])
        self.assertEqual(self.s.submit({"text":"Count action_evidence"})["answer"],3)
        self.assertEqual(self.s.submit({"procedure":{"instructions":"check","initial":["available"]}})["answer"],["scan"])
        self.assertEqual(self.s.submit({"procedure":"check"})["status"],"unreachable")

    def test_partial_and_nonisolating_failures_do_not_prove_causes(self):
        m=self.observe(transition("one",["a","b"],["ok"]),
                       transition("two",[]),transition("three",{"present":["a"]}))
        self.assertEqual(m["rules"]["requires"],[])
        self.assertEqual(m["status"],"needs_data")
        m=self.observe(transition("four",{"present":["a"],"absent":["b"]}),
                       transition("five",{"present":["b"],"absent":["a"]}))
        self.assertEqual(m["rules"]["requires"],["a","b"])
        self.assertEqual(m["status"],"learned")

    def test_partial_effects_and_contradictions(self):
        m=self.observe(transition("a",{"present":["here"]},{"present":["there"]}))
        self.assertEqual(m["status"],"needs_data")
        self.assertEqual(m["rules"]["adds"],[])
        self.assertEqual(m["rules"]["removes"],[])
        m=self.observe(transition("b",[],["there"]),transition("c",[],[]))
        self.assertEqual(m["status"],"conflict")
        self.assertEqual(self.s.submit({"procedure":"check"})["status"],"clarify")
        self.assertEqual(self.s.submit({"text":"Select value in action_rules where relation = adds"})["answer"],[])

    def test_atomic_and_not_an_observation_of_current_state(self):
        self.observe(transition("yes",[],["ready"]))
        old=self.s.world
        for bad in (transition("yes",[]),transition("missing",[],[],action="unknown"),
                    transition("claims",{"present":["a"],"absent":["a"]},[]),
                    dict(transition("extra",[],["ok"]),applicable=False)):
            with self.assertRaises(ValueError):
                self.observe(transition("before",[],[]),bad)
            self.assertIs(self.s.world,old)
        self.assertEqual(self.s.submit({"text":"Count action_models"})["answer"],1)
        self.s.submit({"world":{"facts":"Mira is at the park."}})
        self.assertEqual(self.s.submit({"world":{"action_model":"scan"}})["status"],"learned")
        self.assertEqual(self.s.submit({"plan":{"name":"job","create":"check"}})["confirmed"],[])
        with self.assertRaises(ValueError):
            self.s.submit({"world":{"actions":{"scan":{"adds":["authored"]}},
                           "transitions":[transition("x",[],[])]}})
        self.assertEqual(self.s.submit({"world":{"action_model":"scan"}})["status"],"learned")

def learn_pipeline(s):
    params=[{"name":"item","from":"items","field":"id"}]
    samples=[]
    for item in ("lamp","parcel"):
        for verb,start,finish in (("scan","new","checked"),("dispatch","checked","sent")):
            samples.extend([transition(verb+item,[start+" "+item],[finish+" "+item],verb,item=item),
                            transition(verb+item+" rejected",[],None,verb,item=item)])
    return s.submit({"world":{"actions":{"scan":{"parameters":params,"tool":"barcode"},
                                       "dispatch":{"parameters":params}},
                              "observe":{"items":[{"id":"folder"},{"id":"package"}]},
                              "transitions":samples}})


class TransferTests(unittest.TestCase):
    def test_ground_goal_and_learned_command_have_same_transitions(self):
        s=Session()
        result=learn_pipeline(s)
        self.assertEqual(result["models"],{"scan":"learned","dispatch":"learned"})
        s.submit({"teach":[["review","scan"],["send","dispatch"],["red","lamp"],["blue","parcel"],
                            ["review red","scan lamp"],["send blue","dispatch parcel"],
                            ["send after review","scan dispatch"],["review after send","dispatch scan"],
                            ["send red after review","scan dispatch lamp"],
                            ["send after review red","scan lamp dispatch"]]})
        goal=dict(use_actions=["dispatch","scan"],initial=["new folder"],goal=["sent folder"])
        request=dict(instructions="send folder after review folder",initial=["new folder"])
        for data in (goal,request):
            r=s.submit({"procedure":data})
            self.assertEqual(r["answer"],["scan folder","dispatch folder"])
            self.assertTrue(any(edge["relation"]=="removes" and edge["fact"]=="new folder"
                                for edge in r["trace"]["links"]))
        r=s.submit({"plan":{"name":"job","create":goal}})
        self.assertEqual(r["proposed_tool"],dict(name="barcode",arguments={"item":"folder"}))
        self.assertEqual(r["confirmed"],["new folder"])
        for expected in (["checked folder"],["sent folder"]):
            token=s.submit({"plan":{"name":"job","begin":r["current"]}})["attempt"]
            r=s.submit({"plan":{"name":"job","complete":token,"evidence":"host receipt"}})
            self.assertEqual(r["confirmed"],expected)
        self.assertEqual(r["status"],"complete")
        self.assertIsNone(s.tools.pending)

    def test_conflict_revokes_active_attempt_and_blocks_new_plans(self):
        s=Session()
        learn_pipeline(s)
        goal=dict(use_actions=["scan"],initial=["new folder"],goal=["checked folder"])
        s.submit({"plan":{"name":"job","create":goal}})
        t=s.submit({"plan":{"name":"job","begin":"scan folder"}})["attempt"]
        s.submit({"world":{"transitions":[transition("contra",["new folder"],["new folder"],item="folder")]}})
        self.assertEqual(s.submit({"plan":"job"})["status"],"blocked")
        with self.assertRaises(ValueError):
            s.submit({"plan":{"name":"job","complete":t,"evidence":"outdated"}})
        self.assertEqual(s.submit({"procedure":goal})["status"],"clarify")
        self.assertEqual(s.submit({"plan":"job"})["confirmed"],["new folder"])

    def test_one_entity_is_insufficient(self):
        s=Session()
        param={"name":"item","from":"items","field":"id"}
        r=s.submit({"world":{"actions":{"scan":{"parameters":[param]}},
                            "transitions":[transition("a",[],["seen red"],item="red")],
                            "action_model":"scan"}})
        self.assertEqual(r["status"],"needs_data")
        self.assertEqual(r["probes"][0]["kind"],"vary_argument")
