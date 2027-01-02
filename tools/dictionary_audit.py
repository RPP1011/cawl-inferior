"""Check all WordNet headwords through Cawl's world vocabulary and dictionary."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from resources import INPUTS, SRC
sys.path.insert(0,str(SRC))
from reason import db, dictionary_available, senses
from rulelab.flow.binder import vocabulary
from solve import Session


def audit(path):
    expected = INPUTS['dictionary']['wordnet.zip']
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
            raise ValueError('Expected the pinned WordNet archive')
    if not dictionary_available():
        raise ValueError('Build the dictionary or full library first')
    inventory = defaultdict(set)
    previous = set()
    with ZipFile(path) as archive:
        for part in ('noun','adj','verb','adv'):
            for line in archive.read('wordnet/index.'+part).decode().splitlines():
                if line[0]==' ':
                    continue
                fields = line.split()
                term = fields[0].replace('_',' ')
                for i,offset in enumerate(fields[-int(fields[2]):],1):
                    inventory[term].add((part,offset,i))
            # Reproduce the former cap and marker handling on the same archive.
            for line in archive.read('wordnet/data.'+part).decode().splitlines():
                if not line[0].isdigit():
                    continue
                fields = line.split('|')[0].split()
                for name in fields[4:4+2*min(4,int(fields[3],16)):2]:
                    previous.add((name.replace('_',' ').casefold(),part,fields[0]))

    counts = Counter()
    session = Session()
    grammar = vocabulary()
    former = {name for name,_,_ in previous}
    for term,expected_senses in sorted(inventory.items()):
        rows = senses(term)
        returned = {(part,offset,rank) for lemma,part,offset,rank,body in rows
                    if lemma.casefold()==term and body.strip()}
        if returned!=expected_senses or len(rows)!=len(returned):
            raise ValueError('Sense mismatch for '+repr(term))
        reply = session.submit({'world':{'vocabulary':term}})
        visible = {(r['synset'],r['rank'],r['definition']+r.get('continuation',''))
                   for r in session.world.tables['word_senses'].rows if r['term']==term}
        if reply['answer'] or term not in reply['defined_terms'] or visible!={
                (part+':'+offset,i,body) for _,part,offset,i,body in rows}:
            raise ValueError('Missing world reading for '+repr(term))
        counts['headwords'] += 1
        counts['multiword' if ' ' in term else 'single'] += 1
        counts['links'] += len(rows)
        counts['polysemous'] += int(len(rows)>1)
        counts['previously_missing_terms'] += int(term not in former)
        counts['previously_missing_links'] += sum((term,p,o) not in previous for p,o,_ in returned)
        counts['exact_grammar_forms'] += int(tuple(term.split()) in grammar.lexicon)
        counts['display_truncated'] += int(reply['senses_truncated'])
    if db().execute('select count(*) from wordnet').fetchone()[0]!=counts['links']:
        raise ValueError('Unexpected dictionary entries')
    return dict(source='WordNet 3.0',sha256=expected,**counts,
                synsets=len({(p,o) for rows in inventory.values() for p,o,_ in rows}),
                missing_terms=0,missing_links=0)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
