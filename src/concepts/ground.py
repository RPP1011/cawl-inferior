"""Infer local names from a handful of co-descriptions without a candidate list."""
from collections import Counter,defaultdict
from .words import words,STOP,FILL
from .memory import get
from .learn_spans import spans,IGNORE
import re,math
def learn(groups,focus):
    prior=get('count');seen=Counter();slot=Counter();count=Counter();clash=Counter();ctx=defaultdict(set)
    for g in groups:
        seqs=[tuple(v for v in words(s) if v not in IGNORE) for s in g]
        x=[s for s in seqs if focus in s]
        if not x:continue
        y=[s for s in seqs if focus not in s]
        inside={v for s in x for v in s};outside={v for s in y for v in s}
        clash.update(inside);seen.update(outside)
        count.update({v:min(3,sum(v in s for s in y)) for v in outside})
        matched=set()
        for a in x:
            for b in y:
                for (l,r),c in spans(a,b):
                    if l==focus or r==focus:
                        w=l if r==focus else r
                        if ' ' not in w:matched.add(w);ctx[w].add(c)
        slot.update(matched)
    result=[]
    for w,n in seen.items():
        if w in FILL or w==focus or len(w)<2 or w.isdigit():continue
        s=(n+.33*count[w]+.95*slot[w]+.4*len(ctx[w])-1.2*clash[w])
        s*=max(.2,1-math.sqrt(prior.get(w,0)/82783))
        if w in STOP:s*=.42
        result.append(dict(word=w,score=round(s,4),scenes=n,aligned=slot[w],clashes=clash[w]))
    ranked=sorted(result,key=lambda w:(-w['score'],w['word']))
    accepted=bool(ranked and ranked[0]['scenes']>=2 and ranked[0]['score']>=2 and
                  (len(ranked)==1 or ranked[0]['score']>ranked[1]['score']*1.12))
    return dict(word=focus,candidate=ranked[0]['word'] if ranked else None,accept=accepted,top=ranked[:5])
def apply(groups,s):
    info={}
    for u in sorted(set(words(s))):
        if len(u)<2 or u in STOP or get('count').get(u,0)>0:continue
        h=learn(groups,u)
        if h['candidate']:info[u]=h
    changed=re.sub('[a-zA-Z]+',lambda m:info[m[0].lower()]['candidate'] if info.get(m[0].lower(),{}).get('accept') else m[0],s)
    return dict(learned=info,rewrite=changed)
