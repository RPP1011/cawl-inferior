"""Fit a small lexical model from the currently offered labels and descriptions."""
from collections import Counter
from functools import lru_cache
import math
from pathlib import Path

from reason import bag, stem
from rulelab.rewrite import Grammar


@lru_cache(maxsize=1)
def vocabulary():
    """Keep the project's prior English vocabulary as ordinary lexical demonstrations."""
    pairs=Path(__file__).with_name("catalog_words.tsv").read_text(encoding="utf-8").splitlines()
    return Grammar([((a,),(b,)) for a,b in (p.split("\t") for p in pairs)])


@lru_cache(maxsize=1)
def seed():
    return tuple(sorted({stem(word):stem(values[0]) for word,values in vocabulary().lex.items()}.items()))


def aliases(world):
    if world is None or not world.notebook.g:
        return seed()
    mapping=dict(seed())
    for word,values in world.notebook.g.lex.items():
        if len(values)==1:
            target=stem(values[0].casefold())
            mapping[stem(word.casefold())]=dictionary(seed()).get(target,target)
    return tuple(sorted(mapping.items()))


@lru_cache(maxsize=32)
def dictionary(entries):
    return dict(entries)


def terms(text,lex=()):
    separated = "".join((" " if i and c.isupper() and text[i-1].islower() else "")+c
                        for i,c in enumerate(text))
    mapping=dictionary(lex)
    return frozenset(mapping.get(t,t) for t in bag(separated))


@lru_cache(maxsize=32)
def fit(examples,lex=()):
    """Inverse document frequencies suppress words shared by many offers."""
    docs = [(name,terms(name,lex),terms(description,lex)) for name,description in examples]
    counts = Counter(t for _,title,body in docs for t in title|body)
    weights = {t:1+math.log((1+len(docs))/(1+n)) for t,n in counts.items()}
    return docs, weights, lex


def rank(text,model,*,context=frozenset(),ignore=frozenset()):
    docs, weights, lex = model
    query = terms(text,lex)-ignore
    scored = []
    for name,title,body in docs:
        title=title-ignore
        direct = query & title
        detail = (query & body)-title
        if not direct and len(detail)<2 and not (detail and query==body):
            continue
        if (len(docs)>1 and not detail and len(direct)==1 and len(title)>1
                and weights[next(iter(direct))]==1):
            continue
        def weight(matches):
            return sum(weights[t] for t in sorted(matches))
        score=(weight(direct)+0.3*weight((title&context)-query))/math.sqrt(max(1,len(title)))
        score+=0.6*weight(detail)/math.sqrt(max(1,len(body)/5))
        scored.append((round(score,6),name,sorted(direct|detail)))
    if not scored:
        return []
    best=max(s[0] for s in scored)
    return [s for s in scored if s[0]==best]
