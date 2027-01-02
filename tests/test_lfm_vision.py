"""Synthetic controls for pixel input separation, unsupported rows and choice keys."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from lfm_vision import blank, choice_control, grade, infer, pixels, prompt


class VisionTrial(unittest.TestCase):
    def test_image_only_and_explicit_multiple_images(self):
        row = dict(image_1=dict(bytes=b'first', path='hidden'), image_2=dict(bytes=b'second'),
                   image_3=None, question='Where?', answer='A', explanation='secret',
                   options="['left','right']")
        self.assertEqual(pixels(row), [b'first', b'second'])
        self.assertEqual(prompt('mmmu', row), ('Where?', ['left', 'right']))
        self.assertEqual(infer(None, pixels(row), *prompt('mmmu', row)),
                         (None, 'unsupported_images'))

    def test_detector_receives_only_bytes(self):
        def detect(raw):
            self.assertEqual(raw, b'pixels')
            return dict(origin='nanodet', instances=[dict(concept='cat', position=[0, 0])])
        inputs = [b'pixels'], 'How many cats are in the image?', []
        self.assertEqual(infer(detect, *inputs, scene_only=True), ('1','scene'))
        self.assertEqual(infer(blank, *inputs, scene_only=True), (None,'scene'))

    def test_choices_and_hint_are_preserved(self):
        row = dict(hint='Read the diagram.', question='Which color?',
                   A='red', B='blue', C='nan', D=None, answer='B')
        text, options = prompt('mmbench_en', row)
        self.assertEqual(text, 'Read the diagram.\nWhich color?')
        self.assertEqual(options, ['red','blue'])
        self.assertEqual(grade('mmbench_en', row, options, 'Blue'), 'correct')
        self.assertEqual(grade('mmbench_en', row, options, 'red'), 'wrong')
        self.assertEqual(grade('blink', {'answer':'(B)'}, options, 'blue'), 'correct')
        self.assertEqual(grade('seedbench', {'answer':0}, options, 'red'), 'correct')
        self.assertEqual(grade('pope', {'answer':'no'}, [], None), 'abstain')
        self.assertEqual(grade('mm_ifeval', {}, [], 'yes'), 'unjudged')

    def test_diagnostic_projection_requires_a_unique_option(self):
        self.assertEqual(choice_control('How many?', ['one','two'],'1'), 'one')
        self.assertIsNone(choice_control('How many?', ['one','1'],'1'))
        self.assertIsNone(choice_control('How many?', ['one','two'],None))

    def test_multimodal_instruction_prompt_excludes_judge_fields(self):
        row = dict(messages='[{"role":"user","question":"Answer briefly."}]',
                   constraints='private',answer='private',media=[{'bytes':b'x'}])
        self.assertEqual(prompt('mm_ifeval',row),('Answer briefly.',[]))
        self.assertEqual(pixels(row), [b'x'])
