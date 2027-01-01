"""Whole-series measurements and elementwise tests have different operands."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from flow_render import render
from relation_algebra import NUMBER, FLAG, seq
from relation_flow import compile_flow
from solve import Session


def check(text,*params):
    args = (seq(NUMBER),NUMBER) if params else (seq(NUMBER),)
    return compile_flow(text,args,FLAG,params)


class AggregateTests(unittest.TestCase):
    def test_argument_can_have_a_description(self):
        flow = check('Is the total less than or equal to the maximum capacity cap?', 'entries','cap')
        states = []
        self.assertTrue(flow.run([4,1,2],7,history=states))
        self.assertFalse(flow.run([4,1,2],6))
        self.assertEqual((states[0]['left'],states[0]['right']),('7','7'))
        self.assertEqual(flow.python('ab'),'(sum(a) <= b)')
        self.assertIn('apply(a, b)',render(flow,'python'))

    def test_computed_rhs_and_combination(self):
        flow = check('Maximum greater than mean and minimum less than three')
        self.assertTrue(flow.run([1,2,5]))
        self.assertFalse(flow.run([1,1,1]))
        self.assertFalse(flow.run([4,6]))
        self.assertIn('statistics.mean(a)',render(flow,'python'))
        self.assertIn('apply(a):',render(flow,'python'))
        self.assertEqual(len(list(flow.alternatives())),2)
        f = check('Minimum less than 2 or maximum greater than 8')
        self.assertTrue(f.run([1,3]))
        self.assertTrue(f.run([2,9]))
        self.assertFalse(f.run([2,8]))

    def test_scope_and_unsupported_operators(self):
        for phrase in ('total less than -4','sum less than 1.5','mean greater than 2 and unknown',
                       'sum of negative values greater than 3', 'sum greater than 3 and maximum less than 7 or minimum less than 2'):
            with self.subTest(phrase=phrase):
                self.assertIsNone(check(phrase))
        for phrase in ('sum greater than twice 2','sum greater than n plus 1',
                       'sum greater than minimum of n','sum greater than 9','sum greater than -n'):
            self.assertIsNone(check(phrase,'xs','n'))
        flow = check('Are any readings greater than n?', 'xs','n')
        self.assertFalse(flow.run([2,3],4))
        self.assertTrue(check('Is the sum greater than n?', 'xs','n').run([2,3],4))

    def test_table_trace_shows_both_sides(self):
        record = Session().submit({'world':{'observe':{'gauges':[{'v':x} for x in [2,3,7]]},
            'relation':{'from':'gauges','fields':['v'],'goal':'flag','render':'python',
                        'intent':'Is the mean greater than the minimum?'}}})
        self.assertIs(record['answer'],True)
        self.assertIn('statistics.mean(a) > min(a)',record['python'])
        self.assertIn('evidence',record['obligations'][0])
