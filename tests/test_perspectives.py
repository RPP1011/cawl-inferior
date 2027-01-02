"""Evidence belonging to an observer or believer stays in its own scope."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from rulelab.language.perspective import Scope, scope


class Perspectives(unittest.TestCase):
    def setUp(self):
        self.session = Session()

    def world(self,**data):
        return self.session.submit({'world':data})

    def ask(self,text):
        return self.session.submit({'text':text})

    def test_grammar_binds_subject_predicate_and_outer_belief(self):
        self.assertEqual(scope('you observe'.split()),(Scope('observes','listener'),[]))
        self.assertEqual(scope('does ava think i see'.split()),
                         (Scope('observes','speaker','ava'),[]))
        self.assertEqual(scope('can theo see'.split()),(Scope('observes','theo'),[]))
        self.assertEqual(scope('there are'.split()),(Scope('exists'),[]))

    def test_world_view_and_evidence(self):
        result = self.world(facts='I see three stones and you see two stones. '
                            'I believe there are six stones. There are five stones.',
                            collection='perspectives')
        rows = result['rows']
        self.assertEqual([r['qty'] for r in rows],[3,2,6,5])
        self.assertEqual([r['agent'] for r in rows],['speaker','listener','',''])
        self.assertEqual([r['believer'] for r in rows],['','','speaker',''])
        self.assertEqual(result['proof'][-1],('/facts/2',))
        self.assertEqual(self.ask('Select qty from perspectives where agent = listener')['answer'],[2])
        self.world(facts='Ava thinks the key is in the garage. The key is in the attic.')
        self.assertEqual(len(self.world(collection='perspectives')['rows']),5)
        self.assertEqual(self.world(question='Where is the key?')['answer'],'attic')
        self.assertEqual(self.world(inspect=True)['state']['location'],{'key':'attic'})
        self.assertNotIn('perspectives',self.world(clear=True,inspect=True)['collections'])

    def test_invalid_scope_rolls_back(self):
        self.world(facts='You see four crows.')
        before = self.session.world
        with self.assertRaises(ValueError):
            self.world(facts='I think you believe there are.')
        self.assertIs(self.session.world,before)

    def test_nested_scope_is_preserved_in_world_and_program(self):
        result = self.world(facts='I think you believe there are five crows. '
                            'You think I believe there are two crows. There are ten crows.',
                            collection='perspectives')
        self.assertEqual([r['believer'] for r in result['rows']],
                         ['speaker > listener','listener > speaker',''])
        for fragment,n in [('do I think you believe there are',5),
                           ('do you believe I think there are',2),('are there',10),
                           ('do I believe there are',None),('do you believe there are',None)]:
            q = 'How many crows '+fragment+'?'
            self.assertEqual(self.ask(q)['answer'],n)
            self.assertEqual(self.world(question=q)['answer'],n)
        answer = self.ask('How many crows do I think you believe there are?')
        self.assertIn(['believer','=','speaker > listener'],answer['program']['where'])
        self.assertEqual(answer['perspective']['selected'],[0])

    def test_nested_locations_stay_out_of_direct_state(self):
        self.world(facts='I believe you think the vase is in the shed. '
                         'You think the vase is in the office. The vase is in the hall.')
        self.assertEqual(self.ask('Where do I think you believe the vase is?')['answer'],'shed')
        self.assertEqual(self.ask('Where do you believe the vase is?')['answer'],'office')
        self.assertEqual(self.ask('Where is the vase?')['answer'],'hall')
        self.assertEqual(self.world(inspect=True)['state']['location'],{'vase':'hall'})

    def test_role_does_not_depend_on_mention_order(self):
        for facts in ['I see three apples. You see two apples.',
                      'You see two apples and I see three apples.']:
            for who,actor,n in [('I','speaker',3),('you','listener',2)]:
                r = self.ask(facts+' How many apples do '+who+' see?')
                self.assertEqual(r['answer'],n)
                self.assertIn(['agent','=',actor],r['program']['where'])
                self.assertEqual(r['derivation']['kind'],'records')
            r = self.session.submit({'question':facts+' How many apples are there?',
                                     'options':['3','5']})
            self.assertIsNone(r['answer'])
            self.assertNotIn('index',r)
            self.assertEqual(r['observed_union']['lower'],3)
            self.assertEqual(r['observed_union']['upper'],5)
        self.assertFalse(self.session.world.reports)

    def test_direct_claim_and_mental_state_are_independent(self):
        self.world(facts='I see two apples. You see four apples. I think you see six apples. '
                         'You believe there are eight apples. There are ten apples.')
        for scope,n in [('do I see',2),('do you see',4),('do I believe you see',6),
                        ('do you think there are',8),('are there',10)]:
            question = 'How many apples '+scope+'?'
            self.assertEqual(self.world(question=question)['answer'],n)
            self.assertEqual(self.ask(question)['answer'],n)
        self.assertIsNone(self.ask('How many apples does Rowan see?')['answer'])
        self.assertIsNone(self.ask('How many apples do you believe I see?')['answer'])

    def test_claims_are_not_facts_or_summed_snapshots(self):
        for text in ['Paz believes there are two suits. How many suits are there?',
                     'I see three apples. How many apples are there?',
                     'Milo sees one chair. Milo sees two chairs. How many chairs does Milo see?',
                     'I see two lamps. You see two lamps. How many lamps are there?',
                     'You see three mugs. How many blue mugs do you see?',
                     'I see a red horse. You see a blue horse. What color is the horse?']:
            self.assertIsNone(self.ask(text)['answer'],text)

    def test_locations_use_the_existing_event_world(self):
        facts = ('Ava thinks the key is in the drawer. Bo thinks the key is in the locker. '
                 'The key is in the garden.')
        for q,expected in [('Where does Ava think the key is?','drawer'),
                           ('Where does Bo believe the key is?','locker'),('Where is the key?','garden')]:
            r = self.ask(facts+' '+q)
            self.assertEqual(r['answer'],expected)
            self.assertEqual(r['derivation']['kind'],'events')
        self.world(facts=facts)
        self.assertEqual(self.ask('Where does Ava believe the key is?')['answer'],'drawer')
        self.assertEqual(self.ask('Where is the key?')['answer'],'garden')
        self.assertIsNone(self.ask('Where does Ren think the key is?')['answer'])

    def test_session_grammar_supplies_both_roles_and_operations(self):
        q = 'I spot six badges. You spot three badges. Dax badges do you spot?'
        self.assertIsNone(self.ask(q)['answer'])
        examples = [['spot','see'],['dax','size']]
        self.assertEqual(self.session.submit({'context':{'teach':examples},'text':q})['answer'],3)
        self.assertIsNone(self.ask(q)['answer'])
        self.assertTrue(self.session.submit({'teach':examples})['accepted'])
        self.assertEqual(self.ask(q.replace('do you','do I'))['answer'],6)
        self.assertEqual(self.ask(q)['answer'],3)

    def test_existing_world_queries_and_transfers_keep_their_semantics(self):
        baseline = self.ask('Mary has 5 apples. She buys 2 more apples. How many apples does Mary have?')
        self.assertEqual(baseline['answer'],'7')
        self.world(facts='Mary has a key. Mary is in the garden. You see two green mugs.',
                   observe={'boxes':[{'width':2},{'width':6}]})
        self.assertEqual(self.ask('Where is the key?')['answer'],'garden')
        self.assertEqual(self.ask('Is Mary in the garden?')['answer'],'yes')
        self.assertEqual(self.ask('How many boxes have width above 4?')['answer'],1)
        self.assertEqual(self.ask('How many green mugs do you see?')['answer'],2)

    def test_positions_apply_to_the_requested_observer(self):
        facts = 'I see a red pen and a blue hat. You see a blue hat and a red pen. '
        for who,n in [('I','1'),('you','0')]:
            r = self.ask(facts+'How many things do '+who+' see to the left of the hat?')
            self.assertEqual(r['answer'],n)
            self.assertEqual(r['derivation']['kind'],'flow')

    def test_unrelated_reports_from_one_observer_do_not_compete(self):
        self.world(facts='You see five books. You see seven pens.')
        self.assertEqual(self.ask('How many pens do you see?')['answer'],7)
        self.assertEqual(self.ask('How many books do you see?')['answer'],5)
        self.assertIsNone(self.ask('How many rulers do you see?')['answer'])
        self.world(facts='You see nine pens.')
        self.assertEqual(self.ask('How many pens do you see?')['status'],'ambiguous')
