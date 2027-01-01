import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from world_execution import Sandbox, validate


class ExecutionTests(unittest.TestCase):
    def test_reject(self):
        for stmt in ("import os", "print('no')", "import sys", "a = 1", "from math import *"):
            with self.assertRaises(ValueError):
                validate(stmt+"\ndef f(): pass", "f")
        for expression in ("open('file')", "x.__class__", "__import__('os')", "exec('pass')"):
            with self.assertRaises(ValueError):
                validate("def f(x): return "+expression, "f")

    def test_no_fallback(self):
        with patch("world_execution.subprocess.Popen", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(ValueError, "Docker"):
                with Sandbox():
                    self.fail("No local execution allowed")

    @unittest.skipUnless(os.environ.get("CAWL_DOCKER_TESTS"), "opt-in Docker integration")
    def test_identity_isolation_timeout(self):
        with Sandbox() as box:
            case = {"args":[[3,1,2]]}
            first = box.call("def f(x):\n x.sort()\n return x", "f", case)
            self.assertEqual(first["aliases"], ["x"])
            self.assertEqual(first["before"], {"x":[3,1,2]})
            self.assertEqual(first["after"], {"x":[1,2,3]})
            self.assertEqual([e[0] for e in first["events"]], ["bind","mutate","return"])
            self.assertEqual(box.call("def f(x):\n while True: pass", "f", case)["error"], "Timeout")
            other = box.call("def f(x): return x[:]", "f", case)
            self.assertEqual(other["value"], [3,1,2])
            self.assertEqual(other["aliases"], [])
            self.assertEqual(box.call("def f(x): return x[5]", "f", case)["error"], "IndexError")
            for i in range(2):
                self.assertEqual(box.call("def f(x=[]):\n x.append(1)\n return x", "f",
                                          {"args":[]})["value"], [1])

