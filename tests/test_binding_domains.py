"""Type-driven reading of the shared grammar across input domains."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.flow.binder import compile_flow, compile_flows
from rulelab.relational.algebra import FLAG, NUMBER, TEXT, seq, shape


class BindingDomains(unittest.TestCase):
    def test_checked_operands(self):
        for phrase,values,expected in [
            ('square',(-7,),49),
            ('uppercase then reverse',('bird',),'DRIB'),
            ('length',({'pear':3,'apple':7},),2),
            ('second',((27,'spring'),),'spring'),
            ('uppercase',(['ink','blue'],),['INK','BLUE']),
            ('any',([True,False],),True),
            ('lengths',(['ink','blue'],),[3,4]),
            ('sum of lengths',(['ink','blue'],),7),
            ('length',(['ink','blue'],),2),
            ('flatten then sum',([[1,4],[3]],),8),
            ('sum',(4,2,8,11),25),
            ('all positive',(4,-2,8),False),
            ('concatenate',('blue','bird'),'bluebird')]:
            with self.subTest(phrase=phrase):
                flow = compile_flow(phrase,tuple(map(shape,values)),shape(expected))
                self.assertIsNotNone(flow)
                self.assertEqual(flow.run(*values),expected)
                self.assertEqual(flow.root.type,shape(expected))

    def test_no_dropped_arguments_or_wrong_output(self):
        for phrase,args,target in [('uppercase',(TEXT,NUMBER),TEXT),
                                   ('first',(TEXT,TEXT),TEXT),
                                   ('length',(TEXT,),FLAG),
                                   ('cube',(seq(TEXT),),seq(NUMBER))]:
            audit = {}
            self.assertFalse(compile_flows(phrase,args,target,audit=audit))
            self.assertEqual(audit['route'],'unbound flow')
            self.assertTrue(audit['readings'][0]['operation'])

    def test_partial_ambiguity_does_not_block_discovery(self):
        audit = {}
        self.assertFalse(compile_flows('square cube unknownword',(NUMBER,),NUMBER,audit=audit))
        self.assertEqual(audit['route'],'incomplete flow')
        self.assertEqual(audit['unread'],'unknownword')
        self.assertTrue(len(compile_flows('square cube',(NUMBER,),NUMBER))>1)


class ExpressionLessons(unittest.TestCase):
    def test_recombine_and_rebind(self):
        for phrase,values,expected in [
            ('smallest prime and return product of digits',([61,27,43],),12),
            ('sum of individual digits',(-95,),14),
            ('any not prime',([3,4],),True),
            ('any perfect square',([-4,9,28],),True),
            ('median of bit lengths',([3,6,5],),3),
            ('maximum of set bits',([3,7,1],),3),
            ('digit count',(-710,),3),
            ('digits',(-710,),[7,1,0]),
            ('duplicates',([0,0],),True),
            ('duplicates',([],),False),
            ('remove duplicates',([2,3,2],),[2,3]),
            ('distinct count',(['a','a','v'],),2),
            ('trim then swap case',('  ooK ',),'OOk'),
            ('replace then uppercase',('saba','a','i'),'SIBI'),
            ('join with',(['sun','rain'],'/'),'sun/rain'),
            ('round to',(1.826,2),1.83),
            ('membership',([17,23],17),True)]:
            with self.subTest(phrase=phrase):
                flow = compile_flow(phrase,tuple(map(shape,values)),shape(expected))
                self.assertIsNotNone(flow)
                self.assertEqual(flow.run(*values),expected)
                self.assertTrue(all(not n.primitive for n in flow.root.walk()))
                self.assertTrue(flow.obligations())
                self.assertTrue(flow.python('abc'))

    def test_grounded_definition_is_compositional(self):
        from rulelab.flow.definitions import teach
        from rulelab.flow.binder import vocabulary
        from copy import deepcopy
        grammar = deepcopy(vocabulary())
        teach(grammar,[([[1],[4],[8],[11]], [False,False,False,True], ['canopy'])])
        flow = compile_flow('sum of canopy',(seq(NUMBER),),NUMBER,grammar=grammar)
        self.assertEqual(flow.run([8,9,11,13]),24)
        self.assertIn('range',flow.root.describe())
        self.assertNotIn(('canopy',),vocabulary().lexicon)
        with self.assertRaises(ValueError):
            teach(grammar,[([[2]], [True], ['insufficient'])])
        self.assertNotIn(('insufficient',),grammar.lexicon)

    def test_invalid_bindings(self):
        self.assertIsNone(compile_flow('membership',(seq(TEXT),NUMBER),FLAG))
        self.assertIsNone(compile_flow('replace',(TEXT,TEXT),TEXT))
        self.assertIsNone(compile_flow('replace',(TEXT,NUMBER,TEXT),TEXT))
        self.assertIsNone(compile_flow('prime',(TEXT,),FLAG))
