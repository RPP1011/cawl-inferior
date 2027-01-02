"""Rule evidence must reflect actual decisions and stay local to each replay."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))

import reason
from rulelab.inspection import current, inspect_rules
from rulelab.language.categories import referent
from rulelab.language.nouns import nouns
from rulelab.language.perspective import Group
from rulelab.language.references import antecedents
from rulelab.language.roles import Scope, roles
from rulelab.relational import ontology, senses
from world_data import Table


class RuleInspectionTests(unittest.TestCase):
    def test_reductions_decode_positions_and_distinguish_direct_lessons(self):
        words = 'boxes of field mice'.split()
        original,observed = [],[]
        self.assertEqual(nouns().head(words,original),0)
        with inspect_rules() as audit:
            self.assertEqual(nouns().head(words,observed),0)
            with inspect_rules(without='noun.0.of.1',record=False) as ablation:
                self.assertIsNone(nouns().head(words))
            self.assertFalse(ablation.applications)
            self.assertIs(current.get(),audit)
        self.assertIsNone(current.get())
        self.assertEqual(original,observed)
        self.assertEqual([r['output'] for r in audit.applications],['mice','boxes'])
        self.assertEqual(audit.catalog[0]['support'],nouns().heads.support[(0,1)])
        self.assertEqual([r['input'] for r in audit.examples
                          if r['rule']=='noun.0.1' and r['split']=='examples'],
                         ['river banks','garden tools'])
        self.assertTrue(any(r['split']=='composition' for r in audit.examples))
        self.assertEqual(nouns().head(words),0)

    def test_compound_cache_does_not_bypass_or_keep_an_intervention(self):
        mock = (('field mouse','noun','111',1,'a rodent'),)
        def entries(key):
            return mock if key=='field mouse' else ()
        reason.senses.cache_clear()
        self.addCleanup(reason.senses.cache_clear)
        with patch.object(reason,'_entries',side_effect=entries), \
                patch.object(reason,'dictionary_available',return_value=True):
            self.assertEqual(reason.senses('field mice'),mock)
            with inspect_rules() as audit:
                self.assertEqual(reason.senses('field mice'),mock)
            self.assertEqual(audit.applications[0]['rule'],'noun.0.1')
            with inspect_rules(without='noun.0.1'):
                self.assertFalse(reason.senses('field mice'))
                self.assertFalse(reason.senses('field_mice'))
            self.assertEqual(reason.senses('field_mice'),mock)

    def test_real_unit_and_reference_projections(self):
        group = Group(2,'','sheet of wool','sheets of wool')
        with patch.object(ontology,'senses',side_effect=lambda s: ('noun:1',) if s=='wool' else ()):
            with inspect_rules() as audit:
                self.assertEqual(referent(group),('wool',('noun:1',)))
            self.assertEqual(audit.applications[0]['output'],'2 wool')
            with inspect_rules(without='unit.0.sheet_of.1'):
                self.assertEqual(referent(group),(group.item,()))
        args = (['visited'],['and','sent','her','a','hat'],('pilot','editor'))
        with inspect_rules() as audit:
            self.assertEqual(list(antecedents().projections(*args)),[('and sent',(1,))])
        self.assertEqual(audit.applications[0]['output'],'editor')
        with inspect_rules(without='reference.0.1.and_sent'):
            self.assertFalse(list(antecedents().projections(*args)))

    def test_cold_role_training_is_never_instrumented_or_suppressed(self):
        roles.cache_clear()
        with inspect_rules(without='scope.0.1') as audit:
            self.assertIsNone(roles().scope(['i','see']))
        self.assertFalse(audit.applications)
        with inspect_rules() as audit:
            requested = roles().read('i think you see')
            self.assertEqual(requested,Scope('observes','listener','speaker'))
            self.assertTrue(roles().accepts(requested,requested))
            self.assertFalse(roles().accepts(requested,Scope('observes','speaker','speaker')))
        self.assertEqual([r['rule'] for r in audit.applications],
                         ['scope.0.1','scope.0.1','scope.compose','scope.support','scope.support'])
        self.assertEqual(audit.applications[-1]['failed'],'agent')
        with self.assertRaisesRegex(ValueError,'Withheld scope.compose'):
            with inspect_rules(without='scope.compose'):
                roles().read('i think you see')
        self.assertIsNone(current.get())
        self.assertEqual(roles().read('i think you see'),requested)

    def test_predicate_arguments_rejections_and_check_labels(self):
        matches = {'one':(1,('x','y','one')),'two':(3,('z','two'))}
        args = (matches,tuple(matches),dict(referent='sample'),'category')
        with patch.object(ontology,'evidence',return_value={}):
            with inspect_rules() as audit:
                self.assertEqual(senses.select(*args),'one')
                audit.record = False
                self.assertEqual(senses.select(*args),'one')
            with inspect_rules(without='sense.select'):
                with self.assertRaisesRegex(ValueError,'Withheld sense.select'):
                    senses.select(*args)
        yes,no = audit.applications
        self.assertEqual(yes['decision'],'accepted')
        self.assertEqual(no['decision'],'rejected')
        self.assertEqual(no['features'],'[3, 2, 1, 2]')
        self.assertIn('arg4',no['failed'])
        self.assertEqual({r['split'] for r in audit.examples},{'examples','checks'})
        self.assertEqual(audit.catalog[0]['support'],len(senses.lessons()['select']['examples']))
        for rows in (audit.catalog,audit.examples,audit.applications):
            Table.observe('audit',rows,'test')

    def test_rejected_exclusion_remains_inspectable(self):
        with patch.object(senses,'exclusion',return_value=((1,2,1),'metal')):
            with inspect_rules() as audit:
                with self.assertRaisesRegex(ValueError,'Definitions share metal'):
                    senses.exclude('sample','category','one',{})
        row, = audit.applications
        self.assertEqual(row['rule'],'sense.exclude')
        self.assertEqual(row['decision'],'rejected')
        self.assertEqual(row['failed'],senses.policy('exclude').root.describe())
