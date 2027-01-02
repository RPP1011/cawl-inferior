"""Changing demonstrations must change live decisions, with WordNet held fixed."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from rulelab.relational import ontology, senses
from solve import Session


def lessons():
    return json.loads((ROOT/'src/rulelab/relational/sense_lessons.json').read_text())


class SensePolicy(unittest.TestCase):
    def test_label_intervention(self):
        data = lessons()['select']
        # Make the four disputed examples acceptable without editing any path.
        for row in data['examples']:
            if row[:2] in (['mouse','artifact'],['boxer','animal'],['file','group'],['palm','plant']):
                row[2] = row[3][0][1]
        changed = senses.learn('select',data)
        self.assertFalse(senses.policy('select').run(7,3,4,1))
        self.assertTrue(changed.run(7,3,4,1))
        self.assertFalse(changed.run(7,3,5,1))

    def test_independent_contrasts_for_competing_senses(self):
        for omit in (('chicken',),('trout',),('chicken','trout')):
            data = lessons()['select']
            data['examples'] = [r for r in data['examples'] if r[0] not in omit]
            if len(omit)==1:
                self.assertEqual(senses.learn('select',data).root,senses.policy('select').root)
            else:
                with self.assertRaisesRegex(ValueError,'ambiguous'):
                    senses.learn('select',data)

    def test_exclusion_contrasts_change_the_decision(self):
        data = lessons()['exclude']
        for row in data['examples']:
            if row[0] in ('shrub','axe'):
                row[2] = True
        changed = senses.learn('exclude',data)
        self.assertFalse(senses.policy('exclude').run(1,5,1))
        self.assertTrue(changed.run(1,5,1))
        self.assertFalse(changed.run(2,5,1))

    def test_missing_contrasts_and_unavailable_policy(self):
        data = lessons()['select']
        data['examples'] = []
        with self.assertRaises(ValueError):
            senses.learn('select',data)
        with patch.object(senses,'policy',side_effect=ValueError('No policy')):
            with self.assertRaisesRegex(ValueError,'No policy'):
                senses.select({'a':(1,('b','a'))},('a',),{})

    @unittest.skipUnless(ontology.available(),'Requires the optional WordNet links')
    def test_observations_reproduce_from_index(self):
        for name,sets in lessons().items():
            for rows in sets.values():
                for noun,target,_,recorded in rows:
                    targets = ontology.senses(target)
                    matches = ontology.classifications(ontology.senses(noun),targets)
                    if name=='select':
                        observed = [list(row) for row in senses.candidates(matches,targets)]
                    else:
                        self.assertFalse(matches)
                        observed = list(senses.exclusion(noun,target,targets[0])[0])
                    self.assertEqual(observed,recorded,(noun,target))

    @unittest.skipUnless(ontology.available(),'Requires the optional WordNet links')
    def test_world_replays_selected_and_excluded_senses(self):
        query = dict(text='I see two salmon and a spoon. How many fish do I see?')
        s = Session()
        result = s.submit(query)
        self.assertEqual(result['answer'],2)
        yes,no = result['derivation']['observations']
        self.assertEqual(len(json.loads(yes['candidates'])),2)
        self.assertEqual(yes['target_rank'],1)
        self.assertEqual(yes['selection_rule'],senses.policy('select').root.describe())
        self.assertEqual(no['exclusion_rule'],senses.policy('exclude').root.describe())
        self.assertNotIn('typed_inventory',s.world.tables)
        with patch.object(senses,'policy',side_effect=ValueError('No policy')):
            self.assertIsNone(s.submit(query)['answer'])
            self.assertEqual(s.submit(dict(text='I see two salmon. How many salmon do I see?'))['answer'],2)
