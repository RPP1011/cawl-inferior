"""Infer a topical association from joint occurrence in article introductions, excluding names of people and places where possible."""
import sqlite3,re,json,math,sys,struct
from pathlib import Path
from collections import Counter
from words import *
def articles():
    db=sqlite3.connect('file:'+str(D.parent/'kb/library.db')+'?mode=ro',uri=True)
    for (text,) in db.execute("select substr(body,1,580) from docs where src like 'https://simple.wikipedia.org/wiki/%' order by rowid"):
        parts=re.split(r'\.(?:\s+|$)|[!?\n]+',text)
        s=' '.join(parts[:3])
        out=sorted({stem(w) for w in re.findall(r'\b[a-z]{3,17}\b',s) if w not in STOP})
        if out:yield out
if __name__=='__main__':
    rows=list(articles());counts=Counter(t for row in rows for t in row)
    keys={k:i for i,(k,n) in enumerate(counts.most_common(18000)) if n>=14}
    (D/'store/terms.json').write_text(json.dumps([[w,counts[w]] for w in keys]))
    with (D/'store/articles.tmp').open('w') as f:
        print(len(keys),len(rows),file=f)
        print(' '.join(str(counts[w]) for w in keys),file=f)
        for row in rows:print(' '.join(str(keys[t]) for t in row if t in keys),file=f)
    print(len(keys),len(rows))
