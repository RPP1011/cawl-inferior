import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"tools")]
from wiki_index import build, passages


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
