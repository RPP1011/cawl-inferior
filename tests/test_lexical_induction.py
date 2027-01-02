"""Real binder and session verification, with a small deterministic lexical fixture."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from rulelab.flow.binder import vocabulary
from rulelab.relational.lexical import anchors
from rulelab.planner import Planner
from rulelab.relational.algebra import NUMBER, seq
import reason


def lexicon():
    rows = {}
    for sid,words,body in [
        ('1',['add','sum','tally','cast up'],'combine by addition'),
        ('2',['count','number','itemize'],'determine the amount'),
        ('3',['dispersion'],'maximum minus minimum'),
        ('4',['charge'],'sum divided by the number of values'),
        ('5',['noise'],'sum of undisclosed adjustments divided by the maximum'),
        ('6',['twist'],'sum of values divided by the maximum of values'),
        ('7',['magnitude'],'extent'),
        ('8',['flipside','reverse'],'a different sense'),
    ]:
        for w in words:
            rows.setdefault(w,[]).append((w,'noun',sid,1,body))
    rows['magnitudes'] = rows['magnitude']
    return lambda term: tuple(rows.get(term,()))


def table(session,phrase,values=(4,-3,7,0),goal='number'):
    return session.submit({'world':{'observe':{'meters':[{'v':v} for v in values]},
                           'relation':{'from':'meters','fields':['v'],'intent':phrase,'goal':goal}}})


def example(session,phrase,*cases):
    content = '\n    '.join(f'readout({xs!r}) == {y!r}' for xs,y in cases)
    text = f'def readout(xs):\n    """{phrase}\n    {content}\n    """'
    return session.submit({'text':text})


class DictionaryBinding(unittest.TestCase):
    def setUp(self):
        self.session = Session()
        for name,kwargs in [('dictionary_available',dict(return_value=True)),
                            ('senses',dict(side_effect=lexicon())),('db',dict(return_value=object()))]:
            p = patch.object(reason,name,**kwargs)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(anchors.cache_clear)

    def test_observed_types_choose_a_candidate_without_installing_it(self):
        r = table(self.session,'Cast up the positive values')
        self.assertEqual(r['answer'],11)
        self.assertEqual(r['rulelab']['expression'],'sum(filter(arg1, positive(item)))')
        rows = {p['operation']:p for p in r['rulelab']['meanings']}
        self.assertEqual(rows['groups']['status'],'rejected by binder')
        self.assertEqual(rows['sum']['synset'],'noun:1')
        self.assertFalse(self.session.world.word_lessons)
        self.assertNotIn(('cast','up'),vocabulary().lexicon)
        self.assertIsNone(table(self.session,'Cast, up the positive values')['answer'])
        self.assertEqual(table(self.session,'Cast up the magnitudes')['answer'],14)
        r = example(self.session,'Cast up the magnitudes.',([1,-7],8),([3,-4],7),([-5,1],6))
        self.assertEqual(r['source'],'code')
        self.assertFalse(self.session.world.word_lessons)

    def test_definition_compiles_with_source_local_positions(self):
        r = table(self.session,'Dispersion')
        self.assertEqual(r['answer'],10)
        self.assertEqual(r['rulelab']['meanings'][0]['via'],'definition')
        plain = table(self.session,'Maximum minus minimum')
        self.assertEqual(r['rulelab']['expression'],plain['rulelab']['expression'])
        self.assertEqual([x['phrase'] for x in r['obligations']],['dispersion'])
        self.assertEqual(table(self.session,'Charge')['answer'],2)
        self.assertIsNone(table(self.session,'Noise')['answer'])
        p = Planner().bind('Maximum minus sum of squares',(seq(NUMBER),),NUMBER)
        self.assertEqual({c.phrase:c.span for c in p.flow.readings if c.op!='rewrite'},
                         {'maximum':(0,1),'minus':(1,2),'sum':(2,3),'squares':(4,5)})
        self.assertIsNone(table(self.session,'Sum divided by')['answer'])
        self.assertIsNone(table(self.session,'Maximum minus minimum plus sum')['answer'])

    def test_weak_synonyms_require_examples(self):
        self.assertIsNone(table(self.session,'Flipside',goal='sequence')['answer'])
        self.assertIsNone(table(self.session,'Cast up the missing adjustment')['answer'])
        self.assertIsNone(table(self.session,'Cast up or multiply the values')['answer'])

    def test_independent_labels_promote_then_withdraw(self):
        s = self.session
        unresolved = table(s,'Itemize the values')
        self.assertEqual(unresolved['rulelab']['variable'],'meaning')
        self.assertIsNone(unresolved['answer'])
        previous = s.world
        for xs,n in [([4,6],2),([4,6],2),([5,1,3],3)]:
            r = example(s,'Itemize the values.',(xs,n))
            self.assertEqual(r['trace']['rulelab']['lesson']['status'],'collecting')
        self.assertFalse(previous.word_lessons)
        self.assertIsNone(table(s,'Itemize the values')['answer'])
        r = example(s,'Itemize the values.',([7],1))
        self.assertEqual(r['trace']['rulelab']['lesson']['status'],'verified')
        self.assertEqual(s.submit({'text':'Select operation from grammar_bindings where phrase = itemize'})['answer'],['size'])
        self.assertEqual(s.submit({'world':{'phrases':'itemize'}})['answer'],[])
        self.assertEqual(table(s,'Itemize the positive values')['answer'],2)
        self.assertIsNone(table(Session(),'Itemize the values')['answer'])
        with patch.object(reason,'dictionary_available',return_value=False):
            self.assertEqual(table(s,'Itemize the values')['answer'],4)
        r = example(s,'Itemize the values.',([7,4],11))
        self.assertEqual(r['trace']['rulelab']['lesson']['status'],'contradicted')
        self.assertIsNone(table(s,'Itemize the values')['answer'])
        self.assertEqual(s.submit({'text':'Select operation from grammar_bindings where phrase = itemize'})['answer'],[])

    def test_last_label_cannot_break_a_training_tie(self):
        r = example(self.session,'Itemize the values.',([1],1),([2,0],2),([7,6],2))
        self.assertEqual(r['trace']['rulelab']['lesson']['status'],'ambiguous')
        self.assertIsNone(table(self.session,'Itemize the values')['answer'])
        self.assertTrue(self.session.world.tables['synthesis_meanings'].rows)
        example(self.session,'Sum the values.',([3,1],4))
        self.assertNotIn('synthesis_meanings',self.session.world.tables)

    def test_explicit_session_lesson_wins_and_reset_clears_evidence(self):
        s = self.session
        example(s,'Itemize the values.',([4,6],2),([5,1,3],3),([7],1))
        self.assertTrue(s.submit({'teach':[['itemize','sum']]})['accepted'])
        self.assertEqual(table(s,'Itemize the values')['answer'],8)
        s.submit({'reset':True})
        self.assertFalse(s.world.word_lessons)
        self.assertIsNone(table(s,'Itemize the values')['answer'])

    def test_dictionary_is_optional_and_records_cannot_be_forged(self):
        with patch.object(reason,'dictionary_available',return_value=False):
            self.assertIsNone(table(self.session,'Cast up the values')['answer'])
            self.assertEqual(table(self.session,'Maximum minus minimum')['answer'],10)
        with self.assertRaises(ValueError):
            self.session.submit({'world':{'observe':{'synthesis_meanings':[{'phrase':'xyz'}]}}})
