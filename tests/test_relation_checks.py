"""Whole-series measurements and elementwise tests have different operands."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.flow.render import render
from rulelab.relational.algebra import NUMBER, FLAG, seq
from rulelab.flow.binder import compile_flow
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
        comparison, = [r for r in record['obligations'] if r['role']=='check']
        self.assertTrue(comparison['evidence'])
        self.assertEqual(comparison['expression'],'>(mean(arg1), low(arg1))')
        self.assertEqual(comparison['operand_types'],'number, number')
        self.assertEqual(comparison['result_type'],'flag')


class InvarianceTests(unittest.TestCase):
    def test_operation_is_selected_from_observations(self):
        from rulelab.flow.binder import OPS_FLOW
        from rulelab.relational.grammar import Grammar
        g = Grammar()
        self.assertEqual(g.teach([[2,7,2],[3,5],[4,4],[5,2,2]], [True,False,True,False],
                                 ['vorsa'],operators=OPS_FLOW),'unchanged by reverse')
        self.assertEqual(g.teach([[3,5],[3,3],[4,1],[1,4,2]],[True,True,False,False],
                                 ['zula'],operators=OPS_FLOW),'unchanged by ascending')

    def test_text_table_without_labeled_outputs(self):
        result = Session().submit({'world':{'observe':{'labels':[{'v':x} for x in ['x','z','x']]},
            'relation':{'from':'labels','fields':['v'],'goal':'flag','render':'python',
                        'intent':'Is the sequence a palindrome and is its length less than four?'}}})
        self.assertTrue(result['answer'])
        self.assertEqual(result['states'][0]['left'],result['states'][0]['right'])
        self.assertEqual(result['states'][1]['left'],'3')
        self.assertIn('len(a) < 4',result['python'])

    def test_independent_obligations(self):
        f = check('Is the average greater than the lower bound limit and the sequence nondecreasing?',
                  'data','limit')
        self.assertTrue(f.run([2,4,6],3))
        self.assertFalse(f.run([4,2,6],3))
        self.assertFalse(f.run([2,4,6],4))
        self.assertEqual(len(list(f.alternatives())),2)
        self.assertFalse(check('Is the list nonincreasing?').run([2,4,6]))
        self.assertTrue(check('Is it the same forwards and backwards?').run([5,2,5]))
        self.assertIsNone(check('Is the list palindromic or nonincreasing and nondecreasing?'))
        self.assertIsNone(check('Is the sequence not palindromic?'))
        self.assertIsNone(check('Is the length greater than twice k?', 'data','k'))

    def test_parameter_name_and_order_do_not_matter(self):
        text = '''def accept(readings, floor_limit):
    """Is the minimum greater than floor_limit and the series a palindrome?
    accept([7,8,7],6) == True
    accept([7,8,9],6) == False
    accept([3,4,3],5) == False
    """'''
        r = Session().submit({'text':text})
        self.assertEqual(r['trace']['review']['checks'],'111')
        self.assertIn('min(a) > b',r['answer'])
        self.assertIn('[::-1]',r['answer'])
