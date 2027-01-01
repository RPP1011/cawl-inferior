"""Fit a small lexical model from the currently offered labels and descriptions."""
from collections import Counter
from functools import lru_cache
import math

from reason import bag


def terms(text):
    separated = "".join((" " if i and c.isupper() and text[i-1].islower() else "")+c
                        for i,c in enumerate(text))
    return frozenset(bag(separated))


@lru_cache(maxsize=32)
def fit(examples):
    """Inverse document frequencies suppress words shared by many offers."""
    docs = [(name,terms(name),terms(description)) for name,description in examples]
    counts = Counter(t for _,title,body in docs for t in title|body)
    weights = {t:1+math.log((1+len(docs))/(1+n)) for t,n in counts.items()}
    return docs, weights


def rank(text,model,*,context=frozenset(),ignore=frozenset()):
    docs, weights = model
    query = terms(text)-ignore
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
