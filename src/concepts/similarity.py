"""Symmetric, token-conserving similarity. Returns the actual evidence credited."""
from .learn_spans import IGNORE
from .memory import Memory,get
from .words import *
from .relations import contrast,reverse,passive
from collections import defaultdict
from difflib import SequenceMatcher
DROP=IGNORE-{'from','into','out'}
@lru_cache(None)
def span_index():
    table=defaultdict(dict)
    for a,b,n,contexts,w,k in get('spans'):
        x=tuple(stem(t) for t in a.split());y=tuple(stem(t) for t in b.split())
        if x==y:continue
        table[x][y]=table[y][x]=max(w,table[x].get(y,0))
    return table
def forms(seq):
    ts=tuple(map(stem,seq))
    for i in range(len(ts)):
        for k in range(1,min(3,len(ts)-i)+1):
            yield ts[i:i+k],tuple(range(i,i+k))
def weight(t):
    if t in STOP:return .42
    if t.isnumeric():return 1.22
    return 1.
def align(a,b,mem,phrases=True):
    x,y=([t for t in words(s) if t not in DROP] for s in [a,b])
    wx,wy=([weight(t) for t in seq] for seq in [x,y])
    links=[]
    def add(v,i,j,kind):
        if v<.12:return
        cost=sum(wx[k] for k in i)+sum(wy[k] for k in j)
        links.append((v,-abs(i[0]-j[0]),cost,i,j,kind))
    for i,t in enumerate(x):
        for j,u in enumerate(y):
            if same(t,u):add(1.,(i,),(j,),'form');continue
            score=mem.pair(t,u)
            related=mem.pair(t,u,'topic')
            if len(t)>=5 and len(u)>=5 and t[:3]==u[:3]:
                z=SequenceMatcher(None,t,u).ratio()
                if z>.65:score=max(score,.73*z)
            add(max(score,.56*related),(i,),(j,),'word')
    if phrases and mem.mode=='full':
        tab=span_index()
        yy=list(forms(y))
        for term,i in forms(x):
            if term in tab:
                for other,j in yy:
                    if other in tab[term]:add(.89*tab[term][other],i,j,'phrase' if len(i)+len(j)>2 else 'slot')
    left=set();right=set();tot=0.;used=[]
    for val,d,cost,i,j,k in sorted(links,reverse=True):
        if left.intersection(i) or right.intersection(j):continue
        tot+=val*cost;left.update(i);right.update(j)
        used.append([' '.join(x[h] for h in i),' '.join(y[h] for h in j),round(val,4),k])
    score=tot/max(.01,sum(wx)+sum(wy))
    if contrast(a,b):score*=.78
    if passive(a)==passive(b) and reverse(a,b)[0]>=1.2:score*=.92
    return score,used
def similarity(a,b,mem,phrases=True):
    if a<=b:v,proof=align(a,b,mem,phrases)
    else:
        v,proof=align(b,a,mem,phrases)
        proof=[[y,x,s,k] for x,y,s,k in proof]
    return dict(score=round(v,6),matches=proof)
