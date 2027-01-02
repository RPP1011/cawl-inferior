"""Every string has a reading. An unread fact is kept and never silently ignored."""
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from solve import Session
from shared_world import SharedWorld
from rulelab.language.observe import bears_on, escape, observe, unescape
from rulelab.language.reading import bind, execute, read


class Observe(unittest.TestCase):
    def check(self,text):
        spans = observe(text).spans
        self.assertEqual(observe(text).source(),text)
        self.assertTrue(all(s.text.isascii() and text[s.start:s.end]==unescape(s.text) for s in spans))
        self.assertEqual([s.start for s in spans]+[len(text)],[0]+[s.end for s in spans])

    def test_edge_cases_and_random_strings(self):
        for text in ['',' ','\0','\x7f','\\','\\u00e9','\\\\','é','caf\u00e9 \U0001f600','\ud800','汤姆去了公园','a\r\nb']:
            with self.subTest(text=text):
                self.check(text)
        rng = random.Random(7)
        for top in (128,0x3000,0x110000):
            for _ in range(1500):
                self.check(''.join(chr(rng.randrange(top)) for _ in range(rng.randrange(40))))

    def test_escape_distinguishes_written_escapes(self):
        self.assertNotEqual(escape('\\u00e9'),escape('é'))
        self.assertEqual(escape('plain text'),'plain text')

    def test_every_route_carries_a_reading(self):
        for text in ['','~~~ %% 0x1F','What is 3 + 4?','Is Zorp blue?','Tess went to the park. Where is Tess?','x'*12000]:
            with self.subTest(text=text[:40]):
                world = SharedWorld()
                bound = bind(world,read(text))
                self.assertEqual(bound.reading.source(),bound.request.text)
                execute(world,bound)


class UnreadFacts(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def world(self,**data):
        return self.s.submit({'world':data})

    def ask(self,facts,question):
        self.s.submit({'reset':True})
        self.world(facts=facts)
        direct = self.world(question=question)
        self.assertEqual(self.s.submit({'text':question})['answer'],direct['answer'])
        return direct

    def test_rejected_facts_are_stored(self):
        reply = self.world(facts='Paris is the capital of France. Ann is taller than Bob. The moon might shine.')
        self.assertEqual(reply['unread'],['/facts/0','/facts/1','/facts/2'])
        residue = self.world(collection='fact_residue')
        self.assertEqual(residue['rows'],[dict(fact=2,start=0,end=20,text='The moon might shine')])
        claims = self.world(collection='fact_claims')
        self.assertEqual(claims['rows'],[
            dict(fact=0,start=0,end=30,reader='words',reading=0,claim='same(capital[of franc], pari)'),
            dict(fact=1,start=0,end=22,reader='events',reading=0,claim='gt(ann, bob, height)')])
        self.assertEqual(claims['proof'],(('/facts/0',),('/facts/1',)))

    def test_applied_facts_leave_no_trace(self):
        self.assertNotIn('unread',self.world(facts='Tess went to the park.'))
        self.assertNotIn('fact_residue',self.world(inspect=True)['collections'])
        with self.assertRaises(ValueError):
            self.world(collection='fact_residue')

    def test_unread_facts_survive_later_updates(self):
        self.world(facts='The moon shines.')
        self.world(observe={'cats':[{'n':1}]})
        self.assertEqual(self.world(facts='Tess went to the park.')['unread'],['/facts/0'])
        self.assertNotIn('unread',self.world(clear=True,facts='Tess went to the park.'))

    def test_related_unread_fact_blocks_the_answer(self):
        start = 'The book is in the kitchen. '
        question = 'Where is the book?'
        self.assertEqual(self.ask(start,question)['answer'],'kitchen')
        self.assertEqual(self.ask(start+'The moon shines.',question)['answer'],'kitchen')
        for unread in ['The book was teleported to Mars.','The kitchen burned down.','Everything vanished.',
                       'It vanished.','The book is not in the kitchen.']:
            with self.subTest(unread=unread):
                reply = self.ask(start+unread,question)
                self.assertIsNone(reply['answer'])
                self.assertEqual(reply['unread'],['/facts/1'])

    def test_pronoun_cannot_cross_an_unread_fact(self):
        self.assertEqual(self.ask('Tess went to the park. She went to the library.','Where is Tess?')['answer'],'library')
        reply = self.ask('Tess went to the park. Mia sneezed. She went to the library. She went to Rome.','Where is Tess?')
        self.assertIsNone(reply['answer'])
        self.assertEqual(reply['unread'],['/facts/2','/facts/3'])

    def test_programs_disclose_unread_facts(self):
        self.world(facts='The book is in the kitchen. The book was teleported to Mars.')
        reply = self.s.submit({'text':'Select location in entities where name = book'})
        self.assertEqual((reply['answer'],reply['unread']),(['kitchen'],['/facts/1']))

    def test_conflicts_still_reject_and_keep_the_previous_world(self):
        self.world(facts='The red circle represents a warehouse.')
        before = self.s.world
        with self.assertRaises(ValueError):
            self.world(facts='The blue square represents a warehouse.')
        self.assertIs(self.s.world,before)

    def test_non_ascii_residue_is_escaped(self):
        self.world(facts='Zoë sneezed.')
        self.assertEqual(self.world(collection='fact_residue')['rows'][0]['text'],'Zo\\u00eb sneezed')

    def test_relevance_uses_content_words(self):
        self.assertFalse(bears_on('The moon is in the sky','Where is the book?','kitchen'))
        self.assertTrue(bears_on('The books fell','Where is the book?'))


if __name__=='__main__':
    unittest.main()
