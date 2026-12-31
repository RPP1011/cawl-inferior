"""Discover a local alias by comparing the contexts an unknown term occupies."""
from .words import words,STOP,FILL,D
from .memory import get
from collections import Counter,defaultdict
import json,math,re
def frame(s):
    line=['^']+words(s)+['$']
    for i,w in enumerate(line[1:-1],1):
        yield w,('<'+line[i-1],'>'+line[i+1],line[i-1]+'_'+line[i+1])
def build():
    counts=defaultdict(Counter)
    for row in map(json.loads,(D/'store/coco_train.jsonl').read_bytes().splitlines()):
        for s in row:
            for w,f in frame(s):
                counts['*'].update(f)
                if w not in FILL:counts[w].update(f)
    raw={}
    for w,f in counts.items():
        n=f.total()//3
        if n>=8:raw[w]=[n,{k:v for k,v in f.items() if v>=3}]
    (D/'store/background.json').write_text(json.dumps(raw,separators=(',',':')))
    print('context types',len(raw))
def learn(groups,focus):
    f=[];rows=Counter();hits=Counter();clashes=Counter();common=Counter()
    for group in groups:
        y=[s for s in group if focus not in words(s)]
        if len(y)==len(group):continue
        inside=set()
        for s in group:
            if s in y:continue
            for t,env in frame(s):
                if t==focus:f.append(env)
                else:inside.add(t)
        other=Counter(t for s in y for t in set(words(s)))
        clashes.update(inside);rows.update(other.keys());hits.update(other);common.update(inside&other.keys())
    table=get('background')
    N,background=table['*'];res=[]
    for w,n in rows.items():
        if w in FILL or len(w)<2 or w.isdigit():continue
        m,counts=table.get(w,(0,{}));support=0.
        for a,b,c in f:
            def lift(k):
                # Expected count for an arbitrary neighbor with smoothing for sparse contexts
                p=(background.get(k,2)+1)/(N+2)
                return math.log((counts.get(k,0)+.45+12*p)/(m*p+.45+12*p))
            support+=.38*(lift(a)+lift(b))+.72*lift(c)
        base=n+.35*hits[w]-.85*clashes[w]-.9*common[w]
        weight=max(.2,1-math.sqrt(get('count').get(w,0)/82783))
        adj=.35 if w in STOP else 1.
        score=adj*(base*weight+.6*support)
        res.append(dict(word=w,score=round(score,4),scenes=n,clashes=clashes[w],context=round(support,3)))
    top=sorted(res,key=lambda v:(-v['score'],v['word']))[:5]
    accepted=bool(top and top[0]['scenes']>=2 and top[0]['score']>=2 and (len(top)==1 or top[0]['score']>top[1]['score']*1.3))
    return dict(word=focus,candidate=top[0]['word'] if top else None,accept=accepted,top=top)
def apply(groups,s):
    info={}
    for u in sorted(set(words(s))):
        if len(u)<2 or u in STOP or get('count').get(u,0)>0:continue
        h=learn(groups,u)
        if h['candidate']:info[u]=h
    changed=re.sub('[a-zA-Z]+',lambda m:info[m[0].lower()]['candidate'] if info.get(m[0].lower(),{}).get('accept') else m[0],s)
    return dict(learned=info,rewrite=changed)
if __name__=='__main__':build()
