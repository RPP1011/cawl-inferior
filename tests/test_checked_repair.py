import itertools
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from array_world import broadcast, expand, reshape_expression


class ArrayWorld(unittest.TestCase):
    def test_broadcast(self):
        self.assertEqual(broadcast((0,4),(1,4)),(0,4))
        self.assertEqual(broadcast((),()),())
        self.assertIsNone(broadcast((3,5,8),(3,1)))
        for a,b in itertools.product(range(4),repeat=2):
            self.assertEqual(broadcast([a],[b]),(b,) if a==1 else (a,) if b in (a,1) else None)
        self.assertEqual(expand((4,3),4,"leading"),(1,1,4,3))
        self.assertEqual(expand((4,3),4,"trailing"),(4,3,1,1))
        self.assertNotIn("3",reshape_expression("small","large","trailing"))

    def test_world_query_and_validation(self):
        s=Session()
        pairs=[dict(left=[3,5],right=[3,1]),dict(left=[3,5,8],right=[3,1])]
        s.submit({"world":{"broadcasts":pairs,"collection":"broadcasts"}})
        self.assertEqual(s.submit({"text":"Select result from broadcasts where compatible = true"})["answer"],["[3,5]"])
        state=s.world
        for bad in [[-1],[True],[1]*17,"()"]:
            with self.assertRaises(ValueError):
                s.submit({"world":{"broadcasts":[dict(left=bad,right=[])]}})
            self.assertIs(s.world,state)


def repair(code,issue,session=None):
    return (session or Session()).submit({"repair":{"files":{"signals.py":code},
           "issue":issue,"causal":True,"discover":True}})


class Decisions(unittest.TestCase):
    def test_unverified_legacy_is_only_a_hypothesis(self):
        code="def wrap(data, width=None):\n    return width or 40\n"
        issue="wrap mishandles width set to 0. Only None should be missing."
        s=Session()
        r=repair(code,issue,s)
        self.assertFalse(r["answer"])
        self.assertEqual(r["trace"]["legacy_candidates"],1)
        self.assertEqual(s.submit({"text":"Select status from repair_hypotheses"})["answer"],["unlinked_scope"])
        self.assertNotIn("repairs",s.world.tables)
        r=repair(code,issue+"\nassert wrap('s',0)==0\nassert wrap('s',None)==40",s)
        self.assertIn("width is not None",r["answer"])
        self.assertEqual(s.submit({"text":"Select status from repair_checks"})["answer"],["fixed","preserved"])
        self.assertFalse(repair(code,issue+"\nassert wrap('s',0)==0")["answer"])
        self.assertFalse(repair(code,issue+"\nassert wrap('s',0)==0\nassert wrap('s',None)==1")["answer"])

    def test_independent_cues_do_not_block_better_proposal(self):
        code=("def normalize(q, limit=None):\n    return limit or 25\n"
              "def lookup(table, item):\n    return table[item]\n")
        issue=("normalize limit set to 0 or None.\nobj = {'a':5}\nkey = 'b'\n"
               "actual = lookup(obj, key)\nassert actual is None\nassert lookup(obj,'a')==5")
        r=repair(code,issue)
        self.assertIn("table.get(item)",r["answer"])
        self.assertEqual([x["status"] for x in r["trace"]["decision"]["repair_hypotheses"]],
                         ["unlinked_scope","supported"])

    def test_method_with_local_examples(self):
        code="class Fence:\n    def accept(self,x,y):\n        return x > y\n"
        issue="f=Fence()\na=8\nout=f.accept(a,8)\nassert out\nassert not f.accept(3,4)"
        self.assertIn("x >= y",repair(code,issue)["answer"])
        self.assertFalse(repair(code.replace("x > y","x > y and self.ok"),issue)["answer"])
        self.assertFalse(repair(code,issue.replace("a=8","a=danger()"))["answer"])
        self.assertFalse(repair(code,issue.replace("out=","```\n```\nout="))["answer"])

    def test_conflicting_sources_and_truncation(self):
        code="def clip(x,y):\n    return x > y\n"
        issue="assert clip(2,2)\nassert not clip(2,3)"
        self.assertFalse(repair(code,(issue+"\n")*40)["answer"])
        files={"left.py":code,"right.py":code}
        r=Session().submit({"repair":{"files":files,"issue":issue,"causal":True}})
        self.assertEqual(r["trace"]["route"],"ambiguous")
        self.assertFalse(r["answer"])


class Arrays(unittest.TestCase):
    code="def stretch(samples, gain):\n    return gain[:, None] + samples\n"
    issue="""a = np.ones((7, 4))
b = np.ones((7, 4, 6, 9))
g = np.ones(7)
stretch(a,g) # works
stretch(b,g) # fails
Traceback (most recent call last):
  File "/tmp/signals.py", line 145, in stretch
    return gain[:, None] + samples
ValueError: operands could not be broadcast together with shapes (7,1) (7,4,6,9)"""

    def test_relocate_and_preserve(self):
        s=Session()
        r=repair(self.code,self.issue,s)
        self.assertIn("gain.reshape(gain.shape + (1,) * (samples.ndim - gain.ndim))",r["answer"])
        self.assertEqual(s.submit({"text":"Select line from array_operations"})["answer"],[2])
        self.assertEqual(s.submit({"text":"Select reported_line from repair_frames"})["answer"],[145])
        self.assertEqual(s.submit({"text":"Count repair_checks"})["answer"],4)
        self.assertEqual(s.submit({"text":"Count repair_links"})["answer"],6)
        s.submit({"world":{"source":{"path":"other.py","text":"z = 9"}}})
        self.assertNotIn("repair_checks",s.world.tables)
        self.assertNotIn("array_operations",s.world.tables)

    def test_reshape_and_keyword(self):
        code=self.code.replace("gain[:, None]","gain.reshape(-1, 1)")
        issue=self.issue.replace("gain[:, None]","gain.reshape(-1, 1)").replace(",g)",",gain=g)")
        self.assertEqual(repair(code,issue)["trace"]["route"],"align_axes")

    def test_bad_evidence(self):
        for old,new in [("works",""),("fails",""),("stretch(b","other(b"),
                        ("(7,1)","(8,1)"),("in stretch","in other"),("signals.py","elsewhere.py"),
                        ("7, 4, 6, 9","7, 3, 4, 9"),("gain[:, None]","noise"),
                        ("stretch(a,g)","stretch(a, np.ones(2))"),("7, 4)","9, 4)"),
                        ("stretch(b,g)","stretch(b,g,True)")]:
            with self.subTest(old=old,new=new):
                self.assertFalse(repair(self.code,self.issue.replace(old,new))["answer"])
        duplicate=self.code.replace("    return", "    if True:\n        return gain[:, None] + samples\n    return")
        self.assertFalse(repair(duplicate,self.issue)["answer"])

    def test_unexpanded_matrix(self):
        code="def scale(data, matrix):\n    return data / matrix\n"
        report="""mat = np.ones((3, 6))
x = np.zeros((3, 6))
y = np.zeros((3, 6, 2, 4))
scale(x, mat) # passes
scale(y, mat) # fails
File /tmp/signals.py:2, in scale(data, matrix)
---> 2     return data / matrix
ValueError: could not broadcast shapes (3,6,2,4) (3,6)"""
        result=repair(code,report)
        self.assertIn("matrix.reshape(matrix.shape + (1,) * (data.ndim - matrix.ndim))",result["answer"])
        self.assertFalse(repair(code,report.replace("3,6,2,4","3,6,3,6").replace("3, 6, 2, 4","3, 6, 3, 6"))["answer"])
