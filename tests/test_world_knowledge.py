from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"tools")]
import wiki_index
import build_wiki_facts
import wiki_facts
from solve import Session


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        db, facts = Path(d.name)/"index.db", Path(d.name)/"relations.db"
        rows = [("Three Geese","Three Geese is a novel by Bea Lane."),
                ("Bea Lane","Bea Lane (7 June 1911 – 2 May 1991) was a novelist."),
                ("Tea","Tea is a city of unknown age."),
                ("Bad","Bad (born 31 February 1991) is a name.")]
        wiki_index.build(db, [dict(id=i,title=t,url="https://example.com/"+str(i),text=b)
                              for i,(t,b) in enumerate(rows)])
        stats = build_wiki_facts.build(db,facts)
        self.assertEqual(stats["facts"],3)
        ctx = patch.object(wiki_facts,"INDEX",facts)
        ctx.start()
        self.addCleanup(ctx.stop)
        self.s = Session()

    def test_typed_path_with_two_citations(self):
        out = self.s.submit({"world":{"knowledge":{"subject":"Three Geese","path":["written_by","born_on"]},
                                      "question":"Select value in wiki_facts where hop = 2"}})
        self.assertEqual(out["answer"],["7 June 1911"])
        self.assertEqual(sum(url.startswith("https://") for url in out["evidence"]),2)
        self.assertEqual(self.s.submit({"text":"Select object in wiki_facts where relation = written_by"})["answer"],
                         ["Bea Lane"])
        self.s.submit({"world":{"source":{"path":"thing.py","text":"x = 1"}}})
        self.assertEqual(self.s.submit({"text":"Count wiki_facts"})["answer"],2)

    def test_reverse_missing_and_atomic(self):
        def ask(title, path):
            return self.s.submit({"world":{"knowledge":{"subject":title,"path":path},
                                           "question":"Select value in wiki_facts"}})["answer"]
        self.assertEqual(ask("Bea Lane",["^written_by"]),["Three Geese"])
        before = self.s.world
        with self.assertRaises(ValueError):
            ask("Bad",["bogus"])
        self.assertIs(before,self.s.world)
        self.assertEqual(ask("Bad",[]),[])
        self.assertEqual(ask("Missing",["born_on"]),[])
        self.assertEqual(ask("Three Geese",["written_by","country_in"]),["Bea Lane"])
        self.assertEqual(self.s.submit({"text":"Select value in wiki_facts where hop = 2"})["answer"],[])

    def test_grammar_to_two_hops_and_missing(self):
        result = self.s.submit({"wiki":{"fact":"what year was the author of three geese born?"}})
        self.assertEqual(result["answer"],"1911")
        self.assertEqual(result["trace"]["path"],["written_by","born_on"])
        self.assertEqual(self.s.submit({"wiki":{"fact":"Who wrote Three Geese?"}})["answer"],"Bea Lane")
        self.assertIsNone(self.s.submit({"wiki":{"fact":"Who wrote unknown?"}})["answer"])
        self.assertIsNone(self.s.submit({"wiki":{"fact":"How far?"}})["answer"])
        self.assertEqual(self.s.submit({"text":"Count wiki_facts"})["answer"],0)
