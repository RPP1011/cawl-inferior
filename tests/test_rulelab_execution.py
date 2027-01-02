"""The interpreter returns operations, and only their execution can publish a revision."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.execution import Execution
from rulelab.interpreter import Mutation, Query, describe, interpret
from solve import Session


LESSON = [['dax','square'],['zup','sum'],['dax kel zup','sum square'],['zup kel dax','square sum']]
VALUES = {'signals':[{'v':v} for v in [2,4,6]]}
REQUEST = {'from':'signals','fields':['v'],'intent':'Dax kel average','goal':'number'}
QUESTION = '''def score(entries):
    """Dax kel average.
    score([2,4,6]) == 16
    score([3,1]) == 4
    """'''


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def test_interpret_is_read_only_and_later_query_reads_staged_data(self):
        request = {'world':dict(observe=VALUES,relation=REQUEST)}
        original = self.s.world
        self.s.submit({'teach':LESSON})
        before = self.s.world
        self.assertIsNone(original.notebook.g)
        with patch('shared_world.observe',side_effect=AssertionError('early write')):
            steps = interpret(before,request)
        self.assertEqual(steps,(Mutation('observe',{'observe':VALUES}),Query('relation',REQUEST)))
        self.assertNotIn('signals',before.tables)
        answer = Execution(self.s).run(steps)
        self.assertEqual(self.s.last_plan,describe(steps))
        self.assertEqual(answer['answer'],16)
        self.assertEqual(self.s.world.revision,before.revision+1)
        self.assertNotIn('signals',before.tables)

    def test_failed_query_rolls_back_the_prior_mutation(self):
        before = self.s.world
        with self.assertRaises(ValueError):
            self.s.submit({'world':dict(observe=VALUES,relation=dict(REQUEST,goal='bad'))})
        self.assertIs(self.s.world,before)
        self.assertNotIn('signals',before.tables)
        with self.assertRaises(ValueError):
            self.s.submit({'teach':LESSON,'run':123})
        self.assertIsNone(self.s.notebook.g)

    def test_program_and_rewrite_share_the_same_query(self):
        question = 'Sum v from signals'
        self.assertEqual([s.op for s in interpret(self.s.world,{'text':question})],['bind','resolve'])
        self.s.submit({'world':{'observe':VALUES}})
        self.s.submit({'teach':[['zal',question]]})
        steps = interpret(self.s.world,{'text':question})
        self.assertEqual([s.op for s in steps],['program','remember'])
        learned = interpret(self.s.world,{'world':{'run':'zal'}})
        self.assertEqual(learned[0].args[0],steps[0].args[0])
        answer = Execution(self.s).run(learned)
        self.assertEqual(answer['grammar']['answer'],question)
        self.assertEqual(answer['answer'],12)
        self.assertEqual(self.s.world.last['program'],answer['program'])

    def test_query_cannot_publish_synthesis_without_the_record_step(self):
        self.s.submit({'teach':LESSON})
        table = self.s.submit({'world':dict(observe=VALUES,relation=REQUEST)})
        before = self.s.world
        steps = interpret(before,{'text':QUESTION})
        self.assertEqual([s.op for s in steps],['synthesize','record_synthesis'])
        with self.assertRaises(ValueError):
            Execution(self.s).run(steps[:1])
        self.assertIs(self.s.world,before)
        self.assertEqual(self.s.chat.history,[])
        reply = self.s.submit({'text':QUESTION})
        self.assertEqual(reply['trace']['rulelab'],table['rulelab'])
        self.assertNotIn('synthesis_obligations',before.tables)
        self.assertEqual(self.s.submit({'text':'Select expression from synthesis_obligations'})['answer'][-1],
                         'square(mean(arg1))')

    def test_explicit_rule_blocks_coincidental_shortcut(self):
        self.s.submit({'teach':LESSON})
        # Summation fits both examples. The session's instruction fails the first.
        with patch('rulelab.planner.Planner.discover',side_effect=AssertionError('bypassed lesson')):
            reply = self.s.submit({'text':QUESTION.replace('== 16','== 12')})
        self.assertEqual(reply['source'],'clarify-code')
        self.assertEqual(reply['trace']['review']['checks'],'01')
        self.assertEqual(reply['trace']['conflict'],dict(failed_examples=[0],fallback=False))
        self.assertNotIn('chosen',reply['trace'])
        self.assertEqual(self.s.submit({'text':QUESTION})['source'],'code')

    def test_inferred_reading_can_be_revised(self):
        reply = self.s.submit({'text':'''def clean(xs):
            """Remove odd numbers.
            clean([2,1,6,4]) == [2,6,4]
            clean([3,6,5]) == [6]
            """'''})
        self.assertEqual(reply['source'],'code')
        self.assertEqual(reply['trace']['rulelab']['taught'],[])
        self.assertEqual(reply['trace']['conflict'],dict(failed_examples=[0,1],fallback=True))
        self.assertIn('x % 2 == 0',reply['answer'])

    def test_temporary_context_never_commits(self):
        before = self.s.world
        reply = self.s.submit({'context':dict(teach=LESSON,observe=VALUES),
                               'world':{'relation':REQUEST}})
        self.assertEqual(reply['answer'],16)
        self.assertEqual([s['op'] for s in self.s.last_plan],['notebook','observe','relation'])
        self.assertIs(self.s.world,before)
        self.assertIsNone(self.s.notebook.g)
        self.assertNotIn('signals',before.tables)
