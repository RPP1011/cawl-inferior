"""Keep model inputs, measured outcomes and scorecard evidence consistent."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from lfm_scorecard import scorecard
from mmlu_diagnostic import grade, DIGEST


class PublicDiagnostic(unittest.TestCase):
    def test_grading_checks_both_index_and_response(self):
        choices = ['A', 'B', 'C', 'D']
        for reply, expected in [
            ({'answer': 'B', 'index': 1}, 'correct'),
            ({'answer': 'A', 'index': 0}, 'wrong'),
            ({'answer': None}, 'abstain'),
            ({'answer': 'C', 'index': 1}, 'invalid'),
            ({'answer': 'B', 'index': True}, 'invalid'),
            ({'error': 'invalid'}, 'error'),
        ]:
            self.assertEqual(grade(reply, choices, 1), expected)

    def test_unpaired_record_and_denominator(self):
        base = ROOT/'benchmarks/lfm2-vl'
        data = json.loads((base/'diagnostic.json').read_text())
        run = data['results'][0]['cawl']
        protocol = (base/'mmlu-protocol.json').read_bytes()
        self.assertEqual(json.loads(protocol)['sha256'], DIGEST)
        self.assertEqual(hashlib.sha256(protocol).hexdigest(), run['protocol_sha256'])
        result = json.loads((ROOT/run['evidence']).read_text())
        self.assertEqual(result['dataset_sha256'], DIGEST)
        self.assertEqual(sum(result['routes'].values()), run['scored'])
        self.assertEqual(sum(result['outcomes'].values()), run['scored'])
        self.assertEqual(sum(sum(v.values()) for v in result['subjects'].values()), run['scored'])
        self.assertEqual(run['score'], 100*(result['outcomes']['correct']/run['scored']))
        report = scorecard(data)
        self.assertEqual(report['rows']['mmlu']['status'], 'unpaired')
        self.assertFalse(report['passed'])
