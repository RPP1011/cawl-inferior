from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import mmlu_retrieval_control as control


class RetrievalControl(unittest.TestCase):
    def test_only_question_reaches_lookup(self):
        with patch.object(control,'Session') as session:
            ask = session.return_value.submit
            ask.side_effect = [{'answer':None},{'answer':'pear'}, {'answer':None}]
            control.trial('Which fruit?', ['pear','lime'])
            before, wiki, after = ask.call_args_list
            self.assertEqual(before, after)
            self.assertEqual(wiki.args, ({'wiki':{'question':'Which fruit?'}},))

    def test_mentions_and_unique_candidate_are_distinct(self):
        options = ['pear','pear tree','grape','lime']
        evidence = [{'body':'There was a PEAR tree and some grapefruits.'}]
        self.assertEqual(control.mentions(evidence,options),{0,1})
        self.assertEqual(control.match(' Pear  Tree ',options),1)
        self.assertIsNone(control.match('pear', ['PEAR','pear']))
        self.assertIsNone(control.match(None, ['none','pear']))
