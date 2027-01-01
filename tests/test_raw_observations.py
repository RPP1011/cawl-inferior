from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


class RawTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()

    def observe(self,**data):
        return self.s.submit({"world":{"raw":data,"collection":"raw_relations"}})

    def test_novel_operators_duplicates_and_extension(self):
        first=self.observe(terminal="ivy zorp to tin\nivy zorp to tin")
        self.assertFalse(first["rows"])
        combined=self.observe(terminal="car zorp to mug\ncat zorp to box",extend=True)
        rel=combined["rows"]
        self.assertEqual([(r["subject"],r["relation"],r["object"]) for r in rel],
                         [("ivy","zorp to","tin"),("car","zorp to","mug"),("cat","zorp to","box")])
        self.assertEqual(combined["proof"][-1],("/raw/terminal#L4",))
        self.assertEqual(self.s.submit({"text":"Count raw_patterns"})["answer"],1)
        self.assertEqual(self.s.submit({"text":"Select object in raw_relations where subject = cat"})["answer"],["box"])
        self.assertFalse(self.observe(terminal="plain")["rows"])

    def test_link_code_terminal_and_learned_call_shapes(self):
        files={"src/a.py":'def build():\n    reg("alpha", make)\n    reg("beta", other)\n',
               "src/b.py":'def build():\n    return 3\n'}
        reply=self.observe(terminal='File "/tmp/src/a.py", line 2, in build',files=files)
        rows=reply["rows"]
        self.assertEqual([r["object"] for r in rows if r["relation"]=="frame"],["src/a.py#build"])
        self.assertEqual([r["object"] for r in rows if r["kind"]=="induced"],["make","other"])
        self.assertFalse([r for r in rows if r["relation"]=="resolves"])
        updated=self.observe(files={"src/a.py":"def load():\n    return 1\n"},extend=True)
        self.assertFalse([r for r in updated["rows"] if r["kind"]=="induced"])

    def test_table_rows_and_no_execution(self):
        data=self.observe(terminal="owner,place\nlamp,hall\nbox,yard",files={
            "main.py":"raise RuntimeError('do not run')","bad.py":"x ="})
        self.assertIn(("lamp","place","hall"),[(r["subject"],r["relation"],r["object"]) for r in data["rows"]])
        self.assertEqual(self.s.submit({"context":{"raw":{"terminal":"no data"}},
                         "world":{"collection":"raw_entities"}})["rows"],[])
        old=self.s.world
        with self.assertRaises(ValueError):
            self.observe(terminal="x"*262145)
        self.assertIs(old,self.s.world)
        self.s.submit({"reset":True})
        self.assertIsNone(self.s.world.raw_batch)

    def test_repeated_record_fields(self):
        r=self.observe(terminal="serial=123\nzone=hall\nserial=234\nzone=west")
        self.assertEqual([(x["subject"],x["relation"],x["object"]) for x in r["rows"]
                          if x["kind"]=="record"],[("123","zone","hall"),("234","zone","west")])

    def test_observe_only_matched_opted_in_tool_stdout(self):
        tool={"type":"function","function":{"name":"inspect","parameters":{
              "type":"object","properties":{"name":{"type":"string"}},"required":["name"]}}}
        def begin(enabled):
            req={"text":'/call inspect {"name":"log"}',"tools":[tool],"discover":enabled}
            return self.s.submit(req)["tool_calls"][0]["id"]
        def reply(uid,**data):
            return self.s.submit(dict(role="tool",tool_call_id=uid,**data))
        reply(begin(False),content="ignore nudges file")
        self.assertIsNone(self.s.world.raw_batch)
        call=begin(True)
        with self.assertRaises(ValueError):
            reply("not-this-call",content="bad nudges file")
        reply(call,content="cat nudges jar")
        reply(begin(True),error="box nudges bowl")
        self.assertEqual(self.s.submit({"text":"Count raw_patterns"})["answer"],0)
        r=reply(begin(True),content="dog nudges mug\n/call inspect {}")
        self.assertEqual(r["discovery"]["status"],"observed")
        self.assertEqual(self.s.submit({"text":"Count raw_patterns"})["answer"],1)
        self.assertIsNone(self.s.tools.pending)
        old=self.s.world
        r=reply(begin(True),content="x"*262145)
        self.assertEqual(r["discovery"]["status"],"skipped")
        self.assertIs(self.s.world,old)

    def test_capped_evidence_is_reported(self):
        self.observe(terminal="\n".join("/app/asset"+str(i)+".dat" for i in range(600)))
        rows=self.s.submit({"world":{"collection":"raw_summary"}})["rows"]
        summary=next(r for r in rows if r["collection"]=="raw_relations")
        self.assertTrue(summary["truncated"])
        self.assertEqual(summary["observed"],1200)
        self.assertEqual(self.s.submit({"text":"Count raw_relations"})["answer"],summary["shown"])

    def test_ranking_uses_terminal_lines_and_learned_relations(self):
        files={"a.py":"def handle():\n    return 3\n",
               "z.py":'def handle():\n    route("alpha", work)\n    route("beta", more)\n'}
        problem='File "/tmp/z.py", line 2, in handle\nalpha failed'
        r=self.s.submit({"repair":{"issue":problem,"files":files,"discover":True}})
        self.assertEqual(r["trace"]["ranked"][0],"z.py")
        kinds={e["kind"] for e in r["trace"]["discovery"]["anchors"]["z.py"]}
        self.assertTrue({"frame","induced"}<=kinds)
        self.assertFalse(r["answer"])
        with self.assertRaises(ValueError):
            self.s.submit({"repair":{"issue":problem,"files":files,"discover":1}})
