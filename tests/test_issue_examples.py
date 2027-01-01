from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from issue_examples import calls, eligible


class LiteralTests(unittest.TestCase):
    def test_strict_report_examples(self):
        raw = ">>> f(1)\n5\nassert f(2)==4\nf(x=3) # expected: 6"
        name, cases = eligible(calls(raw))
        self.assertEqual((name,len(cases)),("f",2))
        self.assertEqual(cases[1]["kwargs"],{"x":3})
        self.assertIsNone(eligible(calls(raw+"\nassert f(2)==0")))
        self.assertIsNone(eligible(calls(raw+"\n"+raw.replace("f(","g("))))

    def test_not_code_execution(self):
        self.assertEqual(calls("assert f(eval('x'))==0\nassert x.f(1)==2\nf(1) # prints 0\n"
                               "assert g(1) == 0 == 2\nassert f(1)==len(x)\nassert f(1) != 2"),{})

