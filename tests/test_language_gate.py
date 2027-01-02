"""Behavioral contracts for interpreted turns and refusal to guess after binding."""
import ast
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from chat import Chat
from solve import Session
from rulelab.interpreter import Query, interpret
from rulelab.execution import Execution
from rulelab.planner import Planner

DATA = {'sensors':[dict(label='a',heat=4,pressure=2),
                   dict(label='b',heat=6,pressure=7),
                   dict(label='c',heat=8,pressure=1)]}
ASK = 'How many sensors have heat above 4 and pressure no less than 3?'
TOOL = {'type':'function','function':{'name':'search','parameters':{'type':'object',
        'properties':{'query':{'type':'string'}},'required':['query']}},
        'patterns':['How many {query}']}


class LanguageGate(unittest.TestCase):
    def setUp(self):
        self.s = Session()
        self.s.submit({'world':{'observe':DATA}})

    def test_only_execution_can_publish_language_answers(self):
        for message in [{'text':'Hi'}, {'text':'1 + 2'}, {'text':ASK}, {'understand':ASK},
                        {'question':ASK,'options':['1','3']}, {'text':ASK,'tools':[TOOL]},
                        {'compare':dict(left='x',right='y',relation='equivalence')}]:
            with self.subTest(message=message):
                steps = interpret(self.s.world,message)
                self.assertEqual([s.op for s in steps],['bind','resolve'])
                for fragment in [steps[:1],steps[1:],steps+(Query('inspect'),),(Query('chat','Hi'),)]:
                    with self.assertRaises(ValueError):
                        Execution(self.s).run(fragment)
                with patch.object(Planner,'interpret',side_effect=RuntimeError('stop')):
                    with self.assertRaisesRegex(RuntimeError,'stop'):
                        self.s.submit(message)
        with patch.object(Planner,'interpret',side_effect=RuntimeError('stop')):
            with self.assertRaises(RuntimeError):
                Chat().answer('Hi')
        self.assertFalse(self.s.chat.history)
        self.assertIsNone(self.s.tools.pending)

    def test_live_data_owns_the_answer_across_interfaces(self):
        with patch('ranker.rank',side_effect=AssertionError('rank bypass')), \
             patch('rulelab.unified.solve',side_effect=AssertionError('solver bypass')):
            for msg in [{'text':ASK},{'understand':ASK},{'world':{'question':ASK}},
                        {'text':ASK,'tools':[TOOL]}]:
                result = self.s.submit(msg)
                self.assertEqual(result['answer'],1)
                self.assertEqual([n['observed'] for n in result['graph']],[3,2,1,1])
                self.assertEqual(self.s.last_plan[-1]['route'],'records')
            self.assertEqual(self.s.chat.answer(ASK),(1,'world'))
            self.assertEqual(self.s.submit({'question':ASK,'options':['3','1']})['index'],1)
            self.assertEqual(self.s.submit({'text':ASK+'\nOptions:\n(A) 3\n(B) 1'})['answer'],'(B)')
            self.assertIsNone(self.s.tools.pending)

    def test_incomplete_or_ambiguous_readings_never_rank(self):
        for text in [ASK.replace('pressure','toxicity'),ASK.replace(' and ',' or '),
                     ASK+' and', 'Count sensors where heat > 2 and missing',
                     'How many sensors are above 4?', 'How many sensors are above 200?']:
            with self.subTest(text=text),patch('ranker.rank',side_effect=AssertionError):
                reply = self.s.submit({'question':text,'options':['0','1']})
                self.assertIsNone(reply['answer'])
                self.assertIn(reply['status'],['unknown','ambiguous'])
        self.assertEqual([r['answer'] for r in reply['interpretations']],[0,0])
        self.assertIsNone(self.s.submit({'question':ASK,'options':['1','one']})['answer'])
        self.assertIsNone(self.s.submit({'question':ASK,'options':['0','2']})['answer'])
        self.assertIsNone(self.s.submit({'text':'What is 9 / 0?\n(A) 0\n(B) 9'})['answer'])

    def test_text_observations_are_private_and_composable(self):
        before = self.s.world
        text = ('Stations: label, heat, pressure (bar)\nNorth, 7, 8\nWest, 4, 10\n'
                'How many stations have pressure above 7 bar and heat below 6?')
        result = self.s.submit({'text':text})
        self.assertEqual(result['answer'],1)
        self.assertEqual(result['program']['where'],[['pressure_bar','>',7],['heat','<',6]])
        self.assertIs(before,self.s.world)
        self.assertEqual(set(before.tables),{'sensors'})
        self.assertEqual(self.s.submit({'text':text.replace('above 7','above 10')})['answer'],0)

    def test_scope_and_extremum(self):
        text = ('Trains: name, speed\nOak, 50\nElm, 60\nAdd a train: Ash, 90\n'
                'Buses: name, speed\nK, 20\nQ, 40\nWhich is the fastest bus?')
        self.assertEqual(self.s.submit({'text':text})['answer'],'Q')
        train = text.replace('fastest bus','fastest train')
        self.assertEqual(self.s.submit({'text':train})['answer'],'Ash')
        self.assertIsNone(self.s.submit({'text':train.replace('Elm, 60','Elm, 90')})['answer'])

    def test_exclusion_and_projection_are_independent(self):
        template = ('There are two red mugs, five blue mugs and one red bowl. '
                    'If I remove all the {} things from the desk, how many mugs remain?')
        for color,expected in [('red',5),('blue',2)]:
            answer = self.s.submit({'text':template.format(color)})
            self.assertEqual(answer['answer'],expected)
            self.assertEqual(answer['program']['op'],'sum')
            self.assertEqual(len(answer['program']['where']),2)

    def test_pairs_use_the_public_route(self):
        with patch('concepts.relations.infer',side_effect=AssertionError('direct label')), \
             patch('rulelab.language.reading.semantic_memory') as memory:
            memory.return_value.align.return_value = [(0,0,1.),(1,1,1.)]
            msg = {'compare':dict(left='A bird flies.',right='No bird flies.',relation='entailment')}
            answer = self.s.submit(msg)
            self.assertEqual(answer['answer'],2)
            self.assertEqual(answer['evidence']['negation'],1)
            self.assertEqual(answer['derivation']['kind'],'flow')
            self.assertEqual(self.s.last_plan[-1]['route'],'pair')
        tree = ast.parse((ROOT/'tools/replay.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and n.module=='concepts.relations'
                             for n in ast.walk(tree)))
