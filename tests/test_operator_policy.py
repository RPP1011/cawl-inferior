"""Regression tests for execution supervision and bounded Python synthesis."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from compositional_code import Search, parse_prompt
from key_programs import Program
from operator_policy import Policy, trained


def task(desc,items,expected):
    return f'def demo(items):\n    """{desc}\n    demo({items!r}) == {expected!r}\n    """'


class OperatorTests(unittest.TestCase):
    def test_learns_from_outcomes_not_named_labels(self):
        policy = Policy()
        items = [[2,7,1],[9,3,5]]
        policy.observe("transform",items,[7,3],["dax"])
        policy.observe("finish",["b","c","a"],["c","a","b"],["wug"],[7,2,6])
        query = Search(parse_prompt(task("wug dax",[(5,9),(2,6)],[])))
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
        q = Search(parse_prompt(task("Rank by length of the third field",values,[])))
        best = trained().rank(q)[0]
        self.assertEqual(best.program,Program(("field2","length"),"ascending"))
        self.assertEqual(best.program.execute(values),[values[1],values[2],values[0]])
        self.assertIn("len(x[2])",best.program.body())
        self.assertEqual(best.program,trained().rank(q,limit=1)[0].program)
        self.assertEqual(len(trained().rank(q,uniform=True,limit=4)),4)

    def test_probabilities_ignore_expected_answer(self):
        def options(answer):
            s = Search(parse_prompt(task("Record with maximum length",[[3],[9,2]],answer)))
            return trained().rank(s)
        self.assertEqual(options([3]),options([9,2]))
        self.assertEqual(options([3])[0].program.steps,("length","argmax"))
        self.assertAlmostEqual(sum(p.probability for p in options([3])),1.0)
