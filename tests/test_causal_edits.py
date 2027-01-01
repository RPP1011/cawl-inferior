import os
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from causal_edits import fit, laboratory
from solve import Session


def repair(session,code,issue,causal=True):
    return session.submit({"repair":dict(issue=issue,files={"lib/new.py":code},
                                         discover=True,causal=causal)})


def custom():
    return {"before":"left == right","after":"left <= right",
            "inputs":[dict(left=x,right=y) for x,y in ((None,None),(4,4),(4,1),(1,4))]}


class Causal(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CAWL_DOCKER_TESTS"),"opt-in sandbox integration")
    def test_transfer_from_observed_execution(self):
        s=Session()
        cases=[dict(args=[x,y],expect=x+y) for x,y in ((8,0),(8,2),(4,0),(4,-2))]
        task=dict(source={"path":"account.py","focus":"amount",
                          "text":"def amount(credit, gift):\n    return credit - gift\n"},
                  cases=cases,causal=True)
        result=s.submit({"experiment":task})
        self.assertEqual(result["trace"]["transfer"]["status"],"learned",result["trace"]["transfer"])
        row=s.submit({"world":{"collection":"causal_rules"}})["rows"][0]
        self.assertEqual((row["after"],row["source"]),("v0 + v1","account.py"))
        self.assertIn("parts + fees",repair(s,"def subtotal(parts, fees):\n    return parts - fees\n",
                                          "assert subtotal(90,13) == 103\nassert subtotal(16,0) == 16")["answer"])
        self.assertNotIn("executions",s.world.tables)
        s.submit({"world":{"source":{"path":"next.py","text":"x=0"}}})
        self.assertNotIn("causal_sites",s.world.tables)
        self.assertIn("causal_trials",s.world.tables)
        s.submit({"reset":True})
        self.assertNotIn("causal_rules",s.world.tables)

    def test_learn_replacement_from_outputs_only(self):
        s=Session()
        samples=[dict(inputs=dict(a=a,b=b),expect=a+b)
                 for a,b in [(9,0),(9,3),(9,-4),(1,0)]]
        demo=dict(before="a - b",examples=samples)
        code="def total(base, tax):\n    return base - tax\n"
        req="assert total(40,6) == 46\nassert total(20,0) == 20"
        self.assertFalse(repair(s,code,req)["answer"])
        s.submit({"world":{"interventions":[demo]}})
        proposals=s.submit({"world":{"collection":"causal_hypotheses"}})["rows"]
        self.assertEqual([r["expression"] for r in proposals if not r["failures"]],["a + b"])
        self.assertIn("base + tax",repair(s,code,req)["answer"])
        self.assertEqual(s.submit({"text":"Count causal_rules"})["answer"],1)
        with self.assertRaises(ValueError):
            fit([dict(demo,examples=[dict(inputs=dict(a=0,b=b),expect=b) for b in (0,1,2)])])

    def test_contrast_invariants(self):
        s=Session()
        s.submit({"world":{"interventions":laboratory()}})
        self.assertEqual(s.submit({"text":"Count causal_trials"})["answer"],35)
        rows=s.submit({"world":{"collection":"causal_rules"}})["rows"]
        self.assertEqual(len(rows),8)
        self.assertTrue(all(r["contrasts"]>0 and r["preserved"] and r["changed"] for r in rows))
        previous=s.world
        for bad in [custom(),dict(laboratory()[0],inputs=[{"a":1,"b":1}]*3),
                    dict(laboratory()[0],after="__import__('os')"),
                    dict(laboratory()[0],after="a if b else 345"),
                    dict(laboratory()[0],inputs=[{"a":a,"b":b} for a,b in [(1,1),(2,2),(3,4)]])]:
            with self.assertRaises(ValueError):
                s.submit({"world":{"interventions":[bad]}})
            self.assertIs(s.world,previous)

    def test_unseen_syntax_learned_in_context(self):
        s=Session()
        demonstration=dict(before="a == b",after="a <= b",
                           inputs=[dict(a=a,b=b) for a,b in [(0,8),(2,2),(2,1),(2,8)]])
        # No primitive condition distinguishes (0,8) and (2,8) from the unchanged pairs.
        with self.assertRaises(ValueError):
            fit([demonstration])
        # Learn a new operator shape never used in the default lab.
        demonstration=dict(before="a and b",after="b if a is not None else a",
                           inputs=[dict(a=a,b=4) for a in (0,"",None,2)])
        result=s.submit({"context":{"interventions":[demonstration]},"world":{"collection":"causal_rules"}})
        self.assertEqual(result["rows"][0]["condition"],"v0 falsy but present")
        self.assertNotIn("causal_rules",s.world.tables)
        code="def price(tax, fee):\n    return tax and fee\n"
        req="assert price(0, 100) == 100\nassert price(None, 8) == None"
        self.assertFalse(repair(s,code,req)["answer"])
        s.submit({"world":{"interventions":[demonstration]}})
        answer=repair(s,code,req)
        self.assertIn("fee if tax is not None else tax",answer["answer"])
        self.assertEqual(s.submit({"text":"Count causal_checks"})["answer"],2)
        self.assertEqual(s.submit({"text":"Count causal_sites"})["answer"],1)
        self.assertFalse(repair(Session(),code,req)["answer"])

    def test_controls_and_scope(self):
        s=Session()
        code="def eligible(âge, limit):\n    if âge < limit:\n        return 'yes'\n    return 'no'\n"
        changed="assert eligible(6,6) == 'yes'"
        both=changed+"\nassert eligible(1,5) == 'yes'\nassert eligible(5,3) == 'no'"
        self.assertFalse(repair(s,code,both,False)["answer"])
        for issue in [changed,"eligible(6,6)","assert eligible(2,4) == 'yes'",both+"\nassert eligible(1,5) == 'no'"]:
            self.assertFalse(repair(s,code,issue)["answer"])
        r=repair(s,code,both)
        self.assertIn("âge <= limit",r["answer"])
        self.assertEqual(r["trace"]["route"],"causal_edit")
        self.assertEqual([c["status"] for c in r["trace"]["causality"]["checks"]],
                         ["fixed","preserved","preserved"])
        self.assertFalse(repair(s,"@untrusted\n"+code,both)["answer"])
        self.assertFalse(repair(s,code.replace("if âge", "danger()\n    if âge"),both)["answer"])
        self.assertNotIn("causal_sites",Session().world.tables)

    def test_trace_is_no_oracle(self):
        s=Session()
        code="def seek(table, key):\n    return table[key]\n"
        issue='File "/tmp/lib/new.py", line 2, in seek\nKeyError: x'
        trace=repair(s,code,issue)
        self.assertFalse(trace["answer"])
        self.assertTrue(trace["trace"]["causality"]["sites"][0]["frame"])
        self.assertEqual(trace["trace"]["causality"]["sites"][0]["possible_error"],"KeyError")
        req=issue+"\nassert seek({},'q') is None\nassert seek({'p': 9},'p') == 9"
        self.assertIn("table.get(key)",repair(s,code,req)["answer"])
        self.assertFalse(repair(s,code,req+"\nassert seek({},'bad') == 100")["answer"])
        self.assertFalse(repair(s,code,issue+"\nassert seek(__import__('os'),'q') is None")["answer"])

    def test_repeated_fixes_decline_ambiguous(self):
        code="def calc(x,y):\n    return x < y\n"
        req=dict(causal=True,issue="assert calc(4,4)\nassert not calc(7,3)",
                 files={"one.py":code,"two.py":code})
        result=Session().submit({"repair":req})
        self.assertEqual(result["trace"]["route"],"ambiguous")
        self.assertFalse(result["answer"])
        with self.assertRaises(ValueError):
            Session().submit({"repair":dict(req,causal=1)})
