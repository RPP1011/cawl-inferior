"""Grounding, transfer and trace invariants independent of external data access."""
from copy import deepcopy
from pathlib import Path
import statistics
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.flow.render import render
from rulelab.relational.algebra import NUMBER, Program, seq
from rulelab.flow.binder import Scan, compile_flow, vocabulary
from rulelab.relational.induction import hypotheses, induce, learn, restore
from rulelab.relational.grammar import tokens
from shared_world import SharedWorld
from solve import Session


def examples(fn):
    return [(x,fn(x)) for x in ([8,-2,5,9],[-1,4,2],[6,6,6],[3,0,4,-1,7])]


def average_prefixes(xs):
    return [sum(xs[:k])/k for k in range(1,len(xs)+1)]


class InductionTests(unittest.TestCase):
    def test_same_grammar_can_learn_unrelated_labels_from_observations(self):
        lessons = []
        for i,(label,fn) in enumerate([('sela',max),('radan',statistics.pvariance),
                                      ('talu',average_prefixes)]):
            lessons.append((dict(id=str(i),phrases=label),examples(fn),[([2,9,-1],fn([2,9,-1]))]))
        world,data = learn(SharedWorld(),lessons)
        self.assertEqual([r['kind'] for r in world.tables['grammar_evidence'].rows],
                         ['lexical','composition','procedure'])
        self.assertEqual(list(world.tables['grammar_bindings'].rows),data['bindings'])
        grammar = deepcopy(vocabulary(stock=True))
        restore(grammar,data)
        self.assertNotIn(('talu',),vocabulary().lexicon)
        for record,_,checks in lessons:
            reading, = grammar.read(tokens(record['phrases']))
            op = hypotheses()[reading.name].operator
            x,y = checks[0]
            self.assertEqual(op.apply(x),y)

    def test_ambiguity_holdout_and_disjointness(self):
        self.assertEqual(induce([([1],1),([2],2)],[([4,2],4)])[0],'ambiguous')
        self.assertEqual(induce(examples(sum),[([99],2)])[0],'contradicted')
        with self.assertRaises(ValueError):
            induce(examples(sum),examples(sum))
        with self.assertRaises(ValueError):
            induce(examples(sum),[])

    def test_conflict_cannot_replace_a_meaning(self):
        lessons = [(dict(id=str(i),phrases='bound term | sum'),examples(fn),[([2,8],fn([2,8]))])
                   for i,fn in enumerate((max,min))]
        _,data = learn(SharedWorld(),lessons)
        self.assertEqual(data['bindings'],[])

    def test_unverified_and_foreign_instructions_cannot_be_installed(self):
        for status,op in [('unsupported','mean'),('verified','unknown operation')]:
            data = dict(evidence=[dict(id='x',status=status,operation=op,phrases='strange')],
                        bindings=[dict(phrase='strange',evidence='x',operation=op)])
            with self.assertRaises((ValueError,KeyError)):
                restore(deepcopy(vocabulary(stock=True)),data)


class SharedGrammarTests(unittest.TestCase):
    def relation(self,intent,goal='number',language='python'):
        return Session().submit({'world':{'observe':{'batch':[{'v':x} for x in [2,6,4]]},
            'relation':{'from':'batch','fields':['v'],'intent':intent,'goal':goal,'render':language}}})

    def test_citations_are_explanatory_only(self):
        grammar = deepcopy(vocabulary())
        grammar.evidence.clear()
        for text,goal in [('population variance',NUMBER),('running average',seq(NUMBER)),
                          ('count values greater than or equal to 4',NUMBER)]:
            expected = compile_flow(text,[seq(NUMBER)],goal)
            with patch('rulelab.flow.binder.vocabulary',return_value=grammar):
                flow = compile_flow(text,[seq(NUMBER)],goal)
            self.assertEqual(flow.labels,expected.labels)
            self.assertEqual(flow.run([2,6,4]),expected.run([2,6,4]))
            self.assertEqual(render(flow,'python'),render(expected,'python'))
            self.assertFalse(any(c.evidence for c in flow.clauses))

    def test_aliases_serve_the_ordinary_typed_planner(self):
        result = self.relation('arithmetic mean')
        self.assertEqual(result['answer'],4)
        self.assertEqual(result['chosen']['phrases'],['arithmetic mean'])
        self.assertEqual(result['chosen']['steps'],'input / mean')

    def test_existing_phrase_coverage_reflects_verified_meanings(self):
        r = Session().submit({'world':{'phrases':
            'Is the running average less than or equal to the rolling maximum?'}})
        self.assertEqual(r['answer'],[])
        self.assertEqual([p['reading'] for p in r['phrases']],
                         ['scan running_sum / size','compare <=','running_high'])
        r = Session().submit({'world':{'phrases':'Values greater than or equal to a glinting pebble.'}})
        self.assertEqual(r['answer'],['glinting pebble'])

    def test_table_and_synthesis_share_a_scan_and_evidence(self):
        result = self.relation('running average','sequence')
        self.assertEqual(result['answer'],[2,4,4])
        self.assertEqual([r['after'] for r in result['states']],['(2, 1)','(8, 2)','(12, 3)'])
        session = Session()
        reply = session.submit({'text':'''def calc(xs):
    """Return the running average.
    calc([2,6,4]) == [2,4,4]
    """'''})
        self.assertEqual(reply['trace']['review']['obligations'],result['obligations'])
        self.assertIn('itertools.accumulate',reply['answer'])
        source = result['obligations'][0]['evidence']
        self.assertEqual(session.submit({'text':
            'Select evidence from grammar_bindings where phrase = running average'})['answer'],[source])
        self.assertEqual(session.submit({'text':
            'Select operation from grammar_bindings where phrase = running average'})['answer'],
            ['scan running_sum / size'])
        for name in ('grammar_evidence','grammar_bindings'):
            with self.assertRaises(ValueError):
                session.submit({'world':{'observe':{name:[{'key':1}]}}})

    def test_boundaries_and_unknown_qualifiers(self):
        for intent in ('sample variance','sample standard deviation','count values greater than',
                       'count values greater than -2','count values greater than 2.5',
                       'count values greater than 5 or less than 2'):
            with self.subTest(intent=intent):
                self.assertIsNone(compile_flow(intent,[seq(NUMBER)],NUMBER))
        self.assertNotIn(('running','plus'),vocabulary().lexicon)

    def test_composition_and_mixed_flow(self):
        flow = compile_flow('Population variance of values greater than two',[seq(NUMBER)],NUMBER)
        self.assertIsInstance(flow.clauses[-1].program,Program)
        self.assertAlmostEqual(flow.run([1,3,5,10]),statistics.pvariance([3,5,10]))
        self.assertIn('statistics.mean',render(flow,'python'))
        flow = compile_flow('Count running mean values greater than k',[seq(NUMBER),NUMBER],
                            NUMBER,('xs','k'))
        self.assertIsInstance(flow.clauses[0].program,Scan)
        self.assertEqual(flow.run([5,7,0],5),1)
        self.assertEqual(flow.run([5,7,0],3),3)
        self.assertIn('x > b',render(flow,'python'))

    def test_javascript_can_decline_rendering_without_losing_the_result(self):
        result = self.relation('expanding mean','sequence','javascript')
        self.assertEqual(result['answer'],[2,4,4])
        self.assertIn('render_error',result)
        result = self.relation('sum values less than or equal to four','number','javascript')
        self.assertEqual(result['answer'],6)
        self.assertIn('x <= 4',result['javascript'])
