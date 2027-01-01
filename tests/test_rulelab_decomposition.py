"""Test the shared operators on inputs independent of the benchmark prompts."""
import ast
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.composition import apply, arguments, bind_value, fold, item, literal
from rulelab.discovery.arguments import paired
from rulelab.discovery.numeric import prime_test
from rulelab.discovery.strings import mirrored_extension, shift
from rulelab.flow.expression import Expr, Flow
from rulelab.planner import Planner
from rulelab.python import function
from rulelab.relational.algebra import FLAG, NUMBER, TEXT, seq
from world_execution import Sandbox


def examples():
    # A sensor marks the last sample of each complete batch. The trailing
    # sample belongs to an unfinished batch. No parentheses are involved.
    types = (seq(NUMBER),seq(FLAG))
    events = Expr('segments',arguments(types))
    yield Flow(apply(events,'sum','map'),types), [[8,3,7,9,5],[False,True,True,False,False]], [11,7]
    yield Flow(events,types), [[4,7],[False,True,True]], [[4,7]]
    types = (TEXT,seq(FLAG))
    yield Flow(Expr('segments',arguments(types)),types), ['cider',[False,True,False,True]], ['ci','de']
    # Change both the update rule and the seed. The window has fixed width.
    types = (seq(NUMBER),NUMBER)
    start,n = arguments(types)
    window = Expr('item',declared=start.type)
    step = Expr('-',(apply(window,'last'),apply(window,'first')))
    roll = Flow(Expr('roll',(start,n,step)),types)
    yield roll, [[3,7],6], [3,7,4,-3,-7,-4]
    yield roll, [[3,7],1], [3]
    yield roll, [[3,7],0], []
    types = (seq(NUMBER),)
    xs, = arguments(types)
    condition = bind_value(item(xs),prime_test)
    yield Flow(apply(xs,condition,'keep'),types), [[-1,0,1,2,11,12,49,61]], [2,11,61]
    types = (seq(NUMBER),seq(NUMBER))
    yield Flow(paired(*arguments(types),'*'),types), [[3,6],[9,8,7]], [27,48]
    a, = arguments((TEXT,))
    yield Flow(shift(a,3),(TEXT,)), ['z-Z!'], 'c-Z!'
    yield Flow(mirrored_extension(a),(TEXT,)), ['raccoon'], 'raccoonooccar'
    yield Flow(mirrored_extension(a),(TEXT,)), [''], ''


class DecompositionTests(unittest.TestCase):
    def test_shared_operations(self):
        for plan,args,expected in examples():
            with self.subTest(tree=plan.root.describe(),args=args):
                history = []
                self.assertEqual(plan.run(*args,history=history),expected)
                self.assertFalse(any(x.primitive for x in plan.root.walk()))
                ast.parse(plan.python('abcd'),mode='eval')

    def test_fixed_operands_keep_their_original_order(self):
        types = (NUMBER,)*3
        tree = fold('*',arguments(types))
        self.assertEqual(Flow(tree,types).run(1e200,1e-200,1e-200),1e-200)
        self.assertEqual(tree.python('abc'),'((a * b) * c)')
        self.assertEqual(Flow(fold('-',arguments(types)),types).run(12,5,3),4)
        with self.assertRaises(ValueError):
            fold('+',())

    def test_invalid_bindings(self):
        xs,ys = arguments((seq(NUMBER),seq(TEXT)))
        with self.assertRaises(ValueError):
            Expr('contains',(xs,ys))
        with self.assertRaises(ValueError):
            Expr('segments',(xs,ys))
        with self.assertRaises(ValueError):
            Expr('roll',(xs,literal(5),item(xs)))
        with self.assertRaises(ValueError):
            bind_value(item(xs),lambda _:ys)
        with self.assertRaises(ValueError):
            Flow(bind_value(item(xs),prime_test),(xs.type,))
        with self.assertRaises(ValueError):
            apply(xs,prime_test(xs),'map')

    def test_interpreter_bounds(self):
        n, = arguments((NUMBER,))
        with self.assertRaises(ValueError):
            Flow(Expr('range',(literal(0),n)),(NUMBER,)).run(2049)
        with self.assertRaises(ValueError):
            Flow(Expr('**',(literal(2),n)),(NUMBER,)).run(129)
        for seed,n in [([],3),([1],-1),([1],1002)]:
            roll = next(plan for plan,_,_ in examples() if plan.root.op=='roll')
            with self.assertRaises(ValueError):
                roll.run(seed,n)

    def test_prompt_selects_a_composable_program(self):
        planner = Planner()
        planner.solve_text('''def spread(samples):
            """Compute the mean absolute deviation.
            spread([0, 4]) == 2
            spread([1, 3, 5, 7]) == 2
            """''')
        root = planner.selected.root
        self.assertEqual(root.describe(),'mean(map(center mean(arg1), abs(item)))')
        self.assertEqual(planner.selected.run([1,2,6]),2)
        self.assertEqual(Flow(apply(root.children[0],'high'),(seq(NUMBER),)).run([1,2,6]),3)

    @unittest.skipUnless(os.environ.get('CAWL_DOCKER_TESTS'),'opt-in Docker integration')
    def test_python_agrees_with_interpreter_on_new_inputs(self):
        with Sandbox() as box:
            for plan,args,expected in examples():
                params = list('abcd'[:len(args)])
                source = function('compute',params,params,plan.body())
                with self.subTest(source=source,args=args):
                    result = box.call(source,'compute',{'args':args})
                    self.assertEqual(result.get('value'),expected,result)
                    self.assertEqual(result['before'],result['after'])
