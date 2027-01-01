import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from action_grammar import Lexicon
from solve import Session


def teach(s,swap):
    rows=[["lo","scan"],["mi","issue"],["po","file"],
          ["lo before mi","issue scan" if swap else "scan issue"],
          ["mi before lo","scan issue" if swap else "issue scan"]]
    assert s.submit({"teach":rows})["accepted"]


class RouteTests(unittest.TestCase):
    def test_copy_order_comes_from_data(self):
        for output,values in [("send review",("send B","review A")),("review send",("review A","send B"))]:
            reader=Lexicon([("test","review dax send",output)])
            rule,pair=reader.match("review A dax send B")
            self.assertEqual(pair,values)

    def test_plain_and_catalog_follow_opposite_teachings(self):
        for reverse in (False,True):
            s=Session()
            teach(s,reverse)
            text="po before lo"
            expected=["file","scan"][::(-1 if reverse else 1)]
            for data in (text,{"instructions":text,"catalog":[{"name":"file"},{"name":"scan"}]}):
                r=s.submit({"procedure":data})
                self.assertEqual(r["answer"],expected)
                self.assertTrue(r["reading"]["grammar"]["trace"])
            self.assertEqual(s.submit({"procedure":{"instructions":text,
                "catalog":[{"name":"file"}]}})["status"],"clarify")

    def test_progress_is_teachable(self):
        s=Session()
        s.submit({"plan":{"name":"job","create":"Review. Then publish."}})
        for meaning in ("remaining","completed"):
            s.submit({"teach":[["dax",meaning],["zup","job"],["dax zup",meaning+" job"]]})
            r=s.submit({"text":"dax zup"})
            self.assertEqual(r["name"],"job")
            self.assertEqual("Review → Publish" in r["answer"],meaning=="remaining")
            self.assertTrue(r["question_grammar"]["trace"])

    def test_teaching_overrides_inherited_vocabulary_inside_a_phrase(self):
        s=Session()
        query={"procedure":{"instructions":"Resize the photo",
                            "catalog":[{"name":"Resize image"},{"name":"Resize document"}]}}
        self.assertEqual(s.submit(query)["answer"],["Resize image"])
        s.submit({"teach":[["photo","document"]]})
        self.assertEqual(s.submit(query)["answer"],["Resize document"])
        self.assertEqual(Session().submit(query)["answer"],["Resize image"])

    def test_composition_with_new_spans_and_mixed_vocabulary(self):
        s=Session()
        teach(s,True)
        self.assertEqual(s.submit({"procedure":"Send parcel before read report"})["answer"],
                         ["Read report","Send parcel"])
        self.assertEqual(s.submit({"procedure":"lo then po"})["answer"],["scan","file"])
        r=s.submit({"procedure":{"instructions":"lo then archive a receipt",
                                 "catalog":[{"name":"scan"},{"name":"archive"}]}})
        self.assertEqual(r["answer"],["scan","archive"])
        self.assertEqual(r["reading"]["nodes"][0]["rule"],"grammar")

    def test_taught_single_calls_remain_schema_checked(self):
        def tool(name):
            fields={"id":{"type":"integer"}}
            return {"type":"function","function":{"name":name,
                    "parameters":{"type":"object","properties":fields,"required":["id"]}}}
        offered=[tool("lookup"),tool("fetch")]
        for name in ("fetch","lookup"):
            session=Session()
            session.submit({"teach":[["dax",name],["blue","24"],["red","35"],
                                     ["dax blue",name+" 24"]]})
            request={"text":"dax red","tools":offered}
            self.assertNotIn("tool_calls",session.submit(dict(request,text="never dax red")))
            explicit=[dict(t,patterns=[]) for t in offered]
            self.assertNotIn("tool_calls",session.submit(dict(request,tools=explicit)))
            reply=session.submit(request)
            fn=reply["tool_calls"][0]["function"]
            self.assertEqual(fn["name"],name)
            self.assertEqual(json.loads(fn["arguments"]),{"id":35})
            self.assertTrue(reply["grammar"]["trace"])
