"""Exercise the exact filesystem implementation used inside Docker."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.terminal_io import dispatch


@unittest.skipUnless(os.name == "posix", "Requires directory descriptors")
class FileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)

    def call(self, name, **args):
        return dispatch(self.fd, name, args)

    def test_create_read_and_refuse_overwrite(self):
        path = "/app/test.txt"
        self.assertEqual(self.call("create_file", path=path, content="é"), {"bytes": 2})
        self.assertEqual(self.call("list_files", path="/app"), {"test.txt": 2})
        with self.assertRaises(FileExistsError):
            self.call("create_file", path=path, content="changed")
        self.assertEqual(self.call("read_files", paths=[path]), {path: "é"})

    def test_restrict_paths_and_links(self):
        (self.root/"data").mkdir()
        (self.root/"link").symlink_to(self.root/"data")
        for path in ["../file", "data/../file", "/elsewhere/file", "link/file", ".private"]:
            with self.subTest(path=path), self.assertRaises((OSError, ValueError)):
                self.call("create_file", path=path, content="no")
        self.assertEqual(self.call("list_files", path="."), {"data": None})
        with self.assertRaises((OSError, ValueError)):
            self.call("list_files", path="link")

    def test_budget_limits(self):
        (self.root/"big").write_bytes(b"x"*(512*1024+1))
        with self.assertRaises(ValueError):
            self.call("read_files", paths=["big"])
        with self.assertRaises(ValueError):
            self.call("create_file", path="out", content="x"*32769)
        with self.assertRaises(ValueError):
            self.call("run_command", command="pwd")
        self.assertFalse((self.root/"out").exists())
