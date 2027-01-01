"""Verify shared composition across execution, synthesis and example review."""
import itertools
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from compositional_code import Search
from relations.algebra import FLAG, NUMBER, seq
from rulelab.binding import bind
from solve import Session


class SharedComposerTests(unittest.TestCase):
    def test_certified_reading_skips_python_search(self):
        with patch.object(Search,'generate',side_effect=AssertionError('duplicate search')):
            r = Session().submit({'text':'''def metric(xs):
                """Sum the squares of positive values.
                metric([-1,2,3]) == 13
                """'''})
        self.assertEqual(r['source'],'code')
        self.assertEqual(r['trace']['rulelab']['expression'],
                         'sum(map(filter(arg1, positive(item)), square(item)))')

    def test_argument_is_a_bound_operand_in_every_layout(self):
        s = Session()
        r = s.submit({'text':'''def metric(xs, n):
            """Count pairs whose sum is less than n.
            metric([1,4,2,7], 6) == 2
            """'''})
        self.assertEqual(r['source'],'code')
        trace = r['trace']
        self.assertEqual([t['predictions'] for t in trace['interpretations']],['2','4','1'])
        self.assertEqual(trace['requirements']['binding'],'')
        self.assertIn('<(sum(item), arg2)',trace['rulelab']['expression'])
        self.assertTrue(any(row['role']=='check' for row in s.world.tables['synthesis_obligations'].rows))
        self.assertIn('sum(x) < b',r['answer'])
        self.assertIn('combinations(a, 2)',r['answer'])

    def test_shared_operand_and_selection_keep_original_rows(self):
        s = Session()
        q = 'Select adjacent pairs whose sum is less than 6.'
        r = s.submit({'world':{'observe':{'xs':[{'x':v} for v in [1,4,2,7]]},
                               'relation':{'from':'xs','fields':['x'],'intent':q,
                                           'goal':'sequence','render':'python'}}})
        self.assertEqual(r['answer'],[(1,4)])
        self.assertIn('sum(x) < 6',r['python'])
        self.assertEqual([x['kept'] for x in r['states']],[True,False,False])
        self.assertIn('<(sum(item), 6)',r['rulelab']['expression'])

    def test_group_condition_transfers_to_other_operands(self):
        notebook = Session().world.notebook
        for op,question,reference in [
                (FLAG,'Any unordered triples whose product is greater than cap?',
                 lambda xs,n:any(a*b*c>n for a,b,c in itertools.combinations(xs,3))),
                (NUMBER,'Count ordered pairs whose sum is equal to cap.',
                 lambda xs,n:sum(a+b==n for a,b in itertools.permutations(xs,2)))]:
            reading = bind(notebook,question,(NUMBER,seq(NUMBER)),op,params=('cap','xs'))
            flow, = [c.program for c in reading.alternatives() if not c.missing]
            for n,xs in [(2,[]),(3,[1,2,3]),(7,[3,4,-2,5])]:
                self.assertEqual(flow.run(n,xs),reference(xs,n))
            self.assertIn('item), arg1)',flow.root.describe())

    def test_assertion_marker_is_outside_the_instruction(self):
        text = '"""Count unordered pairs whose sum is less than four.\nassert demo([1,2,5]) == 1\n"""'
        result = Session().submit({'text':text})
        self.assertEqual(result['source'],'code')
        self.assertNotIn('assert',result['trace']['encoding']['instruction'])

    def test_no_implicit_threshold_or_partial_clause(self):
        for tail in ('missing','-3','1.5','n plus 1'):
            reading = bind(Session().world.notebook,'Count unordered pairs whose sum is less than '+tail,
                           (seq(NUMBER),NUMBER),NUMBER,params=('xs','n'))
            self.assertFalse(any(not c.missing for c in reading.alternatives()))
