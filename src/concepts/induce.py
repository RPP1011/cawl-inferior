"""Discover substitutable terms and associated concepts from sets of independent descriptions.
Only training captions and simple English article leads are used. No synonym classes or embeddings."""
import json,math,sqlite3,itertools,time,re,sys,random
from collections import Counter,defaultdict
from pathlib import Path
if __package__:
    from .words import *
else:
    from words import *
store=D/'store'
def dump(name,obj):
    p=store/(name+'.json')
    p.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True))
    print(name,len(obj),p.stat().st_size,flush=True)
def corpus():
    with (store/'coco_train.jsonl').open() as f:
        for line in f:yield json.loads(line)
def captions(descriptions=None):
    """Read training captions from disk or cluster a collection supplied in memory."""
    if descriptions is not None:
        descriptions = list(descriptions)
    count=Counter();contexts=defaultdict(Counter);N=0
    for group in (corpus() if descriptions is None else descriptions):
        N+=1
        items=set()
        for sentence in group:
            seq=['^']+words(sentence)+['$']
            for i,w in enumerate(seq[1:-1],1):
                if w in FILL or len(w)<2:continue
                items.add(w)
                contexts[w]['<'+seq[i-1]]+=1;contexts[w]['>'+seq[i+1]]+=1
        count.update(items)
    keep=sorted(t for t,n in count.items() if n>=9)
    ix={w:i for i,w in enumerate(keep)};base=len(ix)
    if descriptions is None: print('unique',len(count),'kept',base,N,flush=True)
    co=Counter();within=Counter();evidence={};freq=Counter()
    for n,g in enumerate(corpus() if descriptions is None else descriptions):
        masks=defaultdict(int)
        for i,t in enumerate(g):
            for w in words(t):
                if w in ix:masks[ix[w]]|=1<<i
        freq.update({k:v.bit_count() for k,v in masks.items()})
        for a,b in itertools.combinations(sorted(masks),2):
            z=a*base+b;co[z]+=1
            if masks[a]&masks[b]:within[z]+=1
            elif co[z]==2 or z not in evidence and co[z]>4:evidence[z]=n
    if descriptions is None: print('pairs',len(co),flush=True)
    nb=defaultdict(dict)
    for z,n in co.items():
        if n<4:continue
        i,j=divmod(z,base);a,b=keep[i],keep[j]
        lift=(n*N)/(count[a]*count[b])
        if lift<1.35:continue
        w=math.log(lift)*n/(n+8)
        nb[a][b]=w;nb[b][a]=w
    def distribution(d):
        freq=sorted(d.items(),key=lambda p:-p[1])[:64]
        total=sum(y*y for x,y in freq)**.5 or 1
        return {x:y/total for x,y in freq}
    shape={w:distribution({k:math.sqrt(n) for k,n in contexts[w].items()}) for w in keep}
    neighbors={w:distribution(nb[w]) for w in keep}
    def agreement(x,y):
        if len(x)>len(y):x,y=y,x
        return sum(v*y.get(t,0) for t,v in x.items())
    links=defaultdict(dict);similar=defaultdict(list)
    for z,n in co.items():
        if n<4:continue
        i,j=divmod(z,base);a,b=keep[i],keep[j]
        x,y=count[a],count[b]
        lift=(n*N)/(x*y)
        if lift<1.35 or same(a,b):continue
        # P(scene contains both) relative to independence, corrected for low support.
        rel=min(1,math.log(lift)/4.5)*(n/(n+7))**.5
        cover=n/math.sqrt(x*y)
        S=agreement(shape[a],shape[b]);C=agreement(neighbors[a],neighbors[b])
        # Distinguish 'different ways to refer' from 'usually found together'.
        omit=(n-within[z])/(n+2)
        alt=omit*(.42*S+.4*C+.18*min(1,3*cover))
        if alt>.27 or rel>.16:
            record=[round(rel,3),round(alt,3),n,within[z],round(S,3),round(C,3),evidence.get(z)]
            links[a][b]=links[b][a]=record
            if alt>=.42:
                similar[a].append((alt,b));similar[b].append((alt,a))
    # Intersect top choices and use complete linkage for compact, non-transitive families.
    peer={w:{v for s,v in sorted(l,reverse=True)[:6]} for w,l in similar.items()}
    edges=sorted([(links[a][b][1],a,b) for a,vs in peer.items() for b in vs if a<b and a in peer.get(b,())],reverse=True)
    groups={w:frozenset([w]) for w in keep}
    for sc,a,b in edges:
        A,B=groups[a],groups[b]
        if A==B or len(A|B)>8:continue
        if not all(same(u,v) or links.get(u,{}).get(v,[0,0])[1]>=.34 for u in A for v in B):continue
        for t in A|B:groups[t]=A|B
    clusters=sorted({tuple(sorted(c)) for c in groups.values() if len(c)>1},key=lambda l:(-len(l),l))
    if descriptions is not None:
        return clusters
    dump('links',links);dump('count',dict(count));dump('clusters',clusters)
    print(clusters[:7])
if __name__=='__main__':captions()
