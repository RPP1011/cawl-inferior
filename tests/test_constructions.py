"""Independent tests for execution-grounded language and world bindings."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.relational.algebra import Step
from rulelab.relational.constructions import Constructions, learned, observe
from rulelab.relational.grammar import tokens


def lessons(swap=False):
    rows = []
    for word,left,right,prefixes in (
            ('zog',['X'],['x'],['dax','wug','kef','pel']),
            ('flim',['y','y'],['y'],['dax','wug','kef','pel']),
            ('tev',['x','z'],['z','x'],['kef','pel'])):
        for i,prefix in enumerate(prefixes):
            answer = (i%2==0)!=swap
            rows.append([prefix+word,prefix+' '+word,[[left,right,answer]]])
    return rows


class InductionTests(unittest.TestCase):
    def test_unseen_word_substitution_and_counterfactual_training(self):
        for swap in (False,True):
            model = Constructions().extend(lessons(swap))
            binding, = model.bind(tokens('dax tev'))
            self.assertEqual(binding.axis,Step('ascending'))
            self.assertEqual(binding.invariant,not swap)
            self.assertEqual(binding.frame.sources,('daxflim','daxzog'))
            self.assertEqual(binding.attribute.sources,('keftev','peltev'))
            self.assertFalse(model.bind(tokens('unseen tev')))

    def test_ambiguous_examples_and_contradictions(self):
        example = observe(['test','some words',[[['oak'],['oak'],True]]])
        self.assertEqual(len(example.choices),8)
        self.assertFalse(example.forced)
        self.assertFalse(Constructions().extend(lessons()[:4]).rules)
        conflict = ['conflict','dax zog',[[['X'],['x'],False]]]
        self.assertFalse(Constructions().extend(lessons()+[conflict]).bind(tokens('dax tev')))
        with self.assertRaises(ValueError):
            observe(['test','other words',[[['red'],['blue'],True]]])

    def test_no_topic_only_association(self):
        model = learned()
        self.assertNotIn('book',model.attributes)
        self.assertFalse(model.bind(tokens('read a book')))
        self.assertTrue(all(len(v.sources)>=2 for v in model.rules.values()))
        self.assertFalse(model.bind(tokens('attention to case')))
        binding, = model.bind(tokens('pay attention to case'))
        self.assertFalse(binding.invariant)

    def test_bad_lesson_never_executes_an_instruction(self):
        model = Constructions()
        for row in (['x','bad',[[['a'],['b'],1]]], ['x','bad',[[['a'],[{}],False]]],
                    ['x','bad',[]],['x','bad',[[['x']*33,[],False]]]):
            with self.assertRaises(ValueError):
                model.extend([row])
        with self.assertRaises(ValueError):
            model.extend(lessons()*2)
        self.assertFalse(model.observations)


class WorldTransferTests(unittest.TestCase):
    def setUp(self):
        from solve import Session
        self.session = Session()

    def query(self,text,goal='number',values='baab',other=None):
        rows = [{'sample':v} for v in values]
        fields = ['sample']
        if other is not None:
            fields.append('target')
            for row,value in zip(rows,other,strict=True):
                row['target'] = value
        spec = {'from':'series','fields':fields,'intent':text,'goal':goal}
        return self.session.submit({'world':{'observe':{'series':rows},'relation':spec}})

    def test_new_words_transfer_after_an_atomic_world_update(self):
        from solve import Session
        self.session.submit({'world':{'contrasts':lessons()}})
        first = self.query('Count matching triples. Dax tev.',values='xxxy')
        self.assertEqual(first['answer'],1)
        self.assertEqual(first['grounding'][0]['frame_examples'],['daxflim','daxzog'])
        self.assertEqual(self.query('Count matching triples. Wug tev.',values='xxxy')['answer'],6)
        self.assertIn('dax *',self.session.submit({'text':'Select phrase from comparison_rules'})['answer'])
        before = self.session.world
        with self.assertRaises(ValueError):
            self.session.submit({'world':{'contrasts':lessons(),'observe':{'series':[]}}})
        self.assertIs(self.session.world,before)
        self.assertFalse(Session().world.constructions)
        self.session.submit({'world':{'clear':True}})
        self.assertNotIn('dax *',self.session.submit({'text':'Select phrase from comparison_rules'})['answer'])

    def test_comparison_and_group_domain_share_a_binding(self):
        text = 'Pay attention to sequence.'
        table = self.query('Do the logs match? '+text,'flag','abcd','dcba')
        self.assertIs(table['answer'],False)
        pairs = self.query('Count matching triples. '+text,values='wwww')
        self.assertEqual(pairs['answer'],24)
        self.assertEqual(pairs['grounding'],table['grounding'])
        r = self.session.submit({'text':'''def opaque(data):
            """Count matching triples. Pay attention to sequence.
            opaque(['z','z','z']) == 6
            """'''})
        self.assertEqual(r['source'],'code')
        self.assertEqual(r['trace']['grounding'],table['grounding'])
        self.assertEqual(r['trace']['chosen']['steps'],pairs['chosen']['steps'])

    def test_multiple_constraints_and_unsupported_requests(self):
        r = self.query('Do the tags match? Disregard case. Disregard sequence.',
                       'flag','Nsb','sBN')
        self.assertIs(r['answer'],True)
        self.assertEqual(len(r['grounding']),2)
        for text in ('Do the tags match? Respect case. Disregard case.',
                     'Do the tags match? Do not disregard case.',
                     'Are the tags positive? Respect sequence.'):
            self.assertIsNone(self.query(text,'flag','abc','abc')['answer'])
        for text in ('Count unordered triples. Respect sequence.',
                     'Count matching pairs. Disregard case.'):
            self.assertIsNone(self.query(text)['answer'])

    def test_conflicting_examples_cannot_override_grounding(self):
        code = '''def test(a,b):
            """Do the stops match? Sequence makes no difference.
            test(['d','x'],['x','d']) == False
            """'''
        r = self.session.submit({'text':code})
        self.assertEqual(r['source'],'clarify-code')
        self.assertEqual(r['trace']['exact'],0)
        self.assertEqual(r['trace']['requirements']['action'],'compare')
        self.assertTrue(r['trace']['grounding'][0]['invariant'])
