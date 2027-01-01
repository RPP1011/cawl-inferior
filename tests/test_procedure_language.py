from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


class InstructionTests(unittest.TestCase):
    def test_equivalent_forms(self):
        for text in ("Review the file, then sign it. Finally archive it.",
                     "1. Review the file\n2. Sign it\n3. Archive it",
                     "Before you sign it, review the file. Archive it after you sign it.",
                     "Archive it depends on sign it. Review the file before you sign it.",
                     "After you review the file, sign it. Next, archive it."):
            with self.subTest(text=text):
                r=Session().submit({"procedure":text})
                self.assertEqual(r["answer"],["Review the file","Sign it","Archive it"])
                self.assertEqual(len(r["reading"]["links"]),2)

    def test_measured_condition_and_recovery(self):
        session=Session()
        spec={"instructions":"Check the form. Do not release the record until approval arrives.",
              "checks":{"approval arrives":{"program":{"from":"approval","op":"count",
                        "where":[["ok","=",True]]},"equals":1}}}
        r=session.submit({"plan":{"name":"review","create":spec}})
        self.assertEqual(r["remaining"],["Check the form","Release the record"])
        t=session.submit({"plan":{"name":"review","begin":"Check the form"}})["attempt"]
        done=session.submit({"plan":{"name":"review","complete":t,"evidence":"Log 9"}})
        self.assertEqual(done["status"],"blocked")
        self.assertEqual(done["missing"],["approval arrives"])
        session.submit({"world":{"observe":{"approval":[{"ok":True}]}}})
        self.assertEqual(session.submit({"text":"Where did we leave off?"})["status"],"ready")
        deps=session.submit({"world":{"collection":"plan_dependencies"}})["rows"]
        self.assertEqual(deps[0]["target"],"Release the record")

    def test_refuse_ambiguous_conditions_and_cycles(self):
        for bad in ("Do not send it until paid.","Approve it unless blocked.",
                    "Release it when checked.", "Never upload it.","Run it. Then run it."):
            with self.assertRaises(ValueError):
                Session().submit({"procedure":bad})
        loop=Session().submit({"procedure":"Review before signing. Signing before review."})
        self.assertEqual(loop["status"],"unreachable")

    def test_catalog_and_typed_edges(self):
        catalog=[dict(name="scan",description="Scan the label",outputs=["code"]),
                 dict(name="lookup",description="Find the product",inputs=["code"],outputs=["record"]),
                 dict(name="export",description="Export the receipt",inputs=["record"])]
        r=Session().submit({"procedure":{"instructions":"Scan the label. Find the product. Export the receipt.",
                                         "catalog":catalog}})
        self.assertEqual(r["answer"],["scan","lookup","export"])
        self.assertEqual([l["rule"] for l in r["reading"]["links"]],["input code","input record"])
        self.assertEqual(r["reading"]["unmatched"],[])
        self.assertTrue(all(n["matched"] for n in r["reading"]["nodes"]))
        with self.assertRaises(ValueError):
            Session().submit({"procedure":{"instructions":"Never scan the label","catalog":catalog}})

    def test_run_keeps_phrases_but_starts_no_tool(self):
        s=Session()
        r=s.submit({"plan":{"name":"demo","create":"Before you publish, review. Then notify."}})
        self.assertEqual(r["remaining"],["Review","Publish","Notify"])
        self.assertFalse(s.tools.pending)
        self.assertIn("Before you publish",s.world.compute({"from":"plan_steps","op":"select",
                                                             "field":"phrase"})["answer"][0])
