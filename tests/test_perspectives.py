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
            self.world(facts='I think you believe there are five crows.')
        self.assertIs(self.session.world,before)
