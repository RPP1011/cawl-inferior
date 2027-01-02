"""Input positions retain their identity even when their values coincide."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.relational.algebra import NUMBER, TEXT, Program, Step, Type, seq, source_type
from rulelab.relational.domains import Grouping, learn_domains
from rulelab.relational.grammar import trained


class DomainTests(unittest.TestCase):
    def test_induce_attributes_from_contrasts(self):
        learned = learn_domains([(['dax','wug'],'pqrs',['pqr','qrs']),
                                 (['dax'],'pqr',['pq','qr']),
                                 (['wug'],'pqrs',['pqr','pqs','prs','qrs'])])
        self.assertEqual(learned,{'dax':('layout','windows'), 'wug':('width',3)})
        with self.assertRaises(ValueError):
            learn_domains([(['ambiguous'],'xyz',['xy','xz','yz'])])
        self.assertEqual(trained().group_words['pairs'],('width',2))

    def test_positions_and_bounds(self):
        domain = Grouping('combinations',3)
        items = [5,7,7,5]
        self.assertEqual(domain.run([items]),[(5,7,7),(5,7,5),(5,7,5),(7,7,5)])
        self.assertEqual(domain.run([[]]),[])
        self.assertEqual(items,[5,7,7,5])
        with self.assertRaises(ValueError):
            Grouping('permutations',4).run([list(range(1000))])

    def test_length_role_and_composition(self):
        domain = Grouping('windows',2,1,0)
        self.assertEqual(source_type(domain,(NUMBER,seq(TEXT))),seq(Type('record',(TEXT,TEXT))))
        plan = Program(domain,(Step('agree','map'),Step('any')))
        self.assertTrue(plan.run(3,['a','b','b']))
        self.assertFalse(plan.run(0,[]))
        self.assertIn('zip(b[:a], b[:a][1:])',plan.python('ab'))
        for size in (1,2.0,False):
            with self.assertRaises(ValueError):
                plan.run(size,['x','x'])
