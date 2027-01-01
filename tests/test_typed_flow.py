"""Contrast execution orders on the same inputs, without benchmark prompts."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from flow_expression import Expr, Flow
from flow_render import render
from relation_algebra import FLAG, NUMBER, TEXT, seq
from relation_flow import argument, compile_flow, learn_order, vocabulary
from solve import Session


def plan(text,target=NUMBER):
    return compile_flow(text,(seq(NUMBER),),target)


class TypedFlowTests(unittest.TestCase):
    def test_invalid_compositions_fail_before_execution(self):
        scalar = argument(1,NUMBER)
        series = argument(0,seq(NUMBER))
        for op,args in [('sum',(scalar,)),('>',(series,scalar)),('filter',(series,scalar)),
                        ('map',(series,Expr('item',declared=TEXT))),('all',(series,)),
                        ('running_sum',(argument(0,seq(TEXT)),)),('square',(scalar,scalar))]:
            with self.subTest(op=op),self.assertRaises(ValueError):
                Expr(op,args)
        with self.assertRaises(ValueError):
            Flow(Expr('item',declared=NUMBER),(seq(NUMBER),))
        with self.assertRaises(ValueError):
            Flow(scalar,(seq(NUMBER),))
        self.assertIsNone(plan('Mean of the square of the sum'))
        self.assertIsNone(plan('Sum positive numbers, then sum'))
        self.assertIsNone(plan('Square cube of values',seq(NUMBER)))
        self.assertIsNone(plan('Sum of squares',seq(NUMBER)))
        self.assertIsNone(plan('square then '*17+'sum'))

    def test_learned_attachment_and_explicit_order(self):
        g = deepcopy(vocabulary())
        # Remove just the implicit type links. Keep the lexical connectors.
        for key in list(g.links):
            if isinstance(key[0],tuple):
                del g.links[key]
        with patch('relation_flow.vocabulary',return_value=g):
            self.assertIsNone(plan('Total cubes'))
            self.assertEqual(plan('Total of cubes').run([2,3]),35)
            learn_order(g,[['mean','square',[1,3],4]])
            self.assertEqual(plan('Total cubes').run([2,3]),125)
            self.assertEqual(plan('Total of cubes').run([2,3]),35)
        with self.assertRaises(ValueError):
            learn_order(g,[['mean','square',[1,1],1]])

    def test_dangling_links_and_incomplete_operands(self):
        for text in ('Running maximum of the rolling spread',
                     'Running product then cumulative displacement',
                     'Running average followed by'):
            with self.subTest(text=text):
                self.assertIsNone(plan(text,seq(NUMBER)))
        self.assertEqual(plan('Running average of the rolling maximum',seq(NUMBER)).run([4,2]),[4,4])
        nested = plan('Running average of the running mean',seq(NUMBER))
        self.assertEqual(nested.run([2,6,10]),[2,3,4])
        self.assertEqual(plan('Running total of readings',seq(NUMBER)).run([4,2]),[4,6])

    def test_repeated_application_and_omission(self):
        f = plan('Square of the sum of the squares of positive values')
        self.assertEqual(f.root.describe(),'square(sum(map(filter(arg1, positive(item)), square(item))))')
        self.assertEqual(f.run([-1,2,3]),169)
        self.assertEqual({label:r.run([-1,2,3]) for label,r in f.alternatives()},
                         {'test positive':196,'map square':25,'apply square':13})
        self.assertEqual(plan('Sum of squares then square').run([2,3]),169)
        self.assertEqual(plan('Cube after total').run([2,3]),125)
        self.assertEqual(plan('Mean of positive values followed by square').run([-3,1,3]),4)

    def test_two_computed_operands_and_runtime_trace(self):
        f = plan('Sum of squares of negative values is greater than the sum of positive values',FLAG)
        history = []
        self.assertTrue(f.run([2,-3,1,4],history=history))
        self.assertEqual((history[0]['left'],history[0]['right']),('9','7'))
        self.assertFalse(f.run([-1,1]))
        self.assertEqual(f.root.type,FLAG)
        self.assertEqual(f.obligations()[-2]['operand_types'],'number, number')

    def test_obligation_records_are_shared_and_queryable(self):
        s = Session()
        r = s.submit({'world':{'observe':{'readings':[{'v':v} for v in [-1,2,3]]},
            'relation':{'from':'readings','fields':['v'],'goal':'number',
                        'intent':'Square of the sum of the squares of positive values'}}})
        self.assertEqual(r['answer'],169)
        reply = s.submit({'text':'''def metric(xs):
    """Return the square of the sum of the squares of positive values.
    metric([-1,2,3]) == 169
    metric([-3,0,1]) == 1
    """'''})
        self.assertEqual(reply['trace']['review']['obligations'],r['obligations'])
        self.assertEqual(s.submit({'text':'Select expression from synthesis_obligations where role = apply'})['answer'],
                         ['square(sum(map(filter(arg1, positive(item)), square(item))))'])

    def test_nested_scans_and_filtered_history(self):
        xs = [2,-3,1,4]
        history = []
        f = plan('Running sum of positive values',seq(NUMBER))
        self.assertEqual(f.run(xs,history=history),[2,3,7])
        self.assertEqual([(s['kept'],s['after']) for s in history],
                         [(True,'2'),(False,'None'),(True,'3'),(True,'7')])
        self.assertEqual(plan('Running sum then positive',seq(NUMBER)).run(xs),[2,4])
        self.assertEqual(plan('Running total then running maximum',seq(NUMBER)).run(xs),[2,2,2,4])
        self.assertEqual(plan('Last two running totals',seq(NUMBER)).run(xs),[0,4])
        self.assertEqual(plan('Running total of the last two values',seq(NUMBER)).run(xs),[1,5])
        self.assertEqual(plan('First two even numbers',seq(NUMBER)).run(xs),[2,4])
        self.assertEqual(plan('Square of population variance').run([2,4,6,8]),25)
        with self.assertRaises(ValueError):
            f.run([True,1])
        with self.assertRaises(ValueError):
            plan('Sum of squares').run([2**600])

    def compare_renderings(self,language):
        # All programs here are rendered from the fixed, local test prompts below.
        cases = [
            ('Sum of squares',NUMBER), ('Square of the sum',NUMBER),
            ('Sum of squares is greater than the square of the sum',FLAG),
            ('Running maximum of running sums',seq(NUMBER)),
            ('Running sum of the first two squares',seq(NUMBER)),
            ('Running sum then positive',seq(NUMBER)),
            ('Sum of squares of positive values then cube',NUMBER),
            ('Any running total negative',FLAG),
            ('All positive even values',FLAG),
            ('Count even values',NUMBER),
        ]
        if language=='python':
            cases.extend([('Running average of squares',seq(NUMBER)),
                          ('Running average of the running mean',seq(NUMBER))])
        expected,code = [],[]
        for text,goal in cases:
            f = plan(text,goal)
            if language=='javascript':
                code.append('(() => {')
            code.append(render(f,language))
            for xs in ([],[0],[1,-3,2],[2,-3,1,4],[2,2,4]):
                expected.append(f.run(xs))
                code.append(('print(json.dumps(apply('+repr(xs)+')))' if language=='python' else
                             'console.log(JSON.stringify(apply('+repr(xs)+')));'))
            if language=='javascript':
                code.append('})();')
        if language=='python':
            code.insert(0,'import json')
            cmd = [sys.executable,'-IBS','-']
        else:
            cmd = ['node','-']
        out = subprocess.check_output(cmd,input='\n'.join(code),text=True,timeout=10)
        self.assertEqual(list(map(json.loads,out.splitlines())),expected)

    def test_python_parity(self):
        self.compare_renderings('python')

    @unittest.skipUnless(shutil.which('node'),'Node.js unavailable')
    def test_javascript_parity(self):
        self.compare_renderings('javascript')
