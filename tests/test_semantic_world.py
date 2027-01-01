import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session

MODULE = '''class Top:
    def send(self, data, timeout=None):
        return data

class Mid(Top):
    pass

class Leaf(Mid):
    def send(self, data, timeout=None):
        payload = data
        payload.append("t")
        return super().send(payload)
'''


class SemanticsTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def put(self, text=MODULE, **extra):
        return self.s.submit({"world":{"source":dict(path="parts.py",text=text,**extra)}})

    def rows(self, collection):
        return self.s.submit({"world":{"collection":collection}})["rows"]

    def test_alias_flows_and_inherited_dispatch(self):
        self.put(focus="Leaf.send")
        ids = {r["name"]:r["identity"] for r in self.rows("identities")}
        self.assertEqual(ids["data"],ids["payload"])
        self.assertEqual(self.rows("inheritance")[0]["distance"],2)
        used = [r for r in self.rows("flows") if r["identity"]==ids["data"]]
        self.assertEqual([r["kind"] for r in used],["assign","mutate","positional"])
        self.assertEqual((used[-1]["target"],used[-1]["callee"]),("data","Top.send"))
        reply = self.s.submit({"text":"Select source in flows where kind = mutate"})
        self.assertEqual(reply["answer"], ["payload"])
        self.assertIn("/source/parts.py#L11:8",reply["evidence"])
        json.dumps(reply)

    def test_rebinding_and_branch_join(self):
        self.put("""def f(a, flag):
    b = a
    c = b.copy()
    if flag:
        b = []
    b.clear()
    c.clear()
    return a
""")
        ids = self.rows("identities")
        self.assertEqual(ids[2]["identity"],ids[0]["identity"])
        self.assertNotEqual(ids[3]["identity"],ids[0]["identity"])
        mutations = [r for r in self.rows("flows") if r["kind"]=="mutate"]
        self.assertEqual([r["identity"] for r in mutations],["",ids[3]["identity"]])
        self.assertEqual(self.rows("flows")[-1]["identity"],ids[0]["identity"])

    def test_no_guess_when_multiple_inheritance_or_cycle(self):
        self.put(MODULE.replace("Leaf(Mid)", "Leaf(Mid, Top)"), focus="Leaf.send")
        self.assertEqual(self.rows("inheritance"), [])
        self.put(MODULE.replace("Top:", "Top(Leaf):"))
        self.assertEqual(self.rows("inheritance"), [])

    def test_contracts_and_stale_source_removal(self):
        self.put(focus="Leaf.send")
        needs = {r["kind"]:r for r in self.rows("constraints")}
        self.assertEqual(needs["input"]["subject"],"data")
        self.assertEqual(needs["forward"]["callee"],"Top.send")
        self.assertEqual(needs["forward"]["subject"],"timeout")
        self.put("def transform(count=None):\n    return count or 9\n")
        result = self.s.submit({"text":"Select subject in constraints where kind = presence"})
        self.assertEqual(result["answer"],["count"])
        self.assertEqual(self.rows("inheritance"),[])
        self.assertEqual(result["evidence"],["/source/parts.py#L2:11"])

    def test_protocol_and_exception_facts(self):
        self.put("""class Base:
    def __hash__(self):
        return hash(self.id)
class Child(Base):
    def __eq__(self, other):
        return self.id == other.id
    def f(self, val):
        try:
            return int(val)
        except ValueError:
            return 0
""")
        issues = {r["kind"]:r for r in self.rows("constraints")}
        self.assertEqual(issues["hash"]["expected"], "Base.__hash__")
        self.assertEqual(issues["comparison"]["expected"],"NotImplemented")
        self.assertEqual(issues["fallback"]["first"],9)
