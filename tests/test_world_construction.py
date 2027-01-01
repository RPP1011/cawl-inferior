"""Properties of early pruning, including cases where pruning is unsafe."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.discovery.beam import Beam, Witness
from rulelab.discovery.problem import Problem
from rulelab.python import parse_prompt
from rulelab.construction import Construction,admit,derivation,promising


class ConstructionTests(unittest.TestCase):
    def setUp(self):
        search = Problem(parse_prompt('''def f(xs, k):
            """Add k to the sum.
            f([2,3], 5) == 10
            f([1], 3) == 4
            """'''))
        self.c = Beam(search)
        self.root = next(self.c.seeds())

    def test_closed_operands_and_types(self):
        c,w = self.c,self.root
        calls = []
        def evaluate(a,b):
            calls.append(b)
            return True
        self.assertIsNone(c.make(w,'sum(@)',evaluate,terminal=True))
        self.assertEqual((calls,c.stats.missing_operand),([],1))
        self.assertIsNone(c.make(w,'b in @',evaluate,terminal=True))
        self.assertEqual((calls,c.stats.type_conflict),([5],1))
        # An open view can still use the second argument at the next step.
        middle = c.make(w,'sorted(@)',lambda a,b:sorted(a))
        self.assertIsNotNone(middle)
        end = c.make(middle,'sum(@)+b',lambda a,b:sum(a)+b,'sum',terminal=True)
        self.assertEqual(end.observed,(10,4))
        path = derivation(end,c.s.text)
        self.assertEqual([r['cue'] for r in path],['','','sum'])
        self.assertEqual(path[-1]['observations'],'(10, 4)')

    def test_recent_counterexample_first_then_resume(self):
        c,w = self.c,self.root
        calls = []
        def wrong(a,b):
            calls.append(b)
            return 10
        for _ in range(2):
            self.assertIsNone(c.make(w,'sum(@)+b',wrong,terminal=True))
        self.assertEqual(calls,[5,3,3])
        self.assertEqual((c.stats.mismatch,c.stats.resumed),(2,1))
        result = c.make(w,'sum(@)+b',lambda a,b:sum(a)+b,terminal=True)
        self.assertIs(c.best_verified,result)
        self.assertEqual(c.stats.resumed,2)

    def test_preserve_distinct_typed_sequences(self):
        stats,frontier = Construction(),{}
        def item(x,r):
            return Witness('a',None,(x,),r,frozenset(),1)
        admit(frontier,set(),[item([1],1),item([True],2),item((1,),3),item([1],4)],stats)
        self.assertEqual([w.reward for w in frontier.values()],[4,2,3])
        self.assertEqual(stats.grouped,1)
        seen = set(frontier)
        admit(frontier,seen,[item([True],5)],stats)
        self.assertEqual(stats.grouped,2)

    def test_reserve_keeps_ties_and_uncertain_branches(self):
        prefix = Witness('a',None,(),0.,frozenset(),0)
        best = Witness('b',None,(),2.,frozenset(),1)
        self.assertTrue(promising(prefix,0,None))
        self.assertTrue(promising(prefix,0,Witness('',None,(),0.,frozenset(),0)))
        self.assertFalse(promising(prefix,0,best))
        self.assertTrue(promising(prefix,1,best))

    def test_do_not_prune_parts_of_a_product(self):
        c = Beam(Problem(parse_prompt('''def f(xs, k):
            """Return the sum and k together.
            f([1,2], 1) == (3, 1)
            f([1,4], 9) == (5, 9)
            """''')))
        self.assertFalse(c.simple)
        c.make(next(c.seeds()),'sum(@)',lambda a,b:sum(a),terminal=True)
        self.assertEqual(c.other[0].observed,(3,5))
        self.assertEqual(c.stats.missing_operand,0)
