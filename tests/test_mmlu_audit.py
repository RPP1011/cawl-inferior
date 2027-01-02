"""Development controls are distinct from the benchmark and never enter its score."""
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import mmlu_audit as audit


class MMLUAudit(unittest.TestCase):
    def test_stages_and_position_control(self):
        rows = [
            ('What is 12 + 5?', ['17','9','14','15'], 0),
            ('What is 12 + 5?', ['17','17','14','15'], 0),
            ('Which compass direction is opposite east?', ['north','west','south','east'], 1)
        ]
        prior = sys.getprofile()
        report = audit.audit(rows, selected={})
        self.assertIs(sys.getprofile(),prior)
        self.assertEqual(report['outcomes'],dict(correct=1,abstain=2))
        self.assertEqual(report['stages'],dict(selected=1,unmatched_value=1,no_program=1))
        self.assertEqual(report['left_rotation']['consistent'],3)
        self.assertEqual(report['left_rotation']['outcomes'],report['outcomes'])
        self.assertEqual(report['requests_entering_function']['rulelab.language.reading.choose'],2)

    def test_wire_mismatch_is_visible(self):
        rows = [('12 + 5 =',['17','18'],0)]
        with patch.object(audit,'cli',return_value=[dict(response={},plan=[])]):
            with self.assertRaisesRegex(ValueError,'CLI and direct'):
                audit.audit(rows,selected={})

    def test_control_does_not_replace_original(self):
        rows = [('8 + 3 =',['11','11','7','1'],0)]
        with patch.object(audit,'control',return_value=('8 + 3 =',['11','8','7','1'])):
            report = audit.audit(rows,selected={0:'changed'})
        self.assertEqual(report['outcomes'],dict(abstain=1))
        self.assertEqual(report['development_cases'][0]['control_grade'],'correct')
        self.assertEqual(rows[0][1][1],'11')

    def test_record_totals_and_digest(self):
        root = ROOT/'benchmarks/lfm2-vl'
        source = json.loads((root/'mmlu-diagnostic.json').read_text())
        record = json.loads((root/'mmlu-audit.json').read_text())
        for key in ('count','dataset_sha256','outcomes','predictions_sha256'):
            self.assertEqual(record[key],source[key])
        self.assertEqual(sum(row['count'] for row in record['breakdown']),source['count'])
        self.assertEqual(sum(record['stages'].values()),source['count'])
        self.assertEqual(record['left_rotation']['consistent'],source['count'])
