"""Change the demonstrations, keeping the evaluator and world schema fixed."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.language import roles
from rulelab.language.roles import Roles, Scope
from solve import Session


class Learning(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(roles.__file__).with_name('perspective.json').read_text())

    def test_new_verb_recombines_with_unseen_subject_and_question(self):
        text = 'does tess think that jo inspects'.split()
        self.assertTrue(roles.roles().scope(text)[1])
        self.data['heads'].extend([['omar inspects','observes','omar',''],
                                   ['lena inspects','observes','lena','']])
        self.assertEqual(Roles(self.data).scope(text),(Scope('observes','jo','tess'),[]))

    def test_projection_depends_on_observed_world_records(self):
        text = 'does bo believe that rae owns'
        self.assertEqual(roles.roles().read(text),Scope('owns','rae','bo'))
        for row in self.data['joined']:
            row[2] = row[3]
        self.data['support'].append(['i think you see','i see',False])
        self.assertEqual(Roles(self.data).read(text),Scope('owns','bo','bo'))

    def test_no_guess_between_equally_good_keys(self):
        self.data['support'].remove(['i see','i own',False])
        with self.assertRaisesRegex(ValueError,'contrasts'):
            Roles(self.data)

    def test_change_the_support_relationship(self):
        self.data['support'].remove(['i see','i own',False])
        self.data['support'].append(['i see','i own',True])
        query,report = Scope('owns','fay'),Scope('observes','fay')
        self.assertFalse(roles.roles().accepts(query,report))
        self.assertTrue(Roles(self.data).accepts(query,report))

    def test_bound_program_uses_learned_reductions(self):
        text = 'I see eight sails. You see three sails. How many sails are there?'
        self.data['observed_union'].append([[3,1,6],[6,10]])
        for fn in (max,min):
            for counts,interval in self.data['observed_union']:
                interval[0] = fn(counts)
            learned = Roles(self.data)
            with patch('rulelab.language.inventory.roles',return_value=learned):
                result = Session().submit({'text':text})
                self.assertIsNone(result['answer'])
                self.assertEqual(result['observed_union']['lower'],fn(8,3))
                self.assertEqual(result['observed_union']['upper'],11)

    def test_bound_evidence_does_not_leak(self):
        model = roles.roles()
        self.assertTrue(model.can_bound(Scope('exists'),Scope('observes','fay')))
        for report in [Scope('owns','fay'),Scope('observes','fay','bo')]:
            self.assertFalse(model.can_bound(Scope('exists'),report))
        self.assertFalse(model.can_bound(Scope('exists','','bo'),Scope('observes','fay')))

    def test_missing_composition(self):
        self.data['joined'].clear()
        with self.assertRaises(ValueError):
            Roles(self.data)

    def test_path_order_follows_contrasts_and_extends_to_longer_chains(self):
        text = 'does kim think that bo believes that kim thinks jo believes you see'
        actual = roles.roles().read(text)
        self.assertEqual(actual,Scope('observes','listener','kim > bo > kim > jo'))
        for row in self.data['joined']:
            row[3] = ' > '.join(reversed(row[3].split(' > ')))
        reversed_roles = Roles(self.data)
        self.assertEqual(reversed_roles.read(text),Scope('observes','listener','jo > kim > bo > kim'))

    def test_absent_transition_cannot_discard_a_believer(self):
        self.data['joined'] = [row for row in self.data['joined'] if ' > ' not in row[3]]
        model = Roles(self.data)
        self.assertEqual(model.read('kim thinks jo owns'),Scope('owns','jo','kim'))
        with self.assertRaisesRegex(ValueError,'transition'):
            model.read('kim thinks bo thinks jo owns')

    def test_inconsistent_path_order_cannot_be_learned(self):
        self.data['joined'][-1][3] = self.data['joined'][-2][3]
        with self.assertRaisesRegex(ValueError,'contrasts'):
            Roles(self.data)

    def test_marker_restrictions_are_learned(self):
        self.assertIsNone(roles.roles().scope('can bo own'.split()))
        self.data['forms'].append(['can i own','owns','speaker',''])
        self.assertEqual(Roles(self.data).read('can bo own'),Scope('owns','bo'))


if __name__=='__main__':
    unittest.main()
