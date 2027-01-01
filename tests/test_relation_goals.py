"""Contrast coincidental fits with programs that implement the requested relation."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.relational.algebra import FLAG, NUMBER, TEXT, seq
from rulelab.relational.search import candidates
from solve import Session


class Obligations(unittest.TestCase):
    def test_unchanged_example_different_meaning(self):
        inputs = (seq(TEXT),)
        xs = ['a','a','b','a']
        for layout,expected in [('ordered',6),('unordered',3),('adjacent',1)]:
            plans = candidates(f'How many {layout} pairs agree?',inputs,NUMBER)
            self.assertEqual(len(plans),1)
            self.assertEqual(plans[0].program.run(xs),expected)
            self.assertEqual(plans[0].program.run([]),0)

    def test_binding_composes_with_independent_reducers(self):
        for text,result,expected in [
                ('Count ordered triples with all different values',NUMBER,12),
                ('Any equal consecutive triples?',FLAG,False),
                ('Are all adjacent pairs different?',FLAG,False),
                ('Select adjacent matching pairs',seq(),[(6,6)]),
                ('How many unordered quadruples?',NUMBER,1)]:
            with self.subTest(text=text):
                plans = candidates(text,(seq(NUMBER),),result)
                self.assertEqual(len(plans),1)
                self.assertEqual(plans[0].program.run([6,6,4,2]),expected)

    def test_unknowns_or_conflicts_block_partial_answers(self):
        for text in ('Count adjacent pairs where the readings oscillate',
                     'Count ordered unordered pairs', 'Count unordered unique pairs',
                     'Count adjacent pairs that are not matching',
                     'Count adjacent pairs with equal and different values',
                     'Count ordered pairs with negative values'):
            self.assertEqual(candidates(text,(seq(NUMBER),),NUMBER),[],text)
        self.assertEqual(candidates('Count ordered pairs',(seq(NUMBER),seq(NUMBER)),NUMBER),[])

    def test_returning_the_domain_requires_no_further_operator(self):
        for text,expected in [('List unordered triples',[(2,4,6)]),
                              ('Give all adjacent triples',[(2,4,6)]),
                              ('Show ordered pairs',[(2,4),(2,6),(4,2),(4,6),(6,2),(6,4)])]:
            plans = candidates(text,(seq(NUMBER),),seq())
            self.assertEqual(len(plans),1)
            self.assertEqual(plans[0].program.steps,())
            self.assertEqual(plans[0].program.run([2,4,6]),expected)
        self.assertFalse(candidates('List unordered triples where attributes overlap',
                                    (seq(NUMBER),),seq()))

    def test_count_is_not_arithmetic_on_the_arguments(self):
        self.assertFalse(candidates('count',(NUMBER,NUMBER),NUMBER))
        self.assertFalse(candidates('number',(NUMBER,NUMBER),NUMBER))
        self.assertEqual(candidates('sum',(NUMBER,NUMBER),NUMBER)[0].program.run(7,8),15)
        self.assertEqual(candidates('count',(seq(FLAG),),NUMBER)[0].program.run([False,True]),1)


class VerificationTests(unittest.TestCase):
    def test_matching_arity_is_rejected_and_queryable(self):
        s = Session()
        reply = s.submit({'text':'''def survey(n, labels):
            """Count adjacent equal pairs.
            survey(5, ['y','y','t','z','z']) == 2
            """'''})
        trace = reply['trace']
        self.assertEqual(reply['source'],'code')
        self.assertEqual(trace['requirements']['source'],2)
        self.assertIn('zip(b[:a]',reply['answer'])
        self.assertGreater(trace['exact'],len(trace['finalists']))
        self.assertTrue(any('fixed argument count' in r['missing'] and r['checks']=='1'
                            for r in trace['rejected_matches']))
        self.assertEqual(s.submit({'text':'Select layout from synthesis_goals'})['answer'],['windows'])
        query = 'Select steps from synthesis_plans where semantic = true'
        self.assertEqual(s.submit({'text':query})['answer'],[trace['chosen']['steps']])
        with self.assertRaises(ValueError):
            s.submit({'world':{'observe':{'synthesis_goals':[{'layout':'none'}]}}})

    def test_early_grammar_cannot_override_missing_evidence(self):
        for example in ('x([5,5,5], 3) == 3', 'x([5,5,5], 1) == 2'):
            r = Session().submit({'text':f'''def x(data, m):
                """Count equal adjacent pairs.
                {example}
                """'''})
            self.assertNotEqual(r['source'],'code')
            self.assertFalse(r['trace']['finalists'])

    def test_multiple_examples_and_table_share_one_plan(self):
        s = Session()
        result = s.submit({'text':'''def opaque(data):
            """Count ordered pairs where values are different.
            opaque([1,1]) == 0
            opaque([1,2,3]) == 6
            """'''})
        self.assertEqual(result['trace']['chosen']['checks'],'11')
        spec = dict(fields=['label'],intent='Count ordered unequal pairs',goal='number')
        spec['from'] = 'readings'
        table = s.submit({'world':{'observe':{'readings':[dict(label=x) for x in 'aabcb']},
                                  'relation':spec}})
        self.assertEqual(table['answer'],16)
        self.assertEqual(table['chosen']['steps'],result['trace']['chosen']['steps'])
        self.assertTrue(any(t['missing'] for t in table['trace']))

    def test_unresolved_group_does_not_fall_through(self):
        s = Session()
        result = s.submit({'text':'''def n(xs):
            """Count adjacent pairs where the left reading dominates.
            n([1,2]) == 1
            """'''})
        self.assertEqual(result['source'],'clarify-code')
        self.assertIn('unknown predicate', result['trace']['requirements']['unresolved'])
