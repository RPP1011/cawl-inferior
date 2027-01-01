"""The text and image observations can arrive and change independently."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


HTML = '''<main>
    <button aria-label="Export"><span>Cloud</span></button>
    <a href="https://example.invalid" aria-label="Submit">Lake</a>
</main>'''


def scene(*words):
    return dict(origin="ocr",instances=[dict(concept=t,position=[i*100,15]) for i,t in enumerate(words)])


class HtmlWorldTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def submit(self,**world):
        return self.s.submit({'world':world})

    def test_inert_source_and_links(self):
        markup = '''<!doctype html><html><head><title>Invisible</title></head>
        <body><main><script>throw Error("unsafe")</script><style>button{color:red}</style>
        <label for="city">City &amp; state</label>
        <input id="city" value="private" onclick="bad()">
        <p id="title">Prepare report</p><button aria-labelledby="title" aria-label="Save">Print</button>
        <button hidden>Hide</button><section aria-hidden="true"><a>Ghost</a></section>
        <img src="missing" alt="Blue circle"></main></body></html>'''
        table = self.submit(html=markup,collection='html_nodes')
        for secret in ('Invisible','unsafe','color:red','private','bad()','Ghost','Hide','missing'):
            self.assertNotIn(secret,str(table))
        rows = table['rows']
        self.assertEqual([row['label'] for row in rows if row['tag']=='input'], ['City & state'])
        self.assertEqual(rows[-1]['label'],'Blue circle')
        self.assertEqual(rows[-2]['label'],'Prepare report')
        self.assertEqual(rows[rows[-2]['parent']]['tag'],'main')
        self.assertEqual(len(table['proof'][-2]),2)
        self.assertEqual(self.s.submit({'text':'Count html_nodes where role = button'})['answer'],1)

    def test_both_channels_and_refresh(self):
        q = 'Is Export left of Submit?'
        self.assertIsNone(self.submit(html=HTML,question=q)['answer'])
        result = self.submit(scene=scene('Lake','Cloud'),question=q)
        self.assertEqual(result['answer'],'no')
        evidence = result['evidence']
        self.assertEqual(len([k for k in evidence if k.startswith('/html/')]),2)
        self.assertEqual(len([k for k in evidence if k.startswith('/instances/')]),2)
        self.assertEqual(self.submit(scene=scene('Cloud','Lake'),question=q)['answer'],'yes')
        self.assertIsNone(self.submit(html=HTML.replace("Export","Remove"),question=q)['answer'])
        self.assertEqual(self.submit(question='Is Cloud left of Lake?')['answer'],'yes')
        self.assertIsNone(self.submit(clear=True,scene=scene('Lake','Cloud'),question=q)['answer'])

    def test_single_nested_button_and_spatial_program(self):
        result = self.submit(html='<main><button aria-label="Delete"><b>Archive</b></button></main>',
                             scene=scene('Archive','File'),
                             question='Select label from html_nodes where tag = button and label is left of File')
        self.assertEqual(result['answer'],['Delete'])

    def test_ambiguous_alignment_abstains(self):
        q = 'Is Export left of Submit?'
        for text,words in [(HTML,['Cloud','Lake','Cloud']), (HTML,['Lake','Sky']),
                           (HTML+'<span>Cloud</span>',['Cloud','Lake']),
                           (HTML+'<button aria-label="Export">Lake</button>',['Cloud','Lake']),
                           (HTML,['Cloud','Lake','Export'])]:
            self.assertIsNone(self.submit(html=text,scene=scene(*words),question=q)['answer'])

    def test_atomic_limits(self):
        old = self.submit(html=HTML,collection='html_nodes')
        for bad in (42, 'X'*65537,'<section>'*33+'x'+'</section>'*33,'<p>X</div>',
                    '<i id="j"></i><b id="j"></b>', '<br>'*513, '<a href="x" href="y"></a>',
                    '<button aria-labelledby="missing">Go</button>'):
            with self.assertRaises(ValueError):
                self.submit(html=bad)
        with self.assertRaises(ValueError):
            self.submit(observe={'html_nodes':[]})
        self.assertEqual(old,self.submit(collection='html_nodes'))
