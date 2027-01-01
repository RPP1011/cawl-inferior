"""Independent tests for execution-grounded language and world bindings."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from relation_algebra import Step
from relation_constructions import Constructions, learned, observe
from relation_grammar import tokens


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
