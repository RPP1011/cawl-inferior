import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from procedure_python import read,assemble


SOURCE=dict(path="core/sort.py",focus="ordered",
            text="def ordered(values, size=None):\n    values.sort()\n    return values\n")
SCRIPT="""from core.sort import ordered as run
xs = [3, 1, 2]
n = 1
ys = [4, 3, 2]
expected = [1]
assert run(xs, size=n) == expected
assert run(ys, size=2) == [2, 3]
assert run(xs, size=0) == []
assert run(xs) == [1, 2, 3]
"""


class PythonProcedureTests(unittest.TestCase):
    def test_assemble(self):
        s=Session()
        spec,ops=read(SCRIPT,SOURCE)
        s.submit({"world":{"source":SOURCE}})
        spec["steps"].reverse()
        plan=s.submit({"procedure":spec})
        self.assertEqual(plan["status"],"planned")
        cases=assemble(plan["answer"],ops)
        self.assertEqual(cases[0],dict(args=[[3,1,2]],kwargs={"size":1},expect=[1]))
        self.assertEqual(cases[2]["kwargs"],{"size":0})
        self.assertEqual(cases[3]["expect"],[1,2,3])

    def test_never_run_setup(self):
        s=Session()
        old=s.world
        for bad in ("import sys","xs = open('file')","assert run(xs) == [1]",
                    "for x in xs: print(x)","from other import ordered","x = 1\nx = 2",
                    "x=[]\nassert ordered(x,x)==[]"):
            with self.assertRaises(ValueError):
                s.submit({"reproduce":dict(source=SOURCE, script=bad+"\n"+SCRIPT)})
            self.assertIs(s.world,old)

    @unittest.skipUnless(os.environ.get("CAWL_DOCKER_TESTS"),"opt-in Docker integration")
    def test_check(self):
        s=Session()
        result=s.submit({"reproduce":dict(source=SOURCE,script=SCRIPT,
                                         issue="Preserve the original list. Return a copy.")})
        self.assertIn("values = values.copy()",result["answer"])
        self.assertIn("return values[:size]",result["answer"])
        self.assertEqual(s.submit({"text":"Count cases"})["answer"],4)
        self.assertEqual(s.submit({"text":"Count procedure_steps"})["answer"],9)
