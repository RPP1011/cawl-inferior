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
