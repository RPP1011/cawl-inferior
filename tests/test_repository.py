"""Offline repository behavior on an authored typo fixture."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from repository import propose
from solve import Session

FILES = {"pkg/delivery.py":"def shipping_cost(items):\n    return len(itmes)\n",
         "pkg/read.py":"def count(x):\n    return len(x)\n",
         "tests/test_delivery.py":"# shipping_cost"}
ISSUE = "In pkg/delivery.py replace `itmes` with `items` in shipping_cost."


class RepositoryTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_explicit_change_in_temporary_fixture(self):
        session = Session()
        patch, info = propose(session, ISSUE, FILES)
        self.assertEqual(info["route"], "identifier_edit")
        self.assertEqual(session.submit({"text":"Count sources where explicit = true"})["answer"], 1)
        with tempfile.TemporaryDirectory() as root:
            target = Path(root)/"pkg/delivery.py"
            target.parent.mkdir()
            target.write_text(FILES["pkg/delivery.py"])
            subprocess.run(["git","apply","-"], cwd=root, input=patch, text=True, check=True, timeout=5)
            self.assertEqual(target.read_text(), "def shipping_cost(items):\n    return len(items)\n")

    def test_no_guess_or_test_edit(self):
        patch, info = propose(Session(), "shipping_cost fails", FILES)
        self.assertEqual(patch, "")
        self.assertEqual(info["ranked"][0], "pkg/delivery.py")
        self.assertNotIn("tests/test_delivery.py", info["ranked"])
        for source in ["# itmes", "x = 'itmes'", "v = itmes + itmes", "v = 1"]:
            patch, _ = propose(Session(), ISSUE, {"pkg/delivery.py":source})
            self.assertFalse(patch)
        self.assertFalse(propose(Session(), ISSUE, {"../unsafe.py":"x = itmes\n"})[0])
