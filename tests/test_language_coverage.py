"""Generalization controls for new Flow readings, independent of the archived data."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from rulelab.language.ordering import precedence


class Coverage(unittest.TestCase):
    def check(self,question,expected,options=()):
        for choices in ([list(options),list(reversed(options))] if options else [None]):
            request = dict(question=question,options=choices) if choices else dict(text=question)
            reply = Session().submit(request)
            self.assertEqual(reply['answer'],expected,request)
            if expected is None:
                self.assertNotIn('index',reply)
            else:
                self.assertEqual(reply['derivation']['kind'],'flow')
                self.assertTrue(reply['derivation']['observations'])

    def test_precedence(self):
        classes = dict(mow='cut',rake='gather',bag='pack')
        self.assertEqual(precedence(classes,['mow rake','rake bag']),['cut','gather','pack'])
        for rows in [['mow rake'],['mow rake bag','bag mow']]:
            with self.assertRaises(ValueError):
                precedence(classes,rows)
        q = 'Which has correct modifier order?'
        self.check(q,'little ancient brass bell',['brass ancient little bell','little ancient brass bell'])
        self.check(q,None,['small huge desk','huge small desk'])
        self.check(q,None,['new large desk','large new chair'])
        self.check(q,None,['glorp small chair','small glorp chair'])
