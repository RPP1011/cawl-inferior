"""Offline contracts for the OCR and infographic grading harness."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from lfm_ocr import MATH, evaluate, grade


class OCRDiagnostic(unittest.TestCase):
    def test_infovqa_normalizes_and_includes_threshold(self):
        self.assertEqual(grade(None, ['wrong', 'West  Wing'], 'WEST wing'), 1)
        self.assertEqual(grade(None, ['bc'], 'ac'), .5)
        self.assertEqual(grade(None, ['bcd'], 'ace'), 0)
        self.assertEqual(grade(None, ['a'], None), 0)

    def test_ocrbench_uses_references_and_math_is_case_sensitive(self):
        self.assertEqual(grade('word', ['bad', 'A B'], 'Sign: a\nb'), 1)
        self.assertEqual(grade(MATH, ['X Y'], 'XY'), 1)
        self.assertEqual(grade(MATH, ['X Y'], 'xy'), 0)
        self.assertEqual(grade('word', ['None'], None), 0)

    def test_diagnostic_substring_never_supplies_a_result(self):
        scene = dict(origin='ocr', instances=[dict(concept='Park', position=[3,4])])
        inputs = [('i', 'Which sign?', scene), ('i', 'What sign?', scene)]
        predictions = [(('world', None), ('world', None))] * len(inputs)
        report = evaluate(inputs, predictions, [('word', ['park']), ('word', ['lake'])])
        self.assertEqual(report['images'], 1)
        self.assertEqual(report['reader_by_question']['reference_substring'], 1)
        self.assertEqual(report['points'], 0)
        self.assertEqual(report['outcomes'], {'abstained': 2})
        self.assertEqual(report['empty_scene']['different_answer'], 0)
