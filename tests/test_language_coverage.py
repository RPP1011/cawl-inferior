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

    def test_paths(self):
        for path,answer in [('M0 0 L 2 0 L2 1 L0 1 Z','rectangle'),
                            ('M0,1 L1,0 L0,-3 L-1,0 z','kite'),
                            ('M0 0 L2 0 L2 2 L1 1 L0 2 Z','pentagon'),
                            ('M0 0 L4 0 A4 4 0 0 1 0 4 L0 0','sector'),
                            ('M0 0 L0 7','line'),
                            ('M0 0 L0 7 L4 3',None),
                            ('M0 0 L1 1 L1 0 L0 1 Z',None),
                            ('M0 0 L1 1 M2 2 L0 0',None),
                            ('M0 0 L2 2 L4 4 Z',None)]:
            self.check(f'What shape is <path d="{path}"/>?',answer)

    def test_calendar(self):
        self.check('Yesterday was March 1, 2024. What was the date two days ago?', '02/29/2024')
        self.check('Tomorrow is 2028-01-01. What is the date today in YYYY-MM-DD?', '2027-12-31')
        self.check('It is 1/31/2001 today. What is the date one week later in DD/MM/YYYY?',
                   '07/02/2001',['01/02/2001','07/02/2001'])
        self.check('Today is 2/29/1900. What is the date tomorrow?',None)
        self.check('Today is 1/1/2000. Today is 1/1/2002. What is the date today?',None)
        self.check('Today is 3/1/2000. What is the date one year ago?',None)

    def test_countermodels(self):
        for body,target in [
                ('Every dancer is a swimmer. Every swimmer is a singer. Thus, every dancer is a singer.','valid'),
                ('Every dancer is a swimmer. Hence, every swimmer is a dancer.','invalid'),
                ('No baker is a cook. Pip is a cook. Therefore, Pip is not a baker.','valid'),
                ('Being a cat is sufficient for being furry. Tiz is furry. Tiz is a cat.','invalid'),
                ('No poet is a farmer. Some farmer is a reader. No poet is a reader.',None),
                ('Ada is a singer. Quinn is a singer.',None)]:
            self.check(f'"{body}" Is the argument valid or invalid?',target)

    def test_ambiguous_material(self):
        q = 'Which is in adjective order?'
        self.check(q,'white italian silver ring',['white italian silver ring','italian white silver ring'])
        self.check(q,None,['silver italian ring','italian silver ring'])

    def test_pronoun_domains(self):
        q = 'Which person does the pronoun refer to? Sentence: '
        choices = ['the sailor','the artist','Ambiguous']
        self.check(q+'The sailor and the artist compared her sketches.','Ambiguous',choices)
        self.check(q+'The sailor helped the artist and lent him a brush.','the artist',choices)
        self.check(q+'The artist helped the sailor and lent him a brush.','the sailor',choices)
        self.check(q+'The artist mentioned the sailor because she was late.',None,choices)
        self.check(q+'The artist and the sailor compared her sketches.',None,['a pilot','Ambiguous'])

    def test_alignment(self):
        q = 'What changed? Source: Hanna met Nina in Bremen. Revision: '
        options = ['Names','Numbers','Punctuation']
        self.check(q+'Hanna met Lina in Bremen.', 'Names',options)
        self.check(q+'Hanna met Nina in Bremen!',None,options)
        self.check('Source: We counted 27. Target: We counted 21.','Numbers',options)
        self.check('Source: Ágata and Carmen. Target: Agata and Carmen.',None,options)

    def test_lexical_alternatives(self):
        from reason import dictionary_available
        if not dictionary_available():
            self.skipTest('Optional dictionary unavailable')
        q = 'Which is a lexical edit of "summer street"?'
        self.check(q,'summer stream',['summer stream','summer streets','summer strxet'])
        self.check(q,None,['summer stream','summer road'])

    def test_domain_evidence(self):
        from unittest.mock import patch
        def article(name):
            return [(name,'Ava Finn is a tennis player.','Reference')] if name=='Ava Finn' else []
        def senses(phrase):
            if phrase in ('serve','dunk'):
                domain = 'tennis' if phrase=='serve' else 'basketball'
                return [(phrase,'noun','17',1,'a move in '+domain)]
            return []
        with patch('reason.lookup',article),patch('reason.senses',senses):
            self.check('Is this plausible? "Ava Finn made a serve."', 'Yes')
            self.check('Is this plausible? "Ava Finn made a dunk."', 'No')
            self.check('Is this plausible? "Una Jay made a dunk."', None)
            self.check('Is this plausible? "Ava Finn made a snerk."', None)

    def test_comparison_requires_complete_coverage(self):
        from unittest.mock import patch
        docs = {'Leaf':'a book about winter birds', 'Sky':'a book about birds',
                'Ocean':'a book about whales', 'Nest':'a book about birds'}
        with patch('reason.lookup',lambda n:[(n,docs[n],'Reference')] if n in docs else []):
            q = 'Find a book similar to Leaf:'
            self.check(q,'Sky',['Sky','Ocean'])
            self.check(q,None,['Sky','Void'])
            self.check(q,None,['Sky','Nest'])

    def test_balanced_prefix(self):
        self.check('Complete the brackets: ([]{<','>})')
        self.check('Close the delimiters: [ { ( ) <','> } ]')
        self.check('Is this sequence balanced: <[(())]>?', 'Yes')
        self.check('Is this sequence balanced: ([)]?', 'No')
        self.check('Finish the braces: (](',None)
        self.check('Complete the brackets: ](',None)
        self.check('Complete the sequence: ((x',None)
