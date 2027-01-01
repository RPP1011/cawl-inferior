"""Lexical coverage is observable independently of a program's correctness."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session


class VocabularyTests(unittest.TestCase):
    def test_context_and_expression_cues_are_local(self):
        from world_vocabulary import inspect
        world = Session().world
        text = 'Python strings and tuples. Assert glim. Glim flint.'
        self.assertEqual(inspect(world,text)['unknown'],['glim','flint'])
        observed = inspect(world,text,path=[dict(cue='glim')])
        self.assertEqual(observed['cue_only'],['glim'])
        self.assertEqual(observed['unknown'],['flint'])
        self.assertEqual(inspect(world,text)['unknown'],['glim','flint'])

    def test_unknown_frequency_and_session_teaching(self):
        s=Session()
        request = dict(world={'vocabulary':'Sum the QUORP values with quorp.'})
        self.assertEqual(s.submit(request)['answer'],['quorp'])
        rows = s.submit({'world':{'collection':'word_coverage'}})['rows']
        self.assertEqual(next(r for r in rows if r['word']=='quorp')['count'],2)
        s.submit({'teach_operator':{'phrase':'quorp','items':[[2,7,1],[9,3,5]],'expected':[7,3]}})
        self.assertEqual(s.submit(request)['answer'],[])
        self.assertEqual(Session().submit(request)['answer'],['quorp'])
        self.assertEqual(s.submit(dict(request,reset=True))['answer'],['quorp'])

    def test_binding_and_unused_meaning(self):
        s=Session()
        reply = s.submit({'text':'''def analyze(sparks):
            """Sum the positive florps from sparks.
            analyze([1,-2,3]) == 4
            """'''})
        self.assertEqual(reply['trace']['encoding']['unknown'],['florps'])
        self.assertEqual(s.submit({'text':'Select word from synthesis_words where status = matched'})['answer'],
                         ['sum','positive'])
        self.assertEqual(s.submit({'text':'Select word from synthesis_words where status = parameter'})['answer'],
                         ['sparks'])
        other = s.submit({'text':'''def second(xs,n):
            """Is the maximum greater than n and the sum plim?
            second([1,3],5) == False
            """'''})
        e = other['trace']['encoding']
        self.assertIn('maximum',e['unbound'])
        self.assertIn('plim',e['unknown'])
        self.assertNotIn('florps',e['unknown'])
        self.assertFalse(s.world.tables['synthesis_obligations'].rows)

    def test_finite_and_reserved(self):
        s=Session()
        self.assertTrue(s.submit({'world':{'vocabulary':'glim '*170}})['truncated'])
        for bad in (42,'','x'*3001):
            with self.assertRaises(ValueError):
                s.submit({'world':{'vocabulary':bad}})
        for k in ('word_coverage','synthesis_words','synthesis_derivation','synthesis_construction'):
            with self.assertRaises(ValueError):
                s.submit({'world':{'observe':{k:[{'word':'glim'}]}}})
