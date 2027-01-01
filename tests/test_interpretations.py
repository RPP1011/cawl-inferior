"""Competing readings must explain every example and keep the same obligations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from relations.algebra import FLAG, NUMBER, TEXT, seq
from relations.search import candidates


class OpenLayoutTests(unittest.TestCase):
    def test_layout_is_the_only_free_choice(self):
        for question,xs,outputs in (
                ('Count pairs whose sum is negative',[-3,5,-4,7],[1,2,0]),
                ('How many triples have an odd product?',[1,3,2,5],[1,6,0]),
                ('Count pairs whose mean is positive',[1,-5,3,4],[3,6,1]),
                ('Count pairs with an odd bitwise xor',[8,8,5,7],[4,8,1])):
            with self.subTest(question=question):
                plans = candidates(question,(seq(NUMBER),),NUMBER)
                self.assertEqual([p.binding for p in plans],['combinations','permutations','windows'])
                self.assertEqual(len({p.program.steps for p in plans}),1)
                self.assertEqual([p.program.run(xs) for p in plans],outputs)
                self.assertEqual([p.program.run([]) for p in plans],[0,0,0])
                self.assertEqual(candidates(question,(seq(NUMBER),),NUMBER,limit=2),[])

    def test_types_and_explicit_constraints_still_apply(self):
        plans = candidates('Any matching pairs?',(seq(TEXT),),FLAG)
        self.assertEqual([p.program.run(['ash','oak','ash']) for p in plans],[True,True,False])
        explicit, = candidates('Count adjacent pairs with an even sum',(seq(NUMBER),),NUMBER)
        self.assertEqual(explicit.program.run([3,5,7,2]),2)
        for text in ('Count pairs that oscillate','Count pairs whose sum and product are odd',
                     'Count triples with even values','Count ordered unordered pairs',
                     'Count pairs with an odd sum and a negative product'):
            self.assertFalse(candidates(text,(seq(NUMBER),),NUMBER),text)
        self.assertFalse(candidates('Count pairs with odd product',(seq(TEXT),),NUMBER))
