"""Small independent goals for the example-directed composition pass."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from rulelab.discovery.problem import Problem
from rulelab.python import parse_prompt
from rulelab.discovery.terms import decompose, fits
from rulelab.discovery.pairs import candidates
from rulelab.planner import Planner
from shared_world import SharedWorld


def search(doc, args='a'):
    return Problem(parse_prompt('def action('+args+'):\n    """'+doc+'"""'))


class CompositionTests(unittest.TestCase):
    def test_aligned_neighbors(self):
        s = search("""Return the absolute gap between adjacent readings.
            action([1, 4, 0]) -> [3, 4]
            action([8, 3]) -> [5]""")
        self.assertIn('zip(a, a[1:])', Planner(SharedWorld()).compose(s))
        matches = [p for p in candidates(s) if all(p.evaluate(*x)==y for x,y in s.cases)]
        self.assertEqual([p.evaluate([9,5,6]) for p in matches], [[4,1]])

    def test_scaling(self):
        s = search("""Normalize each measurement by the total.
            action([3, 1]) -> [0.75, 0.25]
            action([1, 1]) -> [0.5, 0.5]""")
        self.assertIn('scale = sum(a)', Planner(SharedWorld()).compose(s))

    def test_count_groups_with_ties(self):
        s = search("""Count the least frequent words, keeping all ties.
            action("red fox red hen") -> {"fox": 1, "hen": 1}
            action("") -> {}""")
        planner = Planner(SharedWorld())
        self.assertIn('min(counts.values()', planner.compose(s))
        self.assertEqual(planner.trace['chosen']['checks'], '11')

    def test_do_not_extrapolate_a_threshold_from_equal_counts(self):
        s = search("""List integers with a frequency at least as high as their value.
            action([2,2,3]) -> [2]
            action([3,3]) -> []
            action([1,3]) -> [1]""")
        self.assertIn('n >= x', Planner(SharedWorld()).compose(s))

    def test_nonnumeric_data_never_multiplied(self):
        s = search("""Return weighted products by index.
            action([[4], [1]]) -> [[4], [1]]""")
        self.assertFalse(any('x*y' in p.body for p in candidates(s)))

    def test_numeric_formatting_and_wrappers(self):
        s = search("""Use a hex numeral with a prefix 'id-'.
            action(26) # returns "id-1a"
            action(11) # returns "id-b" """)
        self.assertIn("'id-' + format(a, 'x')", Planner(SharedWorld()).compose(s))
        self.assertIsNone(Planner(SharedWorld()).compose(search("""
            Use hex. action(26) -> "unknown1a" """)))

    def test_guarded_conversion(self):
        s = search("""If a is less than b, return None. Otherwise floor the midpoint.
            action(8, 3) -> 5
            action(3, 9) -> None
            action(2, 2) -> 2""", 'a, b')
        code = Planner(SharedWorld()).compose(s)
        self.assertIn('if a < b', code)
        self.assertIn('math.floor', code)

    def test_power_predicates(self):
        s = search("""Test for perfect fourth powers.
            action(16) -> True
            action(-16) -> False
            action(17) -> False""")
        good = [t for _, t in decompose(s) if fits(t, s.cases)]
        self.assertEqual([t.run(625) for t in good], [True])
        self.assertFalse(good[0].run(626))

    def test_independent_columns_and_missing_values(self):
        s = search("""Return the smallest odd and largest even readings, default None.
            action([4, 3, 8, 1]) -> (1, 8)
            action([6]) -> (None, 6)
            action([]) -> (None, None)""")
        planner = Planner(SharedWorld())
        self.assertIn('default=None', planner.compose(s))
        self.assertEqual(planner.trace['chosen']['checks'], '111')
        good = [t for _, t in decompose(s) if fits(t, s.cases)]
        self.assertEqual([t.run([9,5,3]) for t in good], [(3,None)])

    def test_both_branches_require_evidence(self):
        s = search("""If the string contains any digit, reverse it. Otherwise use upper case.
            action("w1q") -> "q1w"
            action("road") -> "ROAD"
            action("Z3!") -> "!3Z" """)
        planner = Planner(SharedWorld())
        self.assertIn('isdigit()', planner.compose(s))
        self.assertIn('partition', planner.trace['chosen']['steps'])
        s.cases.pop(1)
        s.values.pop(1)
        s.target.pop(1)
        self.assertFalse(list(decompose(s)))

    def test_parameter_binding(self):
        s = search("""If even, choose the last item. Otherwise use the second.
            action(6, "day", "sun") -> "sun"
            action(9, "rain", "sky") -> "rain" """, 'x, light, dark')
        good = [t for _, t in decompose(s) if fits(t, s.cases)]
        self.assertEqual([t.run(0, 'fog', 'cloud') for t in good], ['cloud'])
