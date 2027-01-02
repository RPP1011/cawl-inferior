"""Word rules are data. Each keeps its demonstrations and can be inspected, revised or withheld."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from solve import Session
from rulelab.language.word_rules import Lexicon, category, difference, lexicon

HELPER = dict(id='has.owns',words=['has','have','had'],category='(S\\NP)/(BS\\NP)',args=['v'],meaning='v',
              demos=[dict(text='The cat has slept',like='The cat slept.')])


def ask(text,options=None):
    return Session().submit(dict(question=text,options=options) if options else dict(text=text))


class Rules(unittest.TestCase):
    def test_every_demonstration_reproduces(self):
        words = lexicon()
        for key,(rule,_) in words.rules.items():
            for demo in rule['demos']:
                with self.subTest(rule=key,text=demo['text']):
                    self.assertTrue(words.check_demo(demo))

    def test_phrasings_share_a_claim_and_roles_do_not_swap(self):
        claim = 'produc(agent=mitochondrion, object=atp)'
        for text in ['The mitochondrion produces ATP','ATP is produced by the mitochondrion',
                     'The mitochondrion, which has two membranes, produces ATP']:
            self.assertTrue(any(claim in p.split('; ') for p in lexicon().programs(text)),text)
        self.assertNotIn(claim,lexicon().programs('ATP produces the mitochondrion'))

    def test_invalid_rules_are_rejected(self):
        good = HELPER|dict(id='x')
        for bad in [dict(category='S/'),dict(category='Z'),dict(category='(S'),dict(args=['v','v']),
                    dict(args=['a','b','c']),dict(meaning=['exec','v']),dict(meaning='other'),
                    dict(meaning=['not','v','v']),dict(words=['might'],id='has.owns'),dict(demos=[]),dict(id='X!')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules = [*lexicon().data['rules'],good|bad]
                Lexicon(dict(lexicon().data,rules=rules))
        self.assertEqual(category('A\\B/C'.replace('A','S').replace('B','NP').replace('C','N')),('/',('\\','S','NP'),'N'))

    def test_difference_shows_the_lost_meaning(self):
        report = difference(lexicon(),lexicon().revise([HELPER]))
        row, = (r for r in report['changed'] if r['text']=='The cell has two membranes')
        self.assertEqual(row['lost'],['has(agent=cell, object=membran[two])'])
        self.assertIn(dict(rule='has.owns',text='The cell has two membranes'),report['broken'])
        self.assertEqual(difference(lexicon(),lexicon()),dict(changed=[],broken=[]))

    def test_command_reports_without_saving(self):
        path = ROOT/'src'/'rulelab'/'language'/'word_rules.json'
        before = path.read_bytes()
        proc = subprocess.run([sys.executable,'-BS',str(ROOT/'tools'/'rule_diff.py'),'-'],input=json.dumps(HELPER),
                              text=True,capture_output=True)
        self.assertEqual(proc.returncode,1,proc.stderr)
        self.assertIn('broken has.owns: The cell has two membranes',proc.stdout)
        self.assertEqual(path.read_bytes(),before)


class Answers(unittest.TestCase):
    def test_answers_need_their_fact(self):
        question = 'What is the capital of France?'
        self.assertEqual(ask('Paris is the capital of France. '+question)['answer'],'Paris')
        self.assertEqual(ask('The capital of France is Paris. '+question)['answer'],'Paris')
        self.assertEqual(ask('Paris is the capital of Spain. Lyon is the capital of France. '+question)['answer'],'Lyon')
        for facts in ['','Paris is the capital of Spain. ','Paris was the capital of France. ']:
            reply = ask(facts+question)
            self.assertEqual((reply['answer'],reply['reason']),(None,'Read, but no stated fact fills the gap.'))

    def test_choices_do_not_change_the_reading(self):
        options = ['Ribosome','Mitochondrion','Golgi apparatus','Nucleus']
        question = ' Which organelle produces ATP?'
        self.assertEqual(ask('ATP is produced by the mitochondrion.'+question,options)['index'],1)
        self.assertEqual(ask('The ribosome produces ATP. The mitochondrion produces protein.'+question,options)['index'],0)
        self.assertEqual(ask('The ribosome produces ATP.'+question,options)['unchecked'],'organell')
        text = 'The cat of the witch which slept ate the fish. What slept?'
        self.assertIsNone(ask(text,['cat','witch'])['answer'])

    def test_kind_must_be_established_without_choices(self):
        text = 'The mitochondrion produces ATP. Which organelle produces ATP?'
        self.assertIsNone(ask(text)['answer'])
        self.assertEqual(ask('The mitochondrion is an organelle. '+text)['answer'],'mitochondrion')

    def test_abstains_on_conflict_change_and_hearsay(self):
        for text in ['Paris is not the capital. Paris is the capital. What is the capital?',
                     'Ann is the captain. Bob is the captain. Who is the captain?',
                     'Dana is the mayor. Dana resigned. Who is the mayor?',
                     'Ann owns the book. Ann sold the book. Who owns the book?',
                     'Ann almost won the race. Who won the race?','Ann allegedly won the race. Who won the race?',
                     'Ann said Bob won the race. Who won the race?','If Ann won the race the crowd cheered. Who won the race?',
                     'The judge denied that Ann won the race. Who won the race?','The captain is angry. Who is the captain?',
                     'Ann did not win the race. Who won the race?']:
            with self.subTest(text=text):
                self.assertIsNone(ask(text)['answer'])

    def test_stored_facts_answer_later_questions(self):
        s = Session()
        s.submit({'world':{'facts':'Paris is the capital of France. Madrid is the capital of Spain. Tess went to the park.'}})
        self.assertEqual(s.submit({'text':'What is the capital of Spain?'})['evidence'],{'/facts/1':'Madrid is the capital of Spain'})
        self.assertEqual(s.submit({'text':'Where is Tess?'})['answer'],'park')
        s.submit({'world':{'facts':'The capital of Spain might move.'}})
        self.assertIsNone(s.submit({'text':'What is the capital of Spain?'})['answer'])

    def test_each_rule_can_be_withheld(self):
        s = Session()
        text = 'ATP is produced by the mitochondrion. What produces ATP?'
        reply = s.submit({'world':{'explain':{'text':text}}})
        self.assertEqual(reply['answer'],'mitochondrion')
        effects = {e['rule']:e['changed'] for e in reply['explanation']['effects']}
        self.assertTrue(effects['word.by'] and effects['word.passive'])
        self.assertEqual(s.submit({'text':text})['answer'],'mitochondrion')
        examples = s.submit({'world':{'collection':'rule_examples'}})['rows']
        self.assertIn('word_rules.json#/by/0',[r['source'] for r in examples])


if __name__=='__main__':
    unittest.main()
