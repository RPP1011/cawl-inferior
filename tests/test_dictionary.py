"""An in-memory, synthetic dictionary exercises the real loader and world views."""
from io import BytesIO
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'),str(ROOT/'tools')]
from library import dictionary, PARTS
from solve import Session
import reason


class DictionaryTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table docs(title text collate nocase, body text, src text)')
        names = ['wun','too','thre','forr','quorp','ice_lake']
        data = {'noun':'111 00 n 06 '+' '.join(n+' 0' for n in names)+' 2 @ 222 n 0000 @ 111 n 0101 | a synthetic noun\n'
                       '222 00 n 01 quorp 0 0 | another sense',
                'adj':'333 00 a 01 groovy(p) 0 0 | a synthetic adjective'}
        index = {'noun':'\n'.join(n+' n 1 0 1 0 111' for n in names if n!='quorp')+
                        '\nquorp n 2 0 2 0 222 111',
                 'adj':'groovy a 1 0 1 0 333'}
        archive = BytesIO()
        with ZipFile(archive,'w') as z:
            z.writestr('wordnet/LICENSE','synthetic')
            for part in PARTS:
                z.writestr('wordnet/index.'+part,index.get(part,''))
                z.writestr('wordnet/data.'+part,data.get(part,''))
                z.writestr('wordnet/'+part+'.exc','quorpi quorp' if part=='noun' else '')
        with ZipFile(archive) as z:
            dictionary(db,z)
        reason.senses.cache_clear()
        self.addCleanup(reason.senses.cache_clear)
        for name,value in [('db',db),('dictionary_available',True)]:
            mock = patch.object(reason,name,return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_only_sense_wide_links_are_indexed(self):
        from rulelab.relational.ontology import paths,available,labels
        self.assertTrue(available())
        self.assertEqual(paths(reason.db(),'noun:111'),
                         (('noun:111',),('noun:111','noun:222')))
        self.assertEqual(labels(reason.db(),'noun:222'),('quorp',))
        self.assertEqual(reason.db().execute("select count(*) from wordnet_links").fetchone(),(1,))

    def test_lookup_includes_all_names_senses_and_inflections(self):
        self.assertEqual([row[2] for row in reason.senses('QUORP')],['222','111'])
        self.assertEqual(reason.senses('quorpi'),reason.senses('quorp'))
        self.assertEqual(reason.senses('quorps'),reason.senses('quorp'))
        self.assertFalse(reason.senses('quorping'))  # quorp is only a noun
        self.assertEqual(reason.senses('groovy')[0][1],'adj')
        self.assertFalse(reason.senses('groovy(p)'))
        s = Session()
        r = s.submit({'world':{'vocabulary':'Ice lake. Quorp. Quorpi. Glorp.'}})
        self.assertEqual(r['answer'],['glorp'])
        self.assertIn('quorp',r['program_unknown'])
        self.assertIn('ice lake',r['defined_terms'])
        self.assertIn('ice',s.submit({'world':{'vocabulary':'Ice lake. Ice.'}})['answer'])
        self.assertNotIn('ice lake',s.submit({'world':{'vocabulary':'Ice, lake.'}})['defined_terms'])
        self.assertIn('quorp',s.submit({'world':{'phrases':'quorp'}})['answer'])
        self.assertEqual(s.submit({'text':'Select rank from word_senses where term = quorp'})['answer'],[1,2])
        self.assertTrue(s.submit({'world':{'vocabulary':'glorp'}})['unknown'])
        self.assertFalse(s.world.tables['word_senses'].rows)

    def test_dictionary_is_evidence_only(self):
        s = Session()
        r = s.submit({'text':'def tally(xs):\n    """Sum the quorp values.\n    tally([5, 7]) == 12\n    """'})
        self.assertEqual(r['trace']['encoding']['dictionary_only'],['quorp'])
        self.assertEqual(len(s.world.tables['synthesis_senses'].rows),2)
        self.assertNotIn(('quorp',),s.world.relation_grammar().lexicon)
        for name in ('word_senses','synthesis_senses'):
            with self.assertRaises(ValueError):
                s.submit({'world':{'observe':{name:[{'term':'quorp'}]}}})

    def test_dictionary_optional(self):
        with patch.object(reason,'dictionary_available',return_value=False):
            r = Session().submit({'world':{'vocabulary':'quorp'}})
            self.assertFalse(r['dictionary_available'])
            self.assertEqual(r['answer'],['quorp'])

    def test_units_and_links_are_both_required(self):
        from rulelab.language.categories import units
        from rulelab.relational import ontology
        s = Session()
        query = dict(text='I see three sheets of wun. You see four too. How many quorps do I see?')
        # Keep the synthetic category distinct from its child in this test.
        reason.db().execute("delete from wordnet where part='noun' and offset='111' and entry in "
                            "(select rowid from docs where title='quorp')")
        r = s.submit(query)
        self.assertEqual(r['answer'],3,r)
        self.assertEqual(r['program']['op'],'sum')
        row,other = r['derivation']['observations']
        self.assertEqual(row['referent'],'wun')
        self.assertEqual(row['synsets'],'noun:111 > noun:222')
        self.assertNotIn('category',other)
        self.assertNotIn('typed_inventory',s.world.tables)
        mixed = dict(text='I see a quorp and three wun. How many quorps do I see?')
        self.assertEqual(s.submit(mixed)['answer'],4)
        with patch.dict(units().programs,{},clear=True):
            self.assertIsNone(s.submit(query)['answer'])
            self.assertEqual(s.submit(dict(text='I see three wun. How many quorps do I see?'))['answer'],3)
        with patch.object(ontology,'available',return_value=False):
            self.assertIsNone(s.submit(query)['answer'])
            self.assertEqual(s.submit(dict(text='I see three wun. How many wun do I see?'))['answer'],3)
        for phrase in ('three wun and two glorp','a picture of wun','a box of wun'):
            self.assertIsNone(s.submit(dict(text=f'I see {phrase}. How many quorps do I see?'))['answer'])

    def test_modifier_needs_a_link_and_demonstrated_order(self):
        from rulelab.language import ordering
        db = reason.db()
        db.execute("insert into docs values('old','synthetic','wordnet')")
        db.execute("insert into wordnet(entry,part,offset,sense) values(last_insert_rowid(),'adj','444',1)")
        db.execute("insert into wordnet_links(source,relation,target) values('adj:333','similar','adj:444')")
        query = dict(question='Which has correct adjective order?',
                     options=['groovy small bike','small groovy bike'])
        r = Session().submit(query)
        self.assertEqual(r['answer'],'small groovy bike',r)
        self.assertIn('groovy > old',[row.get('sense_path') for row in r['derivation']['observations']])
        original = ordering.precedence
        def age_first(classes,examples):
            changed = ['lovely old little round','new tall rectangular blue',*examples[2:]]
            return original(classes,changed)
        with patch.object(ordering,'precedence',age_first):
            self.assertEqual(Session().submit(query)['answer'],'groovy small bike')
        with patch.object(ordering,'precedence',lambda c,e:original(c,[])):
            self.assertIsNone(Session().submit(query)['answer'])
        with patch('rulelab.relational.ontology.available',return_value=False):
            self.assertIsNone(Session().submit(query)['answer'])

    def test_shared_definition_cannot_prove_or_rule_out_membership(self):
        db = reason.db()
        db.execute("update docs set body='a quorp made of wun' where title='quorp'")
        db.execute("delete from wordnet where part='noun' and offset='111' and entry in "
                   "(select rowid from docs where title='quorp')")
        db.execute("insert into docs values('glorp','something made of wun','WordNet')")
        db.execute("insert into wordnet(entry,part,offset,sense) values(last_insert_rowid(),'noun','555',1)")
        s = Session()
        self.assertIsNone(s.submit(dict(text='I have a glorp. How many quorps do I have?'))['answer'])
        r = s.submit(dict(text='I have two too and a glorp. How many quorps do I have?'))
        self.assertIsNone(r['answer'],r)
        self.assertIn('Cannot exclude',r['reason'])
