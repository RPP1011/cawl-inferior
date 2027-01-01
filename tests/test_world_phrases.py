"""Check whole meanings and their evidence independently of word coverage."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session


class PhraseTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def inspect(self,text):
        return self.s.submit({'world':{'phrases':text}})

    def test_known_words_are_insufficient(self):
        result = self.inspect('Is the running average less than or equal to the rolling maximum?')
        self.assertEqual(result['unknown'],[])
        self.assertEqual(result['answer'],['running average','less than or equal to'])
        self.assertEqual(result['answer'],result['unknown_combinations'])
        first,second,last = result['phrases']
        self.assertEqual(first['fragments'],'average')
        self.assertEqual(second['fragments'],'less than | equal')
        self.assertEqual((last['phrase'],last['reading']),('rolling maximum','running_high'))
        self.assertEqual(self.s.submit({'text':'Select phrase from phrase_coverage where status = unknown'})['answer'],
                         result['answer'])
        self.assertEqual(self.inspect('Is the running total below zero?')['answer'],[])

    def test_compound_boundary_does_not_teach_comparison(self):
        r = self.inspect('Values greater than or equal to a glinting pebble.')
        self.assertEqual(r['answer'],['greater than or equal to','glinting pebble'])
        self.assertEqual(r['unknown_combinations'],['greater than or equal to'])
        self.assertEqual(self.inspect('Greater than zero')['phrases'][0]['reading'],'positive')

    def test_parameter_and_measurement_are_part_of_the_clause(self):
        r = self.s.submit({'text':'''def analyze(xs, n):
            """Sum values with fewer than three digits from the last n entries.
            analyze([300, 9, 12], 2) == 21
            """'''})
        e = r['trace']['encoding']
        self.assertEqual([(p['phrase'],p['operation']) for p in e['phrases'] if p['status']=='matched'],
                         [('sum','reduce sum'),('fewer than three digits','test digits < 3'),
                          ('last n','scope last')])

    def test_longest_reading_and_boundaries(self):
        r = self.inspect('Number of times. High water mark. High, water mark. High water mark.')
        self.assertEqual(r['phrases'][0]['reading'],'groups')
        self.assertEqual([p['start'] for p in r['phrases'] if p['reading']=='running_high'],[3,9])
        self.assertIn('water mark',r['answer'])
        self.assertNotIn('high water mark',r['answer'])
        self.assertEqual(self.inspect('An unfamiliar compound noun and a novel adjective.')['answer'],
                         ['unfamiliar compound noun','novel adjective'])

    def test_new_phrases_require_order_and_entire_lesson(self):
        task = 'Zim by blick. Blick by zim. Zim.'
        self.assertIn('zim',self.inspect(task)['answer'])
        self.s.submit({'teach_operator':dict(phrase='zim by blick',items=[[2,7,1],[9,3,5]],expected=[7,3])})
        result = self.inspect(task)
        self.assertEqual(result['unknown'],[])
        self.assertEqual(result['answer'],['blick','zim'])
        self.assertEqual(result['phrases'][0]['source'],'session operator')
        self.assertEqual(result['phrases'][0]['reading'],'transform field1')
        self.assertEqual(self.s.submit({'reset':True,'world':{'phrases':'zim by blick'}})['answer'],
                         ['zim','blick'])

    def test_grammar_composes_measurements_negation_and_comparisons(self):
        r = self.inspect('At most two digits, not positive, ignore order, pay attention to case.')
        self.assertEqual(r['answer'],[])
        self.assertEqual([p['phrase'] for p in r['phrases']],
                         ['at most two digits','not positive','ignore order','pay attention to case'])
        self.assertEqual(r['phrases'][0]['reading'],'test digits <= 2')
        self.assertEqual(self.inspect('Sum the positive values.')['answer'],[])

    def test_nested_match_does_not_hide_unknown_compound(self):
        r = self.s.submit({'text':'''def analyze(xs):
            """Return the running average of positive numbers.
            analyze([1]) == 1
            """'''})
        e = r['trace']['encoding']
        self.assertEqual(e['unknown'],[])
        self.assertEqual(e['unknown_phrases'],['running average'])
        outer,inner = e['phrases'][:2]
        self.assertEqual((outer['start'],outer['stop'],outer['operation']),(2,4,''))
        self.assertEqual((inner['start'],inner['stop'],inner['operation']),(3,4,'reduce mean'))
        self.assertEqual(self.s.submit({'text':'Select phrase from synthesis_phrases where status = unknown'})['answer'],
                         ['running average'])

    def test_bound_occurrences_are_not_merged(self):
        r = self.s.submit({'text':'''def analyze(xs):
            """Sum positive numbers, then sum.
            analyze([1,-2]) == 1
            """'''})
        e = r['trace']['encoding']
        self.assertEqual([(p['start'],p['status']) for p in e['phrases'] if p['phrase']=='sum'],
                         [(0,'unbound'),(4,'matched')])
        self.assertEqual(e['unbound_phrases'],['sum'])
        self.assertEqual(e['phrases'],list(self.s.world.tables['synthesis_phrases'].rows))

    def test_rejected_plan_keeps_the_full_span(self):
        r = self.s.submit({'text':'''def check(xs):
            """Is any running total negative?
            check([5,-1]) == True
            check([1,4]) == False
            """'''})
        e = r['trace']['encoding']
        self.assertIn('running total',e['unresolved_phrases'])
        self.assertEqual([p['status'] for p in e['phrases']],['contradicted']*3)

    def test_bounded_and_read_only(self):
        self.assertTrue(self.inspect('zim blick '*90)['phrases_truncated'])
        for name in ('phrase_coverage','synthesis_phrases'):
            with self.assertRaises(ValueError):
                self.s.submit({'world':{'observe':{name:[{'status':'matched'}]}}})
        for value in ('',12,'a'*3001):
            with self.assertRaises(ValueError):
                self.inspect(value)
        with self.assertRaises(ValueError):
            self.s.submit({'world':{'phrases':'red','vocabulary':'blue'}})
