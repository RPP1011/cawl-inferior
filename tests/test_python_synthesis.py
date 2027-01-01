"""Synthetic prompts exercise the Python grammar without benchmark assets."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from compositional_code import parse_prompt, synth


class ExampleTests(unittest.TestCase):
    def test_named_pairs_and_malformed_arguments(self):
        prompt = '''def pick(pool, limit):
            """Return the highest values in ascending order.
            Input: limit=2, pool=[7, -3, 4]
            Output: [4, 7]
            Input: pool=[1], limit=0
            Output: []
            Input: pool=[1], limit=3, limit=4
            Output: [1]
            Input: pool=side_effect(), limit=1
            Output: [1]
            """'''
        self.assertEqual(parse_prompt(prompt)[5], [(([7,-3,4],2),[4,7]), (([1],0),[])])
        self.assertIn('sorted(a)[-b:] if b else []', synth(prompt))

    def test_gap_separates_initial_conditions_from_checks(self):
        prompt = '''def blend(i):
            """Return the term of the sequence adding the previous terms.
            blend(0) = 2
            blend(1) = 5
            blend(2) = 4
            blend(4) = 20
            blend(5) = 35
            """'''
        self.assertIn('vals = [2, 5, 4]', synth(prompt))
        self.assertIsNone(synth(prompt.replace('35','37')))

    def test_rolling_prefix_synonym(self):
        prompt = '''def record(events):
            """Compute the rolling maximum so far.
            record([5, 3, 9, -1]) => [5, 5, 9, 9]
            """'''
        self.assertIn('accumulate(a, max)',synth(prompt))
