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
