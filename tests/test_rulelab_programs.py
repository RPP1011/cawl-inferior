"""End-to-end contracts for the planner after retiring the Python entry points."""
import ast
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1]/'src'
sys.path.insert(0,str(SRC))
from chat import Chat
from file_workflow import transform
from rulelab.composition import apply
from rulelab.flow.expression import Flow
from rulelab.flow.render import render
from rulelab.planner import Planner, synth
from solve import Session


ROTATE = '''def rotate(text):
    """Encode letters by shifting forward by 2.
    rotate("abc") == "cde"
    rotate("az") == "cb"
    """'''
CONFLICT = '''def factorial(n):
    """Write a Python factorial function.
    factorial(5) == 120
    factorial(5) == 115
    """'''
SCATTER = '''def arrange(samples):
    """Sort every third value starting at index 1.
    arrange([7,8,6,5,2,4,1,3]) == [7,2,6,5,3,4,1,8]
    arrange([]) == []
    """'''


class RuleLabProgramTests(unittest.TestCase):
    def test_no_legacy_planner_or_imports(self):
        retired = {'compositional_code','synthesis','flow','relations','operator_policy',
                   'key_programs','world_construction'}
        for name in retired:
            self.assertFalse((SRC/name).exists() or (SRC/(name+'.py')).exists(),name)
        for path in SRC.rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node,ast.ImportFrom) and not node.level and node.module:
                    self.assertNotIn(node.module.split('.')[0],retired,path)
                if isinstance(node,ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split('.')[0],retired,path)

    def test_all_entry_points_replay_the_same_rule_after_discovery(self):
        selected = []
        original = Planner.synthesize
        def observe(planner,request):
            answer = original(planner,request)
            selected.append(planner.selected)
            return answer
        with patch.object(Planner,'synthesize',observe):
            answer = synth(ROTATE)
            reply = Session().submit({'text':ROTATE})
            self.assertEqual(Chat().answer(ROTATE),(answer,'code'))
            self.assertEqual(reply['answer'],answer)
            self.assertEqual(transform(ROTATE,{},'py'),answer+'\n')
        self.assertEqual(len(selected),4)
        for program in selected:
            self.assertIsInstance(program,Flow)
            self.assertEqual(program.root.describe(),reply['trace']['rulelab']['expression'])
            # A loop that kept its final offset would shift by thirteen.
            self.assertEqual(program.run('xyz'),'zab')

    def test_conflict_cannot_fall_back_to_an_example(self):
        with patch('rulelab.examples.example',side_effect=AssertionError('bypassed evidence')):
            self.assertIsNone(synth(CONFLICT))
            self.assertEqual(Session().submit({'text':CONFLICT})['source'],'clarify-code')
            self.assertEqual(Chat().answer(CONFLICT)[1],'clarify-code')
            with self.assertRaises(ValueError):
                transform(CONFLICT,{},'py')

    def test_statement_program_contains_reusable_operands(self):
        planner = Planner()
        source = planner.solve_text(SCATTER)
        root = planner.selected.root
        self.assertIn('ascending(primitive stride 1::3(arg1))',root.describe())
        self.assertEqual(planner.selected.run([4,7,2,6,0]),[4,0,2,6,7])
        self.assertIn('out[1::3] = sorted(a[1::3])',source)
        ast.parse(render(planner.selected,'python'))
        with self.assertRaises(ValueError):
            apply(root,'size')

    def test_quoted_names_and_slots_are_data(self):
        planner = Planner()
        source = planner.solve_text('''def substitute(s):
            """Replace "a" with "@0".
            substitute("ab") == "@0b"
            substitute("aaa") == "@0@0@0"
            """''')
        self.assertIn("a.replace('a', '@0')",source)
        self.assertEqual(planner.selected.body(['text']),"return text.replace('a', '@0')")
        self.assertEqual(planner.selected.run('cat'),'c@0t')

    def test_no_examples_means_unverified_even_when_the_grammar_binds(self):
        s = Session()
        reply = s.submit({'text':'''def score(entries: list[int]) -> int:
            """Sum the squares of positive values."""'''})
        self.assertEqual(reply['trace']['rulelab']['expression'],
                         'sum(map(filter(arg1, positive(item)), square(item)))')
        self.assertEqual(reply['trace']['exact'],0)
        self.assertEqual(reply['trace']['chosen']['status'],'unverified')
        self.assertEqual(s.submit({'text':'Select status from synthesis_plans'})['answer'],
                         ['unverified'])

    def test_example_without_a_function_header_uses_the_same_algebra(self):
        planner = Planner()
        task = 'Write a Python function to sort unique even numbers'
        source = planner.python_help(task,raw=True)
        self.assertEqual(source,transform(task,{},'py').rstrip())
        self.assertEqual(planner.selected.root.describe(),
                         'ascending(unique(filter(arg1, even(item))))')
        self.assertEqual(planner.selected.run([4,1,2,1,4]),[2,4])

    def test_ambiguous_failure_clears_the_previous_program(self):
        planner = Planner()
        self.assertIsNotNone(planner.solve_text(ROTATE))
        self.assertIsNone(planner.solve_text(CONFLICT))
        self.assertIsNone(planner.selected)
        self.assertIsNone(planner.solve_text('no signature'))
        self.assertIsNone(planner.trace)
