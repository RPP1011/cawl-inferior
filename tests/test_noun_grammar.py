"""A noun projection must compose before the shared sense and record readers."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import reason
from rulelab.language import nouns
from rulelab.relational import ontology
from solve import Session


class NounGrammarTests(unittest.TestCase):
    def test_recursive_projection_preserves_complement(self):
        trace = []
        self.assertEqual(nouns.variants('boxes of field mice',lambda _:(),trace),
                         ('box of field mice',))
        self.assertEqual([r['emits'] for r in trace],[(3,),(0,)])
        self.assertEqual(nouns.singular('pairs of sunglasses'),'pair of sunglasses')
        self.assertEqual(nouns.singular('sheets of paper'),'sheet of paper')
        self.assertEqual(nouns.singular('field mice'),'field mouse')

    def test_projection_changes_with_demonstrations(self):
        data = json.loads(Path(nouns.__file__).with_suffix('.json').read_text())
        data['heads'] = [['barn doors','barn'],['park benches','park']]
        alternative = nouns.Nouns(data)
        with patch.object(nouns,'nouns',return_value=alternative):
            self.assertEqual(nouns.variants('field mice',lambda _:()),('field mice',))
        self.assertEqual(nouns.variants('field mice',lambda _:()),('field mouse',))
        data['heads'].append(['school bags','bags'])
        with self.assertRaises(ValueError):
            nouns.Nouns(data)

    def test_unindexed_words_and_conflicting_evidence(self):
        self.assertEqual(nouns.variants('blue glorks',lambda _:()),('blue glork',))
        self.assertEqual(nouns.variants('wooden crates of steel plates',lambda _:()),
                         ('wooden crate of steel plates',))
        def lookup(term):
            return [('ax','noun'),('axis','noun')] if term=='axes' else []
        with patch.object(reason,'senses',side_effect=lookup):
            self.assertEqual(nouns.singular('silver axes'),'silver axes')
        self.assertEqual(nouns.variants('of',lambda _:()),())

    def test_literal_support_without_dictionary(self):
        with patch.object(reason,'senses',return_value=()):
            s = Session()
            s.submit({'world':{'facts':'I see a bronze coin and three bronze coins.'}})
            self.assertEqual(s.submit({'text':'How many bronze coins do I see?'})['answer'],4)

    @unittest.skipUnless(ontology.available(),'Requires the optional WordNet links')
    def test_index_and_persistent_report_use_same_lemma(self):
        from world_vocabulary import dictionary_spans
        self.assertEqual(reason.senses('field mice'),reason.senses('field mouse'))
        self.assertIn((0,2,'computer mice'),[r[:3] for r in dictionary_spans('Computer mice.')])
        self.assertFalse(reason.senses('unknownmod mice'))
        self.assertEqual(nouns.singular('potatoes'),'potato')
        self.assertEqual(nouns.singular('crabs',plural=True),'crab')
        self.assertEqual(nouns.singular('crabs'),'crabs')
        self.assertEqual(nouns.singular('pairs of sunglasses',plural=True),'pair of sunglasses')
        s = Session()
        s.submit(dict(world=dict(facts='I see two field mice and a rat. You see two computer mice and a rat.')))
        for agent,target,noun in [('I',3,'field mouse'),('you',1,'computer mouse')]:
            r=s.submit(dict(text=f'How many rodents do {agent} see?'))
            self.assertEqual(r['answer'],target,r)
            self.assertEqual(r['program']['op'],'sum')
            self.assertIn(noun,[g['item'] for g in r['derivation']['observations']])
        self.assertEqual(s.submit(dict(text='How many field mice do I see?'))['answer'],2)
        self.assertIsNone(s.submit(dict(text='I see two boxes of mice. How many rodents do I see?'))['answer'])
