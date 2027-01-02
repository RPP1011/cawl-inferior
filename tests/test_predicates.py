"""Contrastive predicates are checked Flow programs with no fallback reading."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.relational.predicates import predicate


class PredicateTests(unittest.TestCase):
    def test_same_values_different_labels_change_the_rule(self):
        observations = [((1,),True),((2,),True),((3,),False),((4,),False)]
        checks = [((0,),True),((5,),False)]
        first = predicate(observations,checks)
        second = predicate([((2,),False),*observations[2:],observations[0]],checks)
        self.assertTrue(first.run(2))
        self.assertFalse(second.run(2))
        self.assertEqual(first.root.describe(),'<=(arg1, 2)')
        self.assertFalse(any(n.primitive for n in first.root.walk()))

    def test_different_domains_and_compositions(self):
        # Either a short trip or a large remaining budget suffices.
        pairs = [((2,1),True),((3,1),False),((4,2),True),((4,1),False),((2,2),True)]
        checks = [((12,3),True),((7,0),False)]
        rule = predicate(pairs,checks)
        self.assertEqual(rule.root.describe(),'any(flags(<=(arg1, 2), >(arg2, 1)))')
        self.assertEqual(predicate(pairs[::-1],checks).root,rule.root)

    def test_ties_missing_contradictions_and_failed_checks_abstain(self):
        # A check that distinguishes two tied hypotheses cannot break the tie.
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            predicate([((1,1),True),((2,2),False)],[((1,2),True)])
        with self.assertRaisesRegex(ValueError,'contradicted'):
            predicate([((1,),True),((2,),False)],[((3,),True)])
        for rows in ([],[((1,),True)], [((1,),True),((1,),False)],
                     [((1,),True),((2,),1)], [((1,2),True),((1,),False)]):
            with self.assertRaises(ValueError):
                predicate(rows,[((3,),True)])
