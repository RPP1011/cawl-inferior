"""Incremental selection. The caller sees one question and returns one answer at a time."""
import random
from collections import Counter
if __package__:
    from .rewrite import Grammar
else:
    from rewrite import Grammar

def questions(pool,budget=50,seed=1024):
    rng=random.Random(seed)
    pool=sorted(set(pool));rng.shuffle(pool);pool.sort(key=len)
    log=[];ex=[];touched=Counter()
    for _ in range(budget):
        if not pool:break
        # Stratify by length. Prefer new vocabulary, then missing parses, then competing reductions.
        contexts={}
        for a,_ in ex:
            for w in a:contexts[w]=contexts.get(w,set(a)) & (set(a)-{w})
        options=[];g=Grammar(ex) if ex else None
        for x in pool:
            if options and len(x)>len(options[0][1]):break
            new=sum(t not in touched for t in x)
            independent=sum(t in contexts and bool(contexts[t]) and not contexts[t].intersection(x) for t in set(x))
            if new or len(x)==1:why=4
            elif independent:why=3.5
            elif g.predict(x) is None:why=3
            else:
                s=g.pieces(x);acts=list(g.actions(s))
                if len(acts)!=2:continue
                a,b=acts
                if a[1]==b[1] or (a[1],b[1]) in g.wins or (b[1],a[1]) in g.wins:continue
                if g.reduce(s,a)==g.reduce(s,b):continue
                why=2
            score=(why,-new,len(set(x)),-sum(touched[t] for t in x))
            options.append((score,x))
        if not options:break
        score,x=max(options,key=lambda a:a[0]);pool.remove(x)
        y=yield x
        ex.append((x,y));touched.update(x)
        log.append(dict(prompt=' '.join(x),reply=' '.join(y),reason={4:'vocabulary',3.5:'contrast',3:'parse',2:'order'}[score[0]]))
    return Grammar(ex),log
def ask(pool,teacher,budget=50,seed=1024):
    stream=questions(pool,budget,seed)
    try:
        q=next(stream)
        while True:
            q=stream.send(teacher(q))
    except StopIteration as end:
        return end.value
