"""Combined operations over unlabelled world columns and public Python examples."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.relational.algebra import NUMBER, FLAG, seq
from rulelab.flow.binder import compile_flow
from solve import Session


class FlowTests(unittest.TestCase):
    def test_stateful_world_and_omission(self):
        s = Session()
        intent = 'Is any running total negative?'
        rows = [{'v':v} for v in [9,-3,-1]]
        spec = {'from':'deltas','fields':['v'],'intent':intent,'goal':'flag'}
        result = s.submit({'world':{'observe':{'deltas':rows},'relation':spec}})
        self.assertIs(result['answer'],False)
        self.assertEqual([r['after'] for r in result['states']],['9','6','5'])
        r=s.submit({'text':f'''def watch(events):
            """{intent}
            watch([1,-7]) == True
            watch([2,4]) == False
            """'''})
        self.assertEqual(r['trace']['chosen']['steps'],result['chosen']['steps'])
        self.assertIn('accumulate',r['answer'])
        review=r['trace']['review']
        self.assertTrue(any(row['missing']=='state running_sum' for row in review['hypotheses']))
        self.assertGreater(len({r['prediction'] for r in review['disagreement']}),1)
        self.assertEqual(s.submit({'text':'Select after from synthesis_states where case = 0'})['answer'],['1','-6'])

    def test_composable_scans(self):
        for intent,xs,expected in [('running product',[2,-3,-2],[2,-6,12]),
                                  ('running minimum',[2,1,4],[2,1,1]),
                                  ('running maximum',[-3,1,-4],[-3,1,1])]:
            flow = compile_flow(intent,(seq(NUMBER),),seq(NUMBER))
            self.assertEqual(flow.run(xs),expected)
            self.assertEqual(flow.run([]),[])
        f = compile_flow('Are all cumulative sums positive?',(seq(NUMBER),),FLAG)
        self.assertFalse(f.run([2,-3,5]))
        self.assertTrue(f.run([]))

    def test_bounds_transfer_to_different_scope_and_reducer(self):
        flow = compile_flow('Product of values with more than one digit from the last n items.',
                            (seq(NUMBER),NUMBER),NUMBER,('xs','n'))
        self.assertEqual(flow.run([56,22,1,-12],3),-264)
        self.assertEqual(flow.run([56,22,1,-12],0),1)
        self.assertIn('a[-b:]',flow.python('ab'))
        with self.assertRaises(ValueError):
            flow.run([1.2],1)

    def test_independent_predicates_and_state(self):
        flow = compile_flow('Sum cubes of even readings. Exclude negative or not integral values.',
                            (seq(NUMBER),),NUMBER)
        self.assertEqual(flow.run([-4,1,2,2.0,4]),72)
        self.assertEqual(flow.run([]),0)
        self.assertEqual(len(flow.obligations()),5)
        self.assertIsNone(compile_flow('Sum odd or negative readings.',(seq(NUMBER),),NUMBER))
        self.assertIsNone(compile_flow('Sum squares at even indices.',(seq(NUMBER),),NUMBER))
        self.assertEqual(compile_flow('Square of sum.',(seq(NUMBER),),NUMBER).run([2,3]),25)
        self.assertEqual(compile_flow('Sum of squares.',(seq(NUMBER),),NUMBER).run([2,3]),13)

    def test_conflicting_observation_rejects_known_omission(self):
        prompt = '''def test(xs):
            """Is any running total negative?
            test([5,-1]) == True
            test([1,4]) == False
            """'''
        reply = Session().submit({'text':prompt})
        self.assertNotEqual(reply['source'],'code')
        self.assertEqual(reply['trace']['review']['checks'],'01')
