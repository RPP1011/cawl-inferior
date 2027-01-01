import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from source_world import Source

SAMPLE = '''class Bag(Parent):
    def add(self, n=2, *, label=None):
        if n > 0:
            self.size = helper(n, label=label)
        return self.size
'''


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()
        self.s.submit({"world":{"source":{"path":"demo/bag.py", "text":SAMPLE}}})

    def test_relations_and_provenance(self):
        for q, target in (("Count symbols",2), ("Select base in bases",["Parent"]),
                          ("Select callee in calls where scope = Bag.add",["helper"]),
                          ("Select name in parameters where required = false",["n","label"]),
                          ("Select target in assignments",["self.size"]),
                          ("Select test in conditions",["n > 0"]),
                          ("Count references where name = label",1)):
            result = self.s.submit({"text":q})
            self.assertEqual(result["answer"],target)
            self.assertIn("/source/demo/bag.py#L",result["evidence"][0])
        self.assertIn("calls",self.s.submit({"world":{"facts":"Eva is at the park.","inspect":True}})["collections"])

    def test_atomic_replacement(self):
        w = lambda src: self.s.submit({"world":{"source":src}})
        for bad in ({"path":"../x.py","text":"x=2"}, {"path":"x.py","text":"def nope("},
                    {"path":"x.py","text":SAMPLE,"focus":"bad"}):
            with self.assertRaises(ValueError):
                w(bad)
            self.assertEqual(self.s.submit({"text":"Count symbols"})["answer"],2)
        w({"path":"x.py","text":"raise RuntimeError('never executed')"})
        self.assertEqual(self.s.submit({"text":"Count symbols"})["answer"],0)

    def test_scope_separation_and_utf8(self):
        source = Source("demo.py","def f():\n    é = 3; value = g(é)\n    def inner():\n        h()\n")
        code = source.one("f").body[1].value
        a,b = source.span(code)
        self.assertEqual(source.raw[a:b].decode(),"g(é)")
        self.assertEqual([x["scope"] for x in source.tables("f")["calls"].rows], ["f","f.inner"])
        json.dumps(self.s.submit({"world":{"inspect":True}}))
