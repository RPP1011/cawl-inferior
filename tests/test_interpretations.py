"""Competing readings must explain every example and keep the same obligations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.relational.algebra import FLAG, NUMBER, TEXT, seq
from rulelab.relational.search import candidates
from solve import Session


class OpenLayoutTests(unittest.TestCase):
    def test_layout_is_the_only_free_choice(self):
        for question,xs,outputs in (
                ('Count pairs whose sum is negative',[-3,5,-4,7],[1,2,0]),
                ('How many triples have an odd product?',[1,3,2,5],[1,6,0]),
                ('Count pairs whose mean is positive',[1,-5,3,4],[3,6,1]),
                ('Count pairs with an odd bitwise xor',[8,8,5,7],[4,8,1])):
            with self.subTest(question=question):
                plans = candidates(question,(seq(NUMBER),),NUMBER)
                self.assertEqual([p.binding for p in plans],['combinations','permutations','windows'])
                self.assertEqual(len({p.program.steps for p in plans}),1)
                self.assertEqual([p.program.run(xs) for p in plans],outputs)
                self.assertEqual([p.program.run([]) for p in plans],[0,0,0])
                self.assertEqual(candidates(question,(seq(NUMBER),),NUMBER,limit=2),[])

    def test_types_and_explicit_constraints_still_apply(self):
        plans = candidates('Any matching pairs?',(seq(TEXT),),FLAG)
        self.assertEqual([p.program.run(['ash','oak','ash']) for p in plans],[True,True,False])
        explicit, = candidates('Count adjacent pairs with an even sum',(seq(NUMBER),),NUMBER)
        self.assertEqual(explicit.program.run([3,5,7,2]),2)
        for text in ('Count pairs that oscillate','Count pairs whose sum and product are odd',
                     'Count triples with even values','Count ordered unordered pairs',
                     'Count pairs with an odd sum and a negative product'):
            self.assertFalse(candidates(text,(seq(NUMBER),),NUMBER),text)
        self.assertFalse(candidates('Count pairs with odd product',(seq(TEXT),),NUMBER))


def request(instruction,examples):
    lines = '\n'.join(f'    score({x!r}) == {y!r}' for x,y in examples)
    return {'text':f'def score(xs):\n    """{instruction}\n{lines}\n    """'}


class InterpretationTests(unittest.TestCase):
    def test_consequences_are_queryable_and_labels_choose_each_layout(self):
        xs = [3,2,3,1,4]
        for label,layout in [(4,'combinations'),(8,'permutations'),(1,'windows')]:
            session = Session()
            r = session.submit(request('Count pairs whose sum is even.',[(xs,label)]))
            self.assertEqual(r['source'],'code')
            trace = r['trace']
            self.assertEqual(trace['rulelab']['variable'],'layout')
            self.assertEqual(trace['chosen']['binding'],layout)
            self.assertEqual([p['predictions'] for p in trace['interpretations']],['4','8','1'])
            self.assertEqual(session.submit({'text':'Select layout from synthesis_goals'})['answer'],[layout])
            query = 'Select binding from synthesis_plans where status = contradicted'
            self.assertEqual(len(session.submit({'text':query})['answer']),2)

    def test_tie_generates_a_question_and_another_observation_resolves_it(self):
        session = Session()
        prompt = 'Count pairs whose sum is even.'
        cases = [([1,2],0)]
        reply = session.submit(request(prompt,cases))
        self.assertEqual(reply['source'],'clarify-code')
        votes = reply['trace']['review']['disagreement']
        self.assertEqual({p['prediction'] for p in votes},{'1','2','0'})
        self.assertTrue(all(not p['labeled'] for p in votes))
        self.assertIn('score([1, 0, 1])',reply['answer'])
        self.assertEqual(session.world.tables['synthesis_goals'].rows[0]['unresolved'],'layout')
        self.assertIn('assert score',reply['answer'])
        before = session.world
        with self.assertRaises(ValueError):
            session.submit({'text':'assert score([1, 0, 1]) == False'})
        self.assertIs(session.world,before)
        reply = session.submit({'text':'assert score([1, 0, 1]) == 0'})
        self.assertEqual(reply['trace']['chosen']['binding'],'windows')
        self.assertEqual(reply['trace']['chosen']['checks'],'11')
        self.assertFalse(session.world.tables['synthesis_disagreements'].rows)
        self.assertNotIn('signature',session.world.tables['synthesis_goals'].rows[0])

    def test_probe_assertion_requires_the_exact_active_call(self):
        for answer in ('assert other([1, 0, 1]) == 2','assert score([1, 2, 3]) == 2'):
            session = Session()
            session.submit(request('Count pairs whose sum is even.',[([1,2],0)]))
            reply = session.submit({'text':answer})
            self.assertNotIn('variable',reply['trace']['rulelab'])
            self.assertEqual(reply['trace']['examples'],1)

    def test_partial_evaluation_is_not_disproof(self):
        # 46*45 permutations exceed the limit, but 1035 combinations fit.
        r = Session().submit(request('Count pairs.',[(list(range(46)),1035)]))
        self.assertEqual(r['source'],'clarify-code')
        self.assertEqual([p['status'] for p in r['trace']['interpretations']],
                         ['supported','unresolved','contradicted'])
        self.assertNotIn('chosen',r['trace'])

    def test_no_match_or_unknown_predicate_cannot_escape_the_goal(self):
        for prompt in ('Count matching pairs.','Count pairs whose elements oscillate.'):
            r = Session().submit(request(prompt,[([2,4,6],3)]))
            self.assertEqual(r['source'],'clarify-code')
            self.assertNotIn('chosen',r['trace'])

    def test_observation_alone_does_not_label_a_branch(self):
        intent = 'Count pairs whose product is negative.'
        s = Session()
        table = s.submit({'world':{'observe':{'data':[{'v':x} for x in [3,-1,2,6]]},
                          'relation':{'from':'data','fields':['v'],'intent':intent,'goal':'number'}}})
        self.assertIsNone(table['answer'])
        self.assertEqual([p['predictions'] for p in table['trace']],['3','6','2'])
        self.assertEqual({p['status'] for p in table['trace']},{'unresolved'})
        code = s.submit(request(intent,[([3,-1,2,6],6)]))
        self.assertEqual(code['trace']['chosen']['steps'],table['trace'][1]['steps'])
        self.assertNotIn('synthesis_plans',Session().world.tables)

    def test_session_grammar_supplies_both_operations(self):
        q = request('Count pairs whose voto is zill.',[([3,-1,2,6],6)])
        session = Session()
        self.assertTrue(session.submit({'teach':[['voto','product'],['zill','negative']]})['accepted'])
        trace = session.submit(q)['trace']
        self.assertEqual(trace['rulelab']['taught'],['voto','zill'])
        self.assertEqual(trace['chosen']['binding'],'permutations')
        self.assertEqual(Session().submit(q)['source'],'clarify-code')

    def test_order_uses_the_same_observation_and_selection_path(self):
        instruction = 'Running maximum running sum.'
        xs = [3,-1,2]
        session = Session()
        table = session.submit({'world':{'observe':{'data':[{'v':x} for x in xs]},
                    'relation':{'from':'data','fields':['v'],'intent':instruction,'goal':'sequence'}}})
        self.assertIsNone(table['answer'])
        self.assertEqual(table['rulelab']['variable'],'order')
        for index,expected in enumerate(([3,6,9],[3,3,4])):
            result = session.submit(request(instruction,[(xs,expected)]))
            trace = result['trace']
            self.assertEqual(result['source'],'code')
            self.assertEqual(trace['rulelab']['choices'],table['rulelab']['choices'])
            self.assertEqual(trace['chosen']['binding'],table['trace'][index]['binding'])
            self.assertEqual(trace['review']['obligations'][-1]['expression'],trace['chosen']['binding'])
            self.assertEqual(session.submit({'text':'Select order from synthesis_goals'})['answer'],
                             [trace['chosen']['binding']])
        tied = session.submit(request(instruction,[([1,1,1],[1,2,3])]))
        self.assertEqual(tied['source'],'clarify-code')
        self.assertEqual(len(tied['trace']['review']['disagreement']),2)
        self.assertIn('order',session.world.tables['synthesis_goals'].rows[0]['unresolved'])

    def test_explicit_order_and_budget_are_respected(self):
        session = Session()
        fixed = session.submit(request('Running sum then running maximum.',[([3,-1,2],[3,3,4])]))
        self.assertNotIn('variable',fixed['trace']['rulelab'])
        prompt = 'Running sum running maximum running product running minimum.'
        limited = session.submit(request(prompt,[([1],[1])]))
        self.assertEqual(limited['source'],'clarify-code')
        self.assertEqual(limited['trace']['encoding']['route'],'order limit')
        self.assertFalse(limited['trace']['interpretations'])
