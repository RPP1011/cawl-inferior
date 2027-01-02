"""Compare Cawl's factoid lookup with delivery of a whole, correctly titled game article."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from game_generation.probe import Session, lookup, prompt, turn
from wiki import INDEX

TITLES = ['Tic-tac-toe','Nim','Rock–paper–scissors','Go Fish']


def articles(db):
    # Keep exact titles and original passage boundaries. This is an assisted control.
    for title in TITLES:
        page,url = db.execute('SELECT id,url FROM pages WHERE title=?',(title,)).fetchone()
        rows = list(db.execute('SELECT part,body FROM passages WHERE title MATCH ? AND page=? '
                               'ORDER BY part',('"'+title+'"',page)))
        if not rows or [p for p,_ in rows]!=list(range(len(rows))):
            raise ValueError('Missing or unordered article passages for '+title)
        text = '\n'.join(body for _,body in rows)
        yield title,(text,dict(url=url,page=page,parts=len(rows),sha256=sha256(text.encode()).hexdigest()))


def compare(title,library,source):
    ask = prompt(title)
    question = f'How do you play {title}?'
    qa = Session()
    result = qa.submit({'wiki':{'question':question}})
    ranked = [r['title'] for r in result['evidence']]
    guided = Session()
    evidence = lookup(guided,'Search for '+title,library)
    state = guided.world
    return dict(article=source,request=ask,offered=lookup(Session(),ask,library),
                question=question,answer=result['answer'],ranked=ranked,
                title_rank=ranked.index(title)+1 if title in ranked else None,
                after_qa=turn(qa,{'text':ask}),explicit=evidence,
                actions=sorted(state.actions),models=sorted(state.models),
                after_article=turn(guided,{'text':ask}),
                inline=turn(Session(),{'text':ask+'\n'+library[title]}))


def run():
    with closing(sqlite3.connect(INDEX.as_uri()+'?mode=ro',uri=True)) as db:
        records = dict(articles(db))
        meta = dict(db.execute('SELECT name,value FROM metadata'))
    bodies = {k:text for k,(text,_) in records.items()}
    return dict(snapshot=meta['snapshot'],
                games={k:compare(k,bodies,src) for k,(_,src) in records.items()})


if __name__=='__main__':
    print(json.dumps(run(),indent=2,ensure_ascii=False))
