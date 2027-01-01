"""Small independent goals for the example-directed composition pass."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from compositional_code import Search, parse_prompt
from synthesis_terms import decompose, fits
from world_synthesis import Planner
from shared_world import SharedWorld


def search(doc, args='a'):
    return Search(parse_prompt('def action('+args+'):\n    """'+doc+'"""'))


class CompositionTests(unittest.TestCase):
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
