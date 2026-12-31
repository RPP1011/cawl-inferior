"""Lookup and matching on sparse, readable records. No text indexed at test time."""
from .words import *
import json,itertools
from collections import defaultdict
@lru_cache(None)
def get(name):return json.loads((D/'store'/(name+'.json')).read_text())
@lru_cache(None)
def families():return {w:tuple(g) for g in get('families') for w in g}
@lru_cache(None)
def blocked():return {tuple(row) for row in get('blocked')}
@lru_cache(None)
def termindex():
    d=defaultdict(list)
    for w,n in get('count').items():
        if n>=12:d[stem(w)].append(w)
    return {k:sorted(ws,key=lambda w:-get('count')[w])[:4] for k,ws in d.items()}
@lru_cache(120000)
def forms(w):
    b=stem(w)
    return tuple(dict.fromkeys([w,b]+termindex().get(b,[])+([b+'e'] if w.endswith(('ed','ing')) else [])))
@lru_cache(180000)
def record(x,y):
    if len(x)<2 or len(y)<2:return (0.,0.,None,None)
    links=get('links')
    if r:=links.get(x,{}).get(y):return (r[0],r[1],x,y)
    best=(0.,0.,None,None)
    for a in forms(x):
        for b in forms(y):
            r=links.get(a,{}).get(b)
            if r and r[1]*1.5+r[0]>best[0]+best[1]*1.5:best=(r[0]*.95,r[1]*.96,a,b)
    return best
@lru_cache(120000)
def formation(w):
    links={}
    for a,b,n,_ in get('agents')['rules']:
        if w.endswith(a) and len(w)-len(a)>=3 and n>=4:
            t=w[:-len(a)]+b
            links[stem(t)]=max(links.get(stem(t),0),min(.88,.52+.027*n))
    return links
@lru_cache(120000)
def description(w):
    tags={}
    for v in {w,stem(w)}:
        for t,s in get('leads').get(v,{}).items():
            k=stem(t);tags[k]=max(tags.get(k,0),s)
    return tags
def tag(x,y):return description(x).get(stem(y),0.)
def agent(x,y):return max(formation(x).get(stem(y),0),formation(y).get(stem(x),0))
class Memory:
    def __init__(self,mode='full'):
        self.mode=mode;self.visual=mode not in ('bare','wiki');self.wiki=mode not in ('bare','scenes','assoc')
    @lru_cache(260000)
    def pair(self,x,y,kind='substitute'):
        if same(x,y):return 1.
        if len(x)<2 or len(y)<2 or x.isdigit() or y.isdigit():return 0.
        sim=0.
        if self.visual:
            rel,alt,u,v=record(x,y)
            grouped=(u and u in families() and v in families()[u])
            conflict=u and tuple(sorted([u,v])) in blocked()
            if self.mode=='assoc':sim=.86*rel
            elif conflict and kind in ('substitute','covers','identity'):return 0.
            elif kind=='scene':sim=max(rel,.91*alt,.75 if grouped else 0)
            elif kind=='topic':sim=max(.75*rel,alt,.73 if grouped else 0)
            else:sim=min(.98,max((alt-.24)*1.48,.76 if grouped else 0.,0.))
        if self.wiki:
            xy=tag(x,y);yx=tag(y,x)
            morph=agent(x,y)
            if kind in ('topic','scene','identity'):
                sim=max(sim,max(xy,yx)*(.72 if kind=='scene' else .95),morph)
            elif xy and yx:sim=max(sim,.75*min(xy,yx))
            elif kind=='covers' and xy>.68:sim=max(sim,.6*xy)
        return sim
    def explain(self,x,y):
        r,a,u,v=record(x,y)
        row=get('links').get(u,{}).get(v)
        return dict(words=[x,y],substitute=round(self.pair(x,y),4),association=round(self.pair(x,y,'topic'),4),
                    caption_forms=[u,v],scene_counts=row[2:4] if row else None,substitution_score=round(a,4),link_score=round(r,4),
                    family=families().get(u) if u and v in families().get(u,()) else None,
                    article=[tag(x,y),tag(y,x)],morphology=agent(x,y),scene_id=row[-1] if row else None)
    def align(self,xs,ys,kind='substitute'):
        # Each argument has one use. Exact identities take precedence.
        possible=[]
        for i,a in enumerate(xs):
            for j,b in enumerate(ys):
                s=self.pair(a,b,kind)
                if s>.035:possible.append((s,-abs(i-j),i,j))
        u=set();v=set();matches=[]
        for s,d,i,j in sorted(possible,reverse=True):
            if i in u or j in v:continue
            u.add(i);v.add(j);matches.append((i,j,s))
        return matches
    def rank_scene(self,s,options):
        x=list(dict.fromkeys(content(s)));result=[]
        for opt in options:
            y=list(dict.fromkeys(content(opt)))
            m=self.align(x,y,'scene')
            evidence=[(x[i],y[j],round(p,4)) for i,j,p in m]
            score=sum(p**2.25 for i,j,p in m)/max(1,len(y))**.48
            result.append((round(score,6),evidence))
        return result
