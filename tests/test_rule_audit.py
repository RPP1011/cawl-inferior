"""Explanations must use the ordinary language gate and private, verified replays."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.inspection import current
from rulelab.planner import Planner
from rulelab.relational import ontology
from rulelab.rule_audit import MAX_CASES
from solve import Session
from world_data import RULE_AUDIT, Unknown


COINS = 'I see two coins. You own a bird. How many coins do I see?'


class RuleAudit(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def explain(self,text,**extra):
        return self.s.submit(dict(world=dict(explain=dict(text=text,**extra))))

    def rows(self,name):
        return self.s.submit(dict(world=dict(collection=name)))['rows']

    def test_answers_match_and_replay_is_not_counted(self):
        ordinary = self.s.submit(dict(text=COINS))
        plan = self.s.last_plan
        result = self.explain(COINS)
        audit = result.pop('explanation')
        self.assertEqual(result,ordinary)
        self.assertEqual(audit['plan'],plan)
        self.assertEqual([s['op'] for s in self.s.last_plan],['explain','record_rules'])
        apps = self.rows('rule_applications')
        self.assertEqual([r['step'] for r in apps],list(range(1,audit['applications']+1)))
        self.assertEqual([r['input'] for r in apps if r['rule']=='scope.0.1'],['i see','you own'])
        self.assertEqual({r['rule'] for r in apps},{r['rule'] for r in audit['effects']})
        self.assertEqual(self.rows('rule_effects'),audit['effects'])
        audit['effects'][0]['answer'] = 999
        self.assertEqual(self.rows('rule_effects')[0]['answer'],2)
        self.assertEqual(self.s.submit(dict(text=COINS)),ordinary)
        self.assertFalse(self.s.world.reports)
        self.assertFalse(self.s.world.tables)
        self.assertIsNone(self.s.world.last)
        self.assertIsNone(current.get())

    def test_options_support_and_case_queries(self):
        options = ['1','2','3']
        expected = self.s.submit(dict(question=COINS,options=options))
        result = self.explain(COINS,options=options)
        result.pop('explanation')
        self.assertEqual(result,expected)
        self.assertEqual(result['index'],1)
        catalog = self.rows('rule_catalog')
        examples = self.rows('rule_examples')
        self.explain(COINS)
        self.assertEqual(self.rows('rule_catalog'),catalog)
        self.assertEqual(self.rows('rule_examples'),examples)
        self.assertTrue(any(r['input']=='i see' and r['target']=='observes speaker' for r in examples))
        for q,expected in [
                ('Select expression from rule_catalog where rule = scope.0.1',['$2 $1']),
                ('Select case from rule_effects where rule = scope.0.1 and changed = true',[1,2])]:
            self.assertEqual(self.s.submit(dict(text=q))['answer'],expected)

    @unittest.skipUnless(ontology.available(),'Requires the optional WordNet links')
    def test_observed_rule_can_be_necessary_or_irrelevant(self):
        query = 'I see two field mice and a rat. How many rodents do I see?'
        other = 'I see two field mice and one bird. How many birds do I see?'
        self.assertEqual(self.s.submit(dict(text=query))['answer'],3)  # warm the phrase cache
        self.explain(query)
        self.explain(other)
        effects = [r for r in self.rows('rule_effects') if r['rule']=='noun.0.1']
        self.assertEqual([(r['case'],r['answer'],r['alternative'],r['changed']) for r in effects],
                         [(1,3,None,True),(2,1,1,False)])
        self.assertEqual(self.s.submit(dict(text=query))['answer'],3)
        self.assertEqual(self.explain('I see two salmon and a spoon. How many fish do I see?')['answer'],2)
        candidates = [r for r in self.rows('rule_applications') if r['case']==3 and r['rule']=='sense.select']
        self.assertEqual({r['decision'] for r in candidates},{'accepted','rejected'})
        self.assertTrue(all(r['failed'] for r in candidates if r['decision']=='rejected'))

    def test_notebook_uses_live_rules_and_preserves_the_original(self):
        request = {'world':{'explain':{'run':'zup twice'}}}
        with self.assertRaises(ValueError):
            self.s.submit(request)
        with self.assertRaises(ValueError):
            self.s.submit({'world':{'explain':{'run':'zup twice','options':['B','R']}}})
        self.s.submit({'teach':[['dax','R'],['zup','B'],['dax twice','R R']]})
        grammar = self.s.notebook.g
        reply = self.s.submit(request)
        effect, = reply.pop('explanation')['effects']
        self.assertEqual((effect['answer'],effect['alternative'],effect['changed']),('B B',None,True))
        self.assertEqual(reply,self.s.submit({'run':'zup twice'}))
        self.assertIs(self.s.notebook.g,grammar)
        self.assertEqual(self.rows('rule_catalog')[0]['expression'],'$1 $1')
        self.assertEqual(self.rows('rule_examples')[0]['source'],'/rules/2')
        self.assertEqual(self.rows('rule_applications')[0]['output'],'B B')
        self.s.submit({'teach':[['dax','R'],['zup','B'],['dax twice','R R R']]})
        self.assertFalse(self.s.world.rule_audit)
        self.assertEqual(self.s.submit(request)['answer'],'B B B')

    def test_history_is_bounded_and_expires_with_evidence(self):
        self.explain(COINS)
        for i in range(MAX_CASES):
            self.assertFalse(self.explain('1 + 2')['explanation']['effects'])
        self.assertEqual([r['case'] for r in self.rows('rule_cases')],list(range(2,MAX_CASES+2)))
        for name in RULE_AUDIT:
            if name!='rule_cases':
                self.assertEqual(self.rows(name),[])
            with self.assertRaises(Unknown):
                Session().submit(dict(world=dict(collection=name)))
        self.assertEqual(self.s.world.revision,0)
        self.s.submit(dict(world=dict(facts='I see two coins.')))
        self.assertFalse(self.s.world.rule_audit)
        result = self.explain('How many coins do I see?')
        self.assertEqual(result['answer'],2)
        self.assertEqual(result['explanation']['case'],1)
        self.assertEqual(result['explanation']['revision'],1)
        self.s.submit(dict(world=dict(clear=True)))
        with self.assertRaises(Unknown):
            self.rows('rule_cases')

    def test_invalid_and_forged_data_cannot_be_published(self):
        before = self.s.world
        for spec in [None,{},'text',dict(text=' '),dict(text='x'*513),dict(text='q',options=['x']),
                     dict(text=COINS,rule='scope.0.1'),dict(text='Select answer from rule_cases')]:
            with self.subTest(spec=spec),self.assertRaises(ValueError):
                self.s.submit(dict(world=dict(explain=spec,facts='I see a cup.')))
        for name in RULE_AUDIT:
            with self.assertRaises(ValueError):
                self.s.submit(dict(world=dict(observe={name:[dict(rule='invalid')]})))
        with self.assertRaises(ValueError):
            self.s.submit(dict(world=dict(explain=dict(text=COINS),question='Where is the bird?')))
        with patch.object(Planner,'resolve',return_value=dict(answer=99,derivation=dict(kind='records'))), \
                self.assertRaises(ValueError):
            self.s.submit(dict(world=dict(explain=dict(text=COINS),facts='I see a cup.')))
        self.assertIs(self.s.world,before)
        self.assertFalse(before.rule_audit)
        self.assertIsNone(current.get())

    def test_replay_failure_keeps_last_successful_case(self):
        self.explain(COINS)
        before = self.s.world
        original = Planner.resolve
        def tamper(planner,bound):
            if current.get().without:
                return dict(answer=99,derivation=dict(kind='records'))
            return original(planner,bound)
        with patch.object(Planner,'resolve',tamper),self.assertRaises(ValueError):
            self.explain(COINS)
        self.assertIs(self.s.world,before)
        self.assertEqual(len(self.rows('rule_cases')),1)
        self.assertIsNone(current.get())
