"""Independent checks of typed relationships and semantic search."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from relation_algebra import FLAG, NUMBER, TEXT, UNKNOWN, Program, Step, common, seq, shape


class AlgebraTests(unittest.TestCase):
    def test_shapes_and_unknowns(self):
        self.assertEqual(common([shape([]),shape([3])]),seq(NUMBER))
        self.assertTrue(seq(TEXT).accepts(seq(UNKNOWN)))
        self.assertFalse(seq(FLAG).accepts(seq(NUMBER)))
        self.assertEqual(Step('last','map').infer(shape([('v',2)])),seq(NUMBER))
        self.assertIsNone(Step('sum').infer(seq(TEXT)))
        self.assertIsNone(Step('third','map').infer(shape([(1,2)])))

    def test_relations_do_not_depend_on_width(self):
        same = Program('align',(Step('agree','map'),Step('all')),prepare='classes')
        a = ['d','v','v','w']
        self.assertTrue(same.run(a,[0,1,1,3],['p','q','q','r'],[7,9,9,2]))
        self.assertFalse(same.run(a,[1,2,3,2]))
        self.assertEqual(a,['d','v','v','w'])

    def test_projected_value_versus_record(self):
        steps = (Step('size','map'),Step('low'))
        xs = ['silver','ivy','birch']
        self.assertEqual(Program('input',steps).run(xs),3)
        self.assertEqual(Program('input',steps,by_key=True).run(xs),'ivy')
        self.assertEqual(Program('input',(Step('groups'),)).run([2,4,4]),{2:1,4:2})

    def test_non_numeric_product_rejected(self):
        with self.assertRaises(ValueError):
            Program('input',(Step('product'),)).run([500000, 'z'])
