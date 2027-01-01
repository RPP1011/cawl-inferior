"""Verify shared composition across execution, synthesis and example review."""
import itertools
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.discovery.problem import Problem
from rulelab.relational.algebra import FLAG, NUMBER, seq
from rulelab.binding import bind
from solve import Session


class SharedComposerTests(unittest.TestCase):
    def test_certified_reading_skips_python_search(self):
        with patch('rulelab.planner.Planner.discover',side_effect=AssertionError('duplicate search')):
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


class TreeContractTests(unittest.TestCase):
    def test_quantifiers_see_the_original_population(self):
        from rulelab.composition import apply, arguments, pipeline, item
        from rulelab.flow.expression import Flow
        xs, = arguments((seq(NUMBER),))
        predicate = apply(item(xs),'positive')
        for op,answer in [('all',False),('any',True)]:
            root = pipeline(xs,predicate=predicate,finish=op)
            self.assertEqual(root.describe(),op+'(map(arg1, positive(item)))')
            self.assertIs(Flow(root,(xs.type,)).run([-1,1]),answer)

    def test_typed_substitution_and_lazy_branches(self):
        from rulelab.composition import apply, arguments, primitive
        from rulelab.flow.expression import Expr, Flow
        xs,limit = arguments((seq(NUMBER),NUMBER))
        condition = Expr('<',(apply(xs,'sum'),limit))
        undefined = primitive('unavailable',(),'None',lambda:self.fail('Unselected branch ran'))
        branch = Expr('if',(condition,limit,undefined))
        self.assertEqual(Flow(branch,(xs.type,NUMBER)).run([1,2],4),4)
        with self.assertRaises(ValueError):
            condition.substitute(0,limit)
        reversed_values = apply(xs,'reverse')
        self.assertEqual(condition.substitute(0,reversed_values).describe(),
                         '<(sum(reverse(arg1)), arg2)')

    def test_two_search_sources_use_the_same_tree(self):
        from rulelab.python import parse_prompt
        from rulelab.flow.binder import compile_flow
        from rulelab.discovery.sequence import propose
        search = Problem(parse_prompt('''def metric(xs):
            """Sum the squares of positive values.
            metric([-1,2,3]) == 13
            metric([-3,0,4]) == 16
            """'''))
        propose(search)
        reference = compile_flow('Sum the squares of positive values.',(seq(NUMBER),),NUMBER)
        self.assertEqual(search.best_program.root.describe(),reference.root.describe())
        self.assertEqual(search.best_program.python('a'),reference.python('a'))

    def test_key_ranking_is_a_projection_and_preserves_ties(self):
        from rulelab.discovery.keys import Program
        from rulelab.relational.algebra import shape
        rows = [('b','aa'),('a','bb'),('c','z')]
        program = Program(('field1','length'),'ascending').bind(shape(rows))
        self.assertEqual(program.root.describe(),'by ascending(arg1, size(second(item)))')
        self.assertEqual(program.run(rows),[rows[2],rows[0],rows[1]])

    def test_python_parity_for_grouped_conditions(self):
        import json
        import math
        import subprocess
        from rulelab.flow.render import render
        notebook = Session().world.notebook
        program = ['import json']
        expected = []
        # Run only renderings of these local fixed test expressions.
        for action,goal,predicate,reference in [
                ('Count',NUMBER,'sum is less than',lambda x,n:sum(x)<n),
                ('Any',FLAG,'product is greater than',lambda x,n:math.prod(x)>n),
                ('All',FLAG,'mean is equal to',lambda x,n:sum(x)==len(x)*n)]:
            for layout,enumerate_rows in [('ordered',itertools.permutations),
                                          ('unordered',itertools.combinations),
                                          ('adjacent',lambda a,k:zip(a,a[1:]))]:
                prompt = f'{action} {layout} pairs whose {predicate} n.'
                reading = bind(notebook,prompt,(seq(NUMBER),NUMBER),goal,params=('xs','n'))
                flow, = [p.program for p in reading.alternatives() if not p.missing]
                program.append(render(flow,'python'))
                for xs,n in [([],0),([1],2),([-4,2,3],1),([3,3,3],3),([7,-2,4,9],6)]:
                    checks = (reference(row,n) for row in enumerate_rows(xs,2))
                    answer = {'Count':sum,'Any':any,'All':all}[action](checks)
                    self.assertEqual(flow.run(xs,n),answer)
                    expected.append(answer)
                    program.append(f'print(json.dumps(apply({xs!r},{n})))')
        out = subprocess.check_output([sys.executable,'-IBS','-'],input='\n'.join(program),
                                      text=True,timeout=10)
        self.assertEqual(list(map(json.loads,out.splitlines())),expected)
