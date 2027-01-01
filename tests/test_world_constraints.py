from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from world_constraints import examples, contracts, violations, equal


class ContractTests(unittest.TestCase):
    def test_grammar(self):
        before = dict(seq=[2,1,2], n=2)
        result = dict(value=[2,2], before=before, after=before, aliases=[])
        rules = contracts("Limit the number of results. Preserve the original list. "
                          "Return a copy. Preserve relative ordering. Never return null.",
                          list(before), [result])
        self.assertEqual(violations({"expect":[2,2]}, rules, result), [])
        changed = dict(result, value=[1,1,2], aliases=["seq"], after=dict(seq=[],n=2))
        self.assertEqual(violations({"expect":[]}, rules, changed),
                         ["expect","at_most(n)","unchanged(seq)","distinct(seq)","subsequence(seq)"])
        self.assertEqual(violations({"expect":0}, rules, {"error":"Timeout"}), ["Timeout"])

    def test_ambiguous_or_unknown(self):
        inputs = dict(x=[1], y=[2])
        for request in ("return a copy", "return a copy of z", "make it nicer"):
            with self.assertRaises(ValueError):
                contracts(request, list(inputs), [{"before":inputs}])
        self.assertEqual(contracts("Preserve x unchanged", list(inputs), [])[0]["argument"], "x")

    def test_cases(self):
        self.assertFalse(equal({"k":[1]}, {"k":[True]}))
        self.assertTrue(equal([2.0], [2]))
        a = dict(args=[[1]], expect=None)
        b = dict(args=[[2]], expect=[])
        self.assertEqual(examples([a,b]), [a,b])
        for bad in ([a,a], [a], [a,dict(b, other=True)], [a,dict(b,expect=float("inf"))]):
            with self.assertRaises(ValueError):
                examples(bad)

