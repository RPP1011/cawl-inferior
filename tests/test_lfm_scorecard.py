"""Synthetic scores exercise the comparison gate without claiming model results."""
import hashlib
import json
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

    def test_published_only_keeps_strict_default_and_no_fake_revision(self):
        data = fixture()
        del data['lfm_revision']
        for row in data['results']:
            del row['lfm']
            row['matches_published'] = True
        with self.assertRaises(ValueError):
            scorecard(data)
        summary = scorecard(data, published_only=True)
        self.assertIsNone(summary['lfm_revision'])
        self.assertTrue(summary['passed'])
        self.assertNotIn('over_paired', summary['rows']['mmstar'])
        data['results'][0]['cawl']['score'] = 57.73
        self.assertFalse(scorecard(data, published_only=True)['passed'])

    def test_published_only_rejects_protocol_gaps_and_omitted_languages(self):
        data = fixture()
        report = scorecard(data, published_only=True)
        self.assertEqual(report['wins'], 0)
        self.assertEqual(report['rows']['mmlu']['status'], 'diagnostic')
        for row in data['results']:
            row['matches_published'] = True
        data['results'][1]['split'] = 'test'
        data['results'][2]['full_split'] = False
        data['results'][-1].pop('matches_published')
        report = scorecard(data, published_only=True)
        self.assertEqual(report['wins'], 31)
        self.assertEqual(report['rows']['mmmb_mean']['status'], 'incomplete')

    def test_recorded_language_denominators_and_protocols(self):
        root = Path(__file__).resolve().parents[1]
        base = root/'benchmarks/lfm2-vl'
        data = json.loads((base/'run-language.json').read_text())
        report = scorecard(data, published_only=True)
        self.assertEqual(report['wins'], 0)
        for entry in data['results']:
            key, run = entry['id'], entry['cawl']
            name = 'mmlu-protocol.json' if key=='mmlu' else f'run-{key}-protocol.json'
            protocol = (base/name).read_bytes()
            self.assertEqual(hashlib.sha256(protocol).hexdigest(), run['protocol_sha256'])
            record = json.loads((root/run['evidence']).read_text())
            self.assertAlmostEqual(run['score'], 100*record['accuracy'])
            self.assertEqual(report['rows'][key]['status'], 'diagnostic')
            if key=='mmmlu':
                rows = record['languages']
                self.assertEqual(len(rows), 7)
                self.assertEqual({k:v['dataset_sha256'] for k,v in rows.items()}, json.loads(protocol)['sha256'])
                parts = list(rows.values())
            else:
                self.assertEqual(json.loads(protocol)['sha256'], record['dataset_sha256'])
                parts = [record]
            self.assertEqual(sum(r['count'] for r in parts), run['scored'])
            for part in parts:
                self.assertEqual(sum(part['outcomes'].values()), part['count'])
                self.assertEqual(sum(part['routes'].values()), part['count'])
                self.assertAlmostEqual(part['accuracy'], part['outcomes'].get('correct', 0)/part['count'])
