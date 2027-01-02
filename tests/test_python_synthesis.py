"""Synthetic prompts exercise the Python grammar without benchmark assets."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from rulelab.python import parse_prompt
from rulelab.planner import synth


class ExampleTests(unittest.TestCase):
    def test_mixed_worked_examples(self):
        prompt = '''def cost(n):
            """Compute the cost.
            cost(1) ➞ (3 + 1) * 2 = 8
            cost(2) ⇒ 1 + 2 = 9
            cost(3) → 8 // 0
            cost(4) → 2 ** 10000000
            cost(5) → other()
            cost(6) → [7,8][0]
            cost(7) → "text".upper()
            Input: n=8
            Output: 2 * 11
            For n=9, using the same tariff, the answer is 24.
            """'''
        self.assertEqual(parse_prompt(prompt)[5],[((1,),8),((8,),22),((9,),24)])

    def test_find_the_only_documented_stub(self):
        helper = 'def charge(n):\n    """Compute a charge."""\n    return unknown(n)\n'
        target = 'def bill(n):\n    """bill(1) ⇒ 2"""\n    ...\n'
        for source in (helper + target, target + helper):
            self.assertEqual(parse_prompt(source)[5],[((1,),2)])
        self.assertIsNone(parse_prompt(target + target.replace('bill','price')))

    def test_literal_comment_and_prose_examples(self):
        self.assertEqual(parse_prompt('''def token(x):
            token(1)  # returns "first"
            token(2)  # returns ""broken"
            token(3)  # => "a" + "b"
            token(4)  # just a comment
            token(5)  # yields "last"
            ''')[5], [((1,), 'first'), ((5,), 'last')])
        self.assertEqual(parse_prompt('''def value(x, k):
            Given k=2, x=[4, 5], the result is 9
            For x=[6], k=1 the answer should be 6
            For x=f(), k=1 the output is 2
            ''')[5], [(([4, 5], 2), 9), (([6], 1), 6)])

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


class PlanningTests(unittest.TestCase):
    def setUp(self):
        from solve import Session
        self.session = Session()

    def test_scatter_and_followup(self):
        result = self.session.submit({"text":'''def tidy(events):
            """Sort every third value starting at index 1.
            tidy([7,8,6,5,2,4,1,3]) => [7,2,6,5,3,4,1,8]
            tidy([]) => []
            """'''})
        self.assertEqual(result["source"],"code")
        self.assertIn("out[1::3] = sorted(a[1::3])",result["answer"])
        self.assertEqual(result["trace"]["chosen"]["checks"],"11")
        query = self.session.submit({"text":"Select steps from synthesis_plans where matched = 2"})
        self.assertEqual(query["answer"],["slice 1::3 / sorted / scatter"])
        self.assertEqual(query["revision"],result["trace"]["revision"])
        with self.assertRaises(ValueError):
            self.session.submit({"world":{"observe":{"synthesis_plans":[{"matched":1}]}}})

    def test_ambiguous_plans_and_conflicting_evidence(self):
        prompt = '''def adjust(samples):
            """Sort some values.
            adjust([6,8,3,7,1]) => [1,8,3,7,6]
            adjust([]) => []
            """'''
        first = self.session.submit({"text":prompt})
        self.assertEqual(first["source"],"clarify-code")
        self.assertGreater(len(first["trace"]["finalists"]),1)
        second = self.session.submit({"text":prompt.replace("some","every fourth")})
        self.assertIn("[0::4]", second["answer"])
        third = self.session.submit({"text":prompt.replace("adjust([]) => []","adjust([9]) => [1]")})
        self.assertEqual(third["trace"]["exact"],0)
        self.assertEqual(third["source"],"clarify-code")


class ViewTests(unittest.TestCase):
    def test_nested_filter_on_fresh_inputs(self):
        from rulelab.discovery.views import views
        from rulelab.discovery.problem import Problem
        prompt = '''def review(ids):
            """Sort numbers with no odd digits.
            review([13,24,40,3,6]) => [6,24,40]
            review([107,108,95]) => []
            """'''
        s = Problem(parse_prompt(prompt))
        matches = [v for v in views(s) if all(sorted(v.evaluate(*args))==y for args,y in s.cases)]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0].evaluate([80,9,20,17,0]),[80,20,0])

    def test_split_count_and_filter(self):
        from solve import Session
        reply = Session().submit({"text":'''def tags(text, size):
            """Keep words with exactly size uppercase letters.
            tags("ABC mice AbC zY", 2) -> ["AbC"]
            tags("Tea xyz P QR", 1) -> ["Tea", "P"]
            tags("", 1) -> []
            """'''})
        self.assertEqual(reply["source"],"code")
        self.assertIn("isupper()",reply["answer"])

    def test_default_is_learned_only_on_an_empty_projection(self):
        from rulelab.discovery.problem import Problem
        from rulelab.discovery.proposals import proposals
        prompt = '''def collapse(n):
            """Find the product of even digits. Use -1 for no matches.
            collapse(248) -> 64
            collapse(135) -> -1
            collapse(204) -> 0
            """'''
        search = Problem(parse_prompt(prompt))
        fits = [p for p in proposals(search)
                if all(p.evaluate(*args)==y for args,y in search.cases)]
        self.assertEqual(len(fits),1)
        self.assertEqual([fits[0].evaluate(x) for x in (39,0,6258)],[-1,0,96])


class BindingTests(unittest.TestCase):
    def plan(self,prompt):
        from rulelab.discovery.problem import Problem
        from rulelab.discovery.proposals import proposals
        search = Problem(parse_prompt(prompt))
        fits = [p for p in proposals(search)
                if all(p.evaluate(*args)==y for args,y in search.cases)]
        self.assertEqual(len(fits),1)
        return fits[0]

    def test_coordinate_order_and_ragged_rows(self):
        plan = self.plan('''def find_cells(rows, color):
            """Find coordinates by column descending then row ascending.
            find_cells([[2,2],[],[2,5,2],[2,2]], 2) => [(2,2),(0,1),(3,1),(0,0),(2,0),(3,0)]
            find_cells([], 5) => []
            """''')
        self.assertEqual(plan.evaluate([[],[6],[4,6],[6]],6),[(2,1),(1,0),(3,0)])

    def test_original_position_and_ties(self):
        plan = self.plan('''def top(events):
            """Return index and value for the largest odd measurement.
            top([5,8,9,9]) => [2,9]
            top([2,4,6]) => []
            """''')
        self.assertEqual(plan.evaluate([20,7,3,7]),[1,7])

    def test_infer_progression_roles_and_negative_step(self):
        plan = self.plan('''def samples(count, initial):
            """Build a decreasing sequence.
            samples(3, 20) => [20, 16, 12]
            samples(1, 9) => [9]
            """''')
        self.assertEqual(plan.evaluate(5,1),[1,-3,-7,-11,-15])
