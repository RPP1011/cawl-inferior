from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from library_index import index
from solve import Session


class LibraryTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        info=root/"sample-1.5.dist-info"
        info.mkdir()
        (info/"METADATA").write_text("Name: sample-dist\nVersion: 1.5\nRequires-Dist: util>=2\n")
        (info/"RECORD").write_text("sample/__init__.py,,\nsample/api.py,,\nsample/bad.py,,\n")
        pkg=root/"sample"
        pkg.mkdir()
        (pkg/"__init__.py").write_text("from .api import load as read, A\n"
                                      "from .api import cycle\nraise RuntimeError('do not execute')\n")
        (pkg/"api.py").write_text("def load(path: str, *, limit=1):\n    'Load records.'\n    pass\n"
                                  "class A:\n    def run(self): pass\n"
                                  "from . import cycle\n"
                                  "def conflict(): pass\ndef conflict(x): pass\n")
        (pkg/"bad.py").write_text("invalid !")
        path=root/"index.db"
        db=sqlite3.connect(path)
        index(db,root)
        self.assertEqual(db.execute("SELECT count(*) FROM skipped").fetchone()[0],1)
        db.close()
        swap=patch("world_library.INDEX",path)
        swap.start()
        self.addCleanup(swap.stop)
        self.session=Session()

    def test_import_and_provenance(self):
        text="import sample as s\nfrom sample import read as fetch\ns.read(name)\nfetch(name)\n"
        r=self.session.submit({"world":{"source":{"path":"a.py","text":text},"library":{},
                                         "collection":"api_calls"}})
        self.assertEqual([row["definition"] for row in r["rows"]],["sample.api.load"]*2)
        self.assertIn("/source/a.py#L3",r["proof"][0])
        self.assertIn("/libraries/sample-dist/sample/api.py#L1",r["proof"][0])
        self.assertEqual(self.session.submit({"text":"Select version in libraries"})["answer"],["1.5"])
        self.assertEqual(self.session.submit({"text":"Select spec in dependencies"})["answer"],["util>=2"])
        self.session.submit({"world":{"source":{"path":"b.py","text":"x=2"}}})
        self.assertNotIn("api_calls",self.session.world.tables)

    def test_collision_cycle_and_lookup(self):
        names=["sample.read","sample.A.run","sample.cycle","sample.api.conflict","sample.missing"]
        r=self.session.submit({"world":{"library":{"lookup":names},"collection":"apis"}})
        self.assertEqual([row["status"] for row in r["rows"]],
                         ["resolved","resolved","cycle_or_depth","ambiguous","unknown"])
        self.assertEqual(r["rows"][0]["signature"],"(path: str, *, limit=1)")
        self.assertEqual(r["rows"][0]["summary"],"Load records.")

    def test_shadow_and_missing_catalog(self):
        src={"path":"a.py","text":"import sample as s\ndef f(s): return s.read(name)"}
        r=self.session.submit({"world":{"library":{},"source":src,"collection":"api_calls"}})
        self.assertFalse(r["rows"])
        state=self.session.world
        with patch("world_library.INDEX",Path("/missing/no-index.db")):
            with self.assertRaises(ValueError):
                self.session.submit({"world":{"library":{"packages":["sample"]}}})
        self.assertIs(state,self.session.world)

    def test_api_as_constraint(self):
        for api,want in [("sample.read",["Review"]),("sample.fake",None)]:
            self.session.submit({"world":{"library":{"lookup":[api]}}})
            probe=dict(program={"from":"apis","op":"count","where":[["status","=","resolved"]]},equals=1)
            job=dict(steps=["Review when present. Add reviewed."],checks={"present":probe},goal=["reviewed"])
            self.assertEqual(self.session.submit({"procedure":job})["answer"],want)
