"""Independent checks of typed relationships and semantic search."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from relation_algebra import FLAG, NUMBER, TEXT, UNKNOWN, Program, Step, common, seq, shape
from relation_grammar import Grammar, trained
from relation_search import candidates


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


class GroundingTests(unittest.TestCase):
    def test_learn_without_labels(self):
        g = Grammar()
        g.teach([-1,2,-5],[1,2,5],['dax'])
        g.teach([[3,-1,4]],[6],['wug'])
        g.order('wug from dax',[-2,5,1],8)
        options = candidates('wug from dax',[seq(NUMBER)],NUMBER,g)
        self.assertEqual(options[0].program.run([-4,2]),6)
        self.assertEqual(options[0].program.labels,('input','map abs','sum'))
        with self.assertRaises(ValueError):
            g.teach([[1,2,3]],[3],['ambiguous'])

    def test_output_role_changes_the_grounded_program(self):
        values = ['zinc','tar','agate']
        for goal,expected in ((TEXT,'agate'),(NUMBER,5)):
            ranked = candidates('maximum length',[shape(values)],goal)
            self.assertEqual(ranked[0].program.run(values),expected)
            self.assertTrue(all(goal.accepts(c.types[-1]) for c in ranked))

    def test_transfer_order_to_different_operators(self):
        t = [seq(NUMBER)]
        a = candidates('minimum of magnitude',t,NUMBER)[0]
        b = candidates('minimum then magnitude',t,NUMBER)[0]
        self.assertEqual(a.program.run([-9,2,7]),2)
        self.assertEqual(b.program.run([-9,2,7]),9)

    def test_column_alignment_uses_goal_shape(self):
        for width in (2,4,7):
            columns = [['on','off','off'] for i in range(width)]
            columns[-1][1]='on'
            options = candidates('count equal readings',tuple(map(shape,columns)),NUMBER)
            self.assertEqual(options[0].program.run(*columns),2)
            self.assertGreater(options[0].support,options[1].support)
        self.assertEqual(trained().lessons,34)
