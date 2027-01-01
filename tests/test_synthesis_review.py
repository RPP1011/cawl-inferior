"""Synthetic ambiguity and controlled follow-up observations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from rulelab.discovery.review import questions


class ReviewTests(unittest.TestCase):
    def test_disagreement_uses_current_evaluators(self):
        s = Session()
        prompt = '''def inspect_readings(samples):
            """Does any value fall below zero?
            inspect_readings([1,3]) == False
            inspect_readings([1,-5]) == True
            """'''
        reply = s.submit({'text':prompt})
        review = reply['trace']['review']
        first,second = review['hypotheses'][:2]
        self.assertIn('for x in a)',first['body'])
        self.assertIn('accumulate',second['body'])
        votes = review['disagreement']
        self.assertTrue(votes)
        self.assertNotEqual(votes[0]['prediction'],votes[1]['prediction'])
        self.assertTrue(all(not v['labeled'] for v in votes))
        rows = s.submit({'world':{'collection':'synthesis_disagreements'}})['rows']
        self.assertEqual(rows,votes)
        with self.assertRaises(ValueError):
            s.submit({'world':{'observe':{'synthesis_hypotheses':[{'id':1}]}}})

    def test_hold_out_observations(self):
        cases = [([2,-1],),([1,-2],)]
        probes = questions(cases)
        self.assertFalse(any(p in cases for p in probes))
        self.assertLessEqual(len(probes),12)
        self.assertEqual(questions([([3]*500,)]),())
        self.assertEqual(questions([(10000000,)]),())
