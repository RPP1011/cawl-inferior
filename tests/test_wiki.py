import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"tools")]
from wiki_index import build, passages
from solve import Session
import wiki


class WikiIndexTests(unittest.TestCase):
    def test_passage_coverage(self):
        text = "Clouds are white.\n" + "abc. " * 125 + "é" * 1149
        chunks = list(passages(text))
        self.assertEqual("".join("".join(chunks).split()), "".join(text.split()))
        self.assertTrue(all(0 < len(c) <= 500 for c in chunks))
        self.assertEqual(list(passages("\n\n")), [])

    def test_index_includes_late_evidence_and_checks_fts(self):
        with TemporaryDirectory() as d:
            path = Path(d)/"index.db"
            rows = [dict(id="1", title="A", url="https://example.org/A",
                         text="Filler. "*300 + "The last part contains emeralds.")]
            meta = build(path, rows)
            self.assertEqual(meta["articles"], 1)
            with self.assertRaises(FileExistsError):
                build(path, rows)
            db = sqlite3.connect(path)
            try:
                self.assertEqual(db.execute("SELECT page FROM passages WHERE passages MATCH 'emerald'").fetchall(),
                                 [(1,)])
            finally:
                db.close()


class WikiResponseTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        index = Path(temp.name)/"wiki.db"
        rows = [(41, "Riko Logan", "Riko Logan (14 March 1880 – 21 May 1960) was a sculptor."),
                (45, "Yara", "Yara is the capital of Zol country."),
                (46, "Cloud Songs", "Cloud Songs is a novel written by Asha Molina.")]
        build(index, [dict(id=i, title=t, url=f"https://simple.wikipedia.org/?curid={i}", text=body)
                      for i,t,body in rows])
        replacement = patch.object(wiki, "INDEX", index)
        replacement.start()
        self.addCleanup(replacement.stop)
        self.session = Session()

    def ask(self, question):
        return self.session.submit({"wiki":{"question":question}})

    def test_span_and_follow_up(self):
        for q, answer in [("What year was Riko Logan born?", "1880"),
                          ("When did Riko Logan die?", "21 May 1960"),
                          ("What is the capital of Zol?", "Yara"),
                          ("Who wrote Cloud Songs?", "Asha Molina")]:
            result = self.ask(q)
            self.assertEqual(result["answer"], answer)
            row = result["evidence"][0]
            self.assertEqual(row["body"][row["start"]:row["start"]+len(answer)], answer)
            read = self.session.submit({"text": "Select title in wiki_evidence where rank = 1"})
            self.assertEqual(read["answer"], [row["title"]])
            self.assertIn(row["url"], read["evidence"])
            json.dumps(result)

    def test_empty_abstains_and_clears_evidence(self):
        self.ask("Who wrote Cloud Songs?")
        for text in ('zzzzzzzz', '???', '""" * ()'):
            result = self.ask(text)
            self.assertIsNone(result["answer"])
            self.assertEqual(result["evidence"], [])
            self.assertEqual(self.session.submit({"text":"Count wiki_evidence"})["answer"], 0)

    def test_atomic_and_cannot_select_host_path(self):
        self.ask("Who wrote Cloud Songs?")
        before = self.session.world
        for bad in ({"question":"hello", "path":"abc"}, {"question":""}, {"question":"a"*513}):
            with self.assertRaises(ValueError):
                self.session.submit({"wiki":bad})
        with patch.object(wiki, "INDEX", wiki.INDEX.with_suffix(".absent")):
            with self.assertRaises(ValueError):
                self.ask("Who wrote Cloud Songs?")
        self.assertIs(before, self.session.world)
        self.assertIsNone(self.session.submit({"text":"Count wiki_evidence","reset":True}).get("collection"))

    def test_user_table_is_preserved(self):
        self.session.submit({"world":{"observe":{"wiki_evidence":[{"n":1}]}}})
        with self.assertRaises(ValueError):
            self.ask("Who wrote Cloud Songs?")
