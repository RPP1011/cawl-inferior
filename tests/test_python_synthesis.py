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
        from synthesis_views import views
        from compositional_code import Search
        prompt = '''def review(ids):
            """Sort numbers with no odd digits.
            review([13,24,40,3,6]) => [6,24,40]
            review([107,108,95]) => []
            """'''
        s = Search(parse_prompt(prompt))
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
        from compositional_code import Search
        from world_synthesis import proposals
        prompt = '''def collapse(n):
            """Find the product of even digits. Use -1 for no matches.
            collapse(248) -> 64
            collapse(135) -> -1
            collapse(204) -> 0
            """'''
        search = Search(parse_prompt(prompt))
        fits = [p for p in proposals(search)
                if all(p.evaluate(*args)==y for args,y in search.cases)]
        self.assertEqual(len(fits),1)
        self.assertEqual([fits[0].evaluate(x) for x in (39,0,6258)],[-1,0,96])
