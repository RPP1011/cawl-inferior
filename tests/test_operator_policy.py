"""Regression tests for execution supervision and bounded Python synthesis."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from rulelab.discovery.problem import Problem
from rulelab.python import parse_prompt
from rulelab.discovery.keys import Program
from rulelab.discovery.ranking import Policy, trained


def task(desc,items,expected):
    return f'def demo(items):\n    """{desc}\n    demo({items!r}) == {expected!r}\n    """'


class OperatorTests(unittest.TestCase):
    def test_learns_from_outcomes_not_named_labels(self):
        policy = Policy()
        items = [[2,7,1],[9,3,5]]
        policy.observe("transform",items,[7,3],["dax"])
        policy.observe("finish",["b","c","a"],["c","a","b"],["wug"],[7,2,6])
        query = Problem(parse_prompt(task("wug dax",[(5,9),(2,6)],[])))
        best = policy.rank(query)[0]
        self.assertEqual(best.program.steps,("field1","ascending"))
        self.assertEqual(best.program.execute([(6,7),(9,2),(3,2)]),[(9,2),(3,2),(6,7)])
        self.assertGreater(best.probability,0)
        self.assertEqual(trained().rank(query),[])

    def test_ambiguous_example_teaches_nothing(self):
        policy = Policy()
        with self.assertRaises(ValueError):
            policy.observe("transform",[[1,1],[2,2]],[1,2],["ambiguous"])
        self.assertEqual(policy.trials,0)

    def test_unseen_composition_and_stability(self):
        values = [("a",1,"long"),("d",3,"x"),("e",2,"y")]
        q = Problem(parse_prompt(task("Rank by length of the third field",values,[])))
        best = trained().rank(q)[0]
        self.assertEqual(best.program,Program(("field2","length"),"ascending"))
        self.assertEqual(best.program.execute(values),[values[1],values[2],values[0]])
        self.assertIn("len(x[2])",best.program.body())
        self.assertEqual(best.program,trained().rank(q,limit=1)[0].program)
        self.assertEqual(len(trained().rank(q,uniform=True,limit=4)),4)

    def test_probabilities_ignore_expected_answer(self):
        def options(answer):
            s = Problem(parse_prompt(task("Record with maximum length",[[3],[9,2]],answer)))
            return trained().rank(s)
        self.assertEqual(options([3]),options([9,2]))
        self.assertEqual(options([3])[0].program.steps,("length","argmax"))
        self.assertAlmostEqual(sum(p.probability for p in options([3])),1.0)


class WorldPolicyTests(unittest.TestCase):
    def test_headerless_example_and_safety(self):
        from solve import Session
        from rulelab.python import infer_header
        prompt = "Order by second field.\nassert arrange([('x',7),('y',2)]) == [('y',2),('x',7)]"
        reply = Session().submit({"text":prompt})
        self.assertIn("def arrange(arg0):",reply["answer"])
        self.assertIn("key=lambda x: x[1]",reply["answer"])
        for raw in ("assert f(g(1)) == 3","assert x.f(5) == 1","assert x(3) != 0",
                    "assert print('a')", "assert f(4) == g()"):
            self.assertEqual(infer_header(raw),raw)

    def test_compete_for_verified_alternatives(self):
        from solve import Session
        prompt = task("Get the record with maximum length",[[4,7],[0]],[4,7])
        old = Session(ranking="disabled").submit({"text":prompt})
        self.assertIn("return max(a)",old["answer"])
        session = Session()
        reply = session.submit({"text":prompt})
        self.assertIn("key=lambda x: len(x)",reply["answer"])
        self.assertEqual(reply["trace"]["chosen"]["steps"],"length / argmax")
        self.assertTrue(reply["trace"]["incumbent"])
        self.assertIn("length",reply["trace"]["signals"][0]["terms"])
        support = session.submit({"text":"Select probability from synthesis_plans where candidate = 0"})
        self.assertGreater(support["answer"][0],.5)

    def test_inconsistent_examples_remain_unsolved(self):
        from solve import Session
        prompt = task("Order by second field",[(0,7),(1,2)],[(1,2),(0,7)])
        prompt = prompt[:-3]+'demo([(0,7),(1,2)]) == [(0,7),(1,2)]\n    """'
        reply = Session().submit({"text":prompt})
        self.assertEqual(reply["source"],"clarify-code")
        self.assertEqual(reply["trace"]["exact"],0)
        self.assertNotIn("chosen",reply["trace"])


class TeachingTests(unittest.TestCase):
    def test_local_composition_and_reset(self):
        from solve import Session
        prompt = task("Wug by dax.",[(2,9),(3,5),(0,8)],[(3,5),(0,8),(2,9)])
        user = Session()
        original = user.submit({"text":prompt})
        self.assertEqual(original["source"],"clarify-code")
        user.submit({"teach_operator":dict(phrase="dax",items=[[2,7,1],[9,3,5]],expected=[7,3])})
        user.submit({"teach_operator":dict(phrase="wug",items=["b","c","a"],keys=[7,2,6],
                                          expected=["c","a","b"])})
        self.assertEqual(user.submit({"text":"Select operation from operator_history"})["answer"],
                         ["field1","ascending"])
        user.submit({"world":{"facts":"Nora went to the garden."}})
        result = user.submit({"text":prompt})
        self.assertEqual(result["source"],"code")
        self.assertIn("key=lambda x: x[1]",result["answer"])
        self.assertEqual(Session().submit({"text":prompt}),original)
        self.assertEqual(user.submit({"reset":True,"text":prompt}),original)

    def test_bad_lessons_are_atomic(self):
        from solve import Session
        user = Session()
        for lesson in (dict(phrase="tag",items=[[1,1],[2,2]],expected=[1,2]),
                       dict(phrase="tag",items=[5,7],keys=[1],expected=[7,5]),
                       dict(phrase="tag",items=[3]*25,expected=[9]*25)):
            before = user.world
            with self.assertRaises(ValueError):
                user.submit({"teach_operator":lesson})
            self.assertIs(before,user.world)
