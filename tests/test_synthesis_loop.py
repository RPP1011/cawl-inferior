"""Repeated application of one verification step with a changing state."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from rulelab.discovery.loop import consequences


class RecurrentTests(unittest.TestCase):
    def test_another_pass_resolves_new_pairs_without_a_vote(self):
        prompt = '''def f(xs):
            """Is any running total negative?
            f([1,-2]) == True
            """'''
        s = Session()
        once = s.submit(dict(text=prompt,passes=1))
        full = s.submit(dict(text=prompt,passes=8))
        a,b = [r['trace']['loop'] for r in (once,full)]
        self.assertEqual(once['answer'],full['answer'])
        self.assertEqual(a['rounds'],b['rounds'][:1])
        self.assertEqual(a['stop'],'budget')
        self.assertEqual(b['stop'],'fixed point')
        self.assertLess(b['unresolved'],a['unresolved'])
        self.assertEqual(a['live'],b['live'])
        self.assertTrue(all(not v['labeled'] for v in b['rounds']))
        self.assertEqual(len({r['inputs'] for r in b['rounds']}),len(b['rounds']))
        self.assertEqual(s.submit({'world':{'collection':'synthesis_rounds'}})['rows'],b['rounds'])
        s.submit(dict(text=prompt))
        self.assertNotIn('synthesis_rounds',s.world.tables)

    def test_contract_parentage_and_inconsistent_labels(self):
        self.assertEqual(consequences([(([1,2],),[1,3])],'prefix'),
                         [(([1],),[1],'0'),(([],),[],'0')])
        self.assertIsNone(consequences([(([1,2],),1),(([2,1],),2)],'permutation'))
        prompt = '''def f(xs):
            """Return the maximum or sum.
            f([1,1,-1]) == 1
            """'''
        s=Session()
        r=s.submit(dict(text=prompt,passes=4,invariant='additive'))
        loop=r['trace']['loop']
        row=loop['rounds'][0]
        self.assertEqual((row['expected'],row['parents']),('2','0,0'))
        self.assertLess(row['remaining'],row['before'])
        self.assertIn('sum(a)',r['answer'])
        self.assertTrue(any(v['rejected'] for v in loop['votes']))
        self.assertFalse(any(v['rejected'] for v in loop['votes'] if v['step']>1))
        for budget in (-1,9,True,2.5):
            with self.assertRaises(ValueError):
                s.submit(dict(text=prompt,passes=budget))

    def test_no_supported_candidate(self):
        prompt = '''def f(xs):
            """Return the product.
            f([1,2,3]) == 6
            """'''
        r=Session().submit(dict(text=prompt,passes=3,invariant='additive'))
        self.assertEqual(r['source'],'clarify-code')
        self.assertEqual(r['trace']['loop']['stop'],'no survivor')
        self.assertNotIn('chosen',r['trace'])

    def test_beam_is_a_reversible_working_set(self):
        prompt = '''def f(xs):
            """Is any running total negative?
            f([1,-2]) == True
            """'''
        s = Session()
        wide = s.submit(dict(text=prompt,passes=8))
        narrow = s.submit(dict(text=prompt,passes=8,beam=3))
        self.assertEqual(narrow['answer'],wide['answer'])
        loop = narrow['trace']['loop']
        self.assertEqual(loop['live'],wide['trace']['loop']['live'])
        self.assertEqual(len(loop['active']),3)
        rows = s.submit({'world':{'collection':'synthesis_hypotheses'}})['rows']
        self.assertTrue(any(r['status']=='omission' for r in rows))
        self.assertTrue(all(r['live'] for r in rows))
        for invalid in (0,-1,17,False):
            with self.assertRaises(ValueError):
                s.submit(dict(text=prompt,passes=8,beam=invalid))

    def test_all_parked_candidates_still_receive_contract_checks(self):
        prompt = '''def f(xs):
            """Return the maximum or sum.
            f([1,1,-1]) == 1
            """'''
        a,b = [Session().submit(dict(text=prompt,passes=4,beam=k,invariant='additive'))
               for k in (1,None)]
        self.assertEqual(a['trace']['loop']['live'],b['trace']['loop']['live'])
        self.assertEqual(a['answer'],b['answer'])
        self.assertTrue(any(v['rejected'] and v['candidate']>0 for v in a['trace']['loop']['votes']))
