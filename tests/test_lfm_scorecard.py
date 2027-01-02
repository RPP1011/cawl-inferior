"""Synthetic scores exercise the comparison gate without claiming model results."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from lfm_scorecard import scorecard


def fixture():
    def run(score):
        return dict(scored=10, score=score, protocol_sha256='a'*64, evidence='fixture')
    rows = scorecard()['rows']
    results = [dict(id=name, expected=10, full_split=True, split=r.get('split') or 'test',
                    unit=r['unit'], cawl=run(r['published']+1), lfm=run(r['published']))
               for name, r in rows.items() if 'children' not in r]
    return dict(baseline='LiquidAI/LFM2-VL-3B', cawl_revision='a', lfm_revision='b', results=results)


class ScorecardTests(unittest.TestCase):
    def test_no_results(self):
        report = scorecard()
        self.assertEqual((report['required'], report['wins']), (35, 0))
        self.assertEqual(report['rows']['mme']['published'], 2050.90)
        self.assertTrue(report['rows']['gpqa']['approximate'])
        self.assertFalse(report['passed'])

    def test_all_targets_and_derived_averages(self):
        data = fixture()
        self.assertTrue(scorecard(data)['passed'])
        row = next(r for r in data['results'] if r['id']=='mmmb_ja')
        row['cawl']['score'] = row['lfm']['score']
        report = scorecard(data)
        self.assertFalse(report['passed'])
        self.assertEqual(report['wins'], 34)
        self.assertTrue(report['rows']['mmmb_mean']['win'])
        self.assertFalse(report['rows']['mmmb_ja']['win'])
        data['results'].remove(row)
        self.assertEqual(scorecard(data)['wins'], 33)

    def test_both_thresholds_must_be_beaten(self):
        data = fixture()
        row = data['results'][0]
        for cawl, lfm in [(58, 59), (57, 56), (58, 58)]:
            row['cawl']['score'], row['lfm']['score'] = cawl, lfm
            self.assertFalse(scorecard(data)['passed'])

    def test_incomplete_comparisons(self):
        data = fixture()
        a,b,c,d,e = data['results'][:5]
        a['lfm']['protocol_sha256'] = 'b'*64
        b['split'] = 'test'
        c['cawl']['scored'] -= 1
        d.pop('lfm')
        e['full_split'] = False
        report = scorecard(data)
        self.assertEqual([report['rows'][r['id']]['status'] for r in [a,b,c,d,e]],
                         ['unmatched', 'unmatched', 'partial', 'unpaired', 'partial'])
        self.assertTrue(report['rows']['mme']['over_published'])
        self.assertEqual(report['wins'], 30)

    def test_malformed_results(self):
        for score in (True, -1, float('nan'), 101):
            data = fixture()
            data['results'][0]['cawl']['score'] = score
            with self.assertRaises(ValueError):
                scorecard(data)
        for name in ('mmmb_mean', 'unknown', 'mmstar'):
            data = fixture()
            data['results'].append(dict(data['results'][0], id=name))
            with self.assertRaises(ValueError):
                scorecard(data)
