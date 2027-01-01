"""One session rule changes both a world query and a synthesized function."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.flow.binder import vocabulary
from rulelab.rewrite import Grammar
from solve import Session


def teach(session,reverse=True):
    return session.submit({'teach':[
        ['dax','square'],['zup','sum'],
        ['dax kel zup','sum square' if reverse else 'square sum'],
        ['zup kel dax','square sum' if reverse else 'sum square']],
        'run':'dax kel zup'})


def table(session,intent='Dax kel average',goal='number'):
    return session.submit({'world':{'observe':{'signals':[{'v':x} for x in [2,4,6]]},
        'relation':{'from':'signals','fields':['v'],'intent':intent,'goal':goal}}})


PROMPT = '''def score(entries):
    """Dax kel average.
    score([2,2]) == 4
    score([3,3]) == 9
    """'''


class RuleLabFlowTests(unittest.TestCase):
    def test_release_learner_supplies_builtin_syntax(self):
        grammar = vocabulary()
        for form,order in [(('of',),(1,0)),(('then',),(0,1)),(('followed','by'),(0,1))]:
            projection = grammar.connectors[form]
            self.assertIsInstance(projection.grammar,Grammar)
            self.assertEqual(projection.order(),order)
        self.assertEqual(table(Session(),'Square of sum')['answer'],144)

    def test_opposite_teachings_with_identical_public_examples(self):
        for reverse,expected in [(True,16),(False,56/3)]:
            s = Session()
            lesson = teach(s,reverse)
            self.assertTrue(lesson['accepted'])
            self.assertEqual(lesson['answer'],'sum square' if reverse else 'square sum')
            rule = s.world.relation_grammar().connectors['kel',]
            self.assertIs(rule.grammar,s.notebook.g)
            self.assertEqual(rule.order(),lesson['trace'][0]['program'])
            # Neither teaching pair included the word "average". Both
            # possible compositions fit every public function example.
            reply = s.submit({'text':PROMPT})
            self.assertEqual(reply['trace']['review']['checks'],'11')
            self.assertEqual(reply['trace']['encoding']['unknown_phrases'],[])
            rows = reply['trace']['review']['obligations']
            self.assertIn('rulelab: dax → square',[r.get('evidence') for r in rows])
            self.assertIn(rule.describe(),s.submit({'text':'Select rewrite from synthesis_obligations'})['answer'])
            result = table(s)
            self.assertEqual(rows,result['obligations'])
            self.assertEqual(result['answer'],expected)
            # The only generated code executed here comes from the two fixed fixtures above.
            source = reply['answer']+'\nprint(score([2,4,6]))'
            out = subprocess.check_output([sys.executable,'-IBS','-'],text=True,input=source,timeout=5)
            self.assertEqual(json.loads(out),expected)

    def test_links_are_local_to_their_comparison_operand(self):
        prompt = '''def test_limit(entries):
    """Is dax kel average greater than 17?
    test_limit([2,2]) == False
    test_limit([6,6]) == True
    """'''
        for reverse in (True,False):
            s = Session()
            teach(s,reverse)
            function = s.submit({'text':prompt})
            left = table(s,'Is dax kel average greater than 17?', 'flag')
            right = table(s,'Is the average of squares greater than dax kel average?', 'flag')
            self.assertEqual(function['trace']['review']['checks'],'11')
            self.assertEqual(function['trace']['review']['obligations'],left['obligations'])
            self.assertIs(left['answer'],not reverse)
            self.assertIs(right['answer'],reverse)
            self.assertIs(table(s,'Is average followed by square greater than 17?', 'flag')['answer'],False)
            for gap in ('kel unknown', 'unknown kel', 'kel kel'):
                self.assertIsNone(table(s,f'Is dax {gap} average greater than 17?', 'flag')['answer'])

    def test_context_isolation_extension_and_reset(self):
        s = Session()
        teach(s)
        self.assertEqual(table(s,'cube kel average')['answer'],64)
        self.assertEqual(table(s,'dax kel running total','sequence')['answer'],[4,36,144])
        self.assertTrue(s.submit({'teach':[['zor','running total']],'extend':True})['accepted'])
        self.assertEqual(table(s,'dax kel zor','sequence')['answer'],[4,36,144])
        self.assertEqual(s.submit({'world':{'phrases':'dax kel average'}})['answer'],[])
        with self.assertRaises(ValueError):
            s.submit({'teach':[['dax','cube']],'extend':True})
        self.assertEqual(table(s)['answer'],16)
        for other in (Session(),s):
            if other is s:
                other.submit({'reset':True})
            g = other.world.relation_grammar()
            self.assertNotIn(('dax',),g.lexicon)
            self.assertNotIn(('kel',),g.connectors)
            self.assertNotEqual(table(other)['answer'],16)

    def test_notebook_is_not_a_source_code_channel(self):
        s = Session()
        lesson = s.submit({'teach':[['warp','unknown()'],['square','sum'],['word','count'],
                                     ['lo','sum'],['hi','cube'],['lo rep hi','sum sum cube']]})
        self.assertTrue(lesson['accepted'])
        g = s.world.relation_grammar()
        self.assertNotIn(('warp',),g.lexicon)
        self.assertNotIn(('word',),g.lexicon)  # Ambiguous target.
        self.assertNotIn(('rep',),g.connectors)  # Repeats a slot.
        self.assertEqual(table(s,'square of sum')['answer'],144)

    def test_grouping_accepts_session_predicates_without_stream_type_filters(self):
        s = Session()
        self.assertTrue(s.submit({'teach':[['vask','different']]})['accepted'])
        for noun in ('integers','numbers'):
            for predicate in ('different','vask'):
                text = f'Count unordered pairs of {noun} where the entries are {predicate}'
                self.assertEqual(table(s,text)['answer'],3)
