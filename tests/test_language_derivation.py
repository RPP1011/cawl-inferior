"""Language answers have to survive replay from the original observations."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.composition import primitive, literal
from rulelab.language.derivation import Inputs
from rulelab.planner import Planner
from solve import Session


class Derivations(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def ask(self,text):
        return self.s.submit({'text':text})

    def test_no_choice_or_open_fallback(self):
        with patch('ranker.rank',side_effect=AssertionError), \
             patch('reason.predict',side_effect=AssertionError), \
             patch('rulelab.unified.solve',side_effect=AssertionError):
            for msg in [{'text':'Is this plausible?\n- Yes\n- No'},
                        {'text':'Which material is strongest?\n(A) silver\n(B) wood'},
                        {'question':'Which is best?', 'options':['a','b']},
                        {'text':'What is the date after the ceremony?'},
                        {'text':'What is a rainbow?'},{'text':'9/0'},
                        {'understand':'Which item did he mean?'}]:
                result = self.s.submit(msg)
                self.assertIsNone(result['answer'])
                self.assertNotIn('index',result)
            self.assertEqual(self.s.chat.answer('What is the capital of France?')[0],None)

    def test_replay_rejects_tampering_even_with_real_proof(self):
        q = 'What is 2 + 3?\n(A) 5\n(B) 6'
        for field in ['answer','index','observation','proof','type']:
            forged = self.ask(q)
            if field=='answer':
                forged['answer'] = '(B)'
            elif field=='index':
                forged['index'] = 1
            elif field=='observation':
                forged['derivation']['observations'][0]['value'] = 4
            elif field=='type':
                forged['index'] = False
            else:
                del forged['derivation']
            with patch.object(Planner,'resolve',return_value=forged),self.assertRaises(ValueError):
                self.ask(q)
        with patch.object(Planner,'resolve',return_value=self.ask(q)),self.assertRaises(ValueError):
            self.ask('Unknown query?')

    def test_forged_result_cannot_publish_staged_facts(self):
        before = self.s.world
        data = {'world':{'observe':{'jobs':[{'hours':4}]},'question':'How many jobs have hours above 2?'}}
        fake = dict(answer=99,derivation=dict(kind='records'))
        with patch.object(Planner,'resolve',return_value=fake),self.assertRaises(ValueError):
            self.s.submit(data)
        self.assertIs(self.s.world,before)
        self.assertNotIn('jobs',before.tables)
        self.assertEqual(self.s.submit(data)['answer'],1)

    def test_no_callback_or_constant_program(self):
        inputs = Inputs()
        n = inputs.observe('number',3)
        forbidden = primitive('guess',(n,),'1',lambda _:self.fail('Callback ran'),n.type)
        for root in [forbidden,literal(5),n]:
            with self.assertRaises(ValueError):
                inputs.finish(root).execute(self.s.world)

    def test_computations_use_flow_and_preserve_scope(self):
        self.s.submit({'world':{'observe':{'language_operands':[{'value':1000}]}}})
        for q,expected in [('2 + 3 * 4','14'),('False or not False','True'),
                           ('Alphabetical order: Rice, apple, Beans','apple Beans Rice'),
                           ('Return to start? Take 3 steps. Turn around. Take 3 steps.','Yes'),
                           ('Tess lies. Iris says Tess lies. Does Iris tell the truth?','Yes'),
                           ('Players: Jay gets gold, Mira gets silver. Jay and Mira trade. Mira gets','gold')]:
            result = self.ask(q)
            self.assertEqual(result['answer'],expected,q)
            proof = result['derivation']
            self.assertEqual(proof['kind'],'flow')
            self.assertNotIn('primitive',proof['expression'])
            self.assertTrue(proof['observations'])
        self.assertEqual(self.s.world.tables['language_operands'].rows,({'value':1000},))

    def test_order_requires_entailment_and_unique_reference(self):
        question = 'Arranged in a fixed order: Ada, Mo and Len. Ada is before Mo.'
        result = self.s.submit({'question':question,'options':['Len is first','Len is last']})
        self.assertIsNone(result['answer'])
        self.assertEqual(result['derivation']['result'],[False,False])
        items = 'I see a green cap, a red scarf and a blue cap. '
        self.assertIsNone(self.ask(items+'What color is the cap?')['answer'])
        self.assertEqual(self.ask(items+'Is the scarf red?')['answer'],'Yes')
        self.assertEqual(self.ask(items+'How many things are to the right of the scarf?')['answer'],'1')

    def test_counterfactual_and_plain_text_share_event_execution(self):
        story = ['Tess went to the park.', 'Tess moved to the library.']
        q = 'Where is Tess?'
        result = self.s.submit({'story':story,'question':q,'remove':[2]})
        self.assertEqual(result['original']['answer'],'library')
        self.assertEqual(result['changed']['answer'],'park')
        self.assertEqual(result['original'],self.ask(' '.join(story+[q])))
        self.assertEqual(result['original']['derivation']['kind'],'events')
        self.assertFalse(self.s.world.facts)
        self.assertIsNone(self.ask(story[0]+' Something mysterious happened. '+q)['answer'])
