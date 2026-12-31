"""Infer contextual paraphrase candidates by aligning descriptions of one scene.
No lexical seeds. We count a pair at most once per image."""
from .words import D,stem,words
from collections import Counter,defaultdict
from itertools import combinations
import json,math
IGNORE=set('a an the is are was were has have be being been his her its their of and on it this there at with in to for by from that as he she some into up out'.split())
def corpus():
    with (D/'store/coco_train.jsonl').open() as f:
        for row in f:
            yield [tuple(t for t in words(s) if t not in IGNORE) for s in json.loads(row)]
def spans(x,y):
    # Unique matching anchors in monotone order and boundaries. Compare the gaps.
    a=['^']+list(x)+['$'];b=['^']+list(y)+['$']
    anchors=[(i,b.index(w)) for i,w in enumerate(a) if a.count(w)==b.count(w)==1]
    if len(anchors)<3 or any(j>=l for (i,j),(k,l) in zip(anchors,anchors[1:])):return
    for (i,j),(k,l) in zip(anchors,anchors[1:]):
        if not (2<=k-i<=4 and 2<=l-j<=4):continue
        u=a[i+1:k];v=b[j+1:l]
        if set(map(stem,u)) & set(map(stem,v)):continue
        yield tuple(sorted((' '.join(u),' '.join(v)))),(a[i],a[k])
def main():
    counts=Counter();examples={};ctx=defaultdict(set)
    for n,g in enumerate(corpus()):
        hits={}
        for x,y in combinations(g,2):
            for pair,c in spans(x,y):
                hits[pair]=c
        for pair,c in hits.items():
            counts[pair]+=1
            if counts[pair]>=2:ctx[pair].add(c);examples.setdefault(pair,n)
    freq=Counter()
    for (a,b),n in counts.items():
        freq[a]+=n;freq[b]+=n
    result=[]
    for (a,b),n in counts.items():
        if n<5:continue
        slots=len(ctx[a,b])
        if slots<3:continue
        s=n/math.sqrt(freq[a]*freq[b])
        if s<.021:continue
        val=min(.98,.42+1.05*math.sqrt(s)+.06*math.log(n))*(n/(n+4))**.45
        result.append([a,b,n,slots,round(val,4),examples[a,b]])
    result.sort(key=lambda t:(-t[4],-t[2],t[0],t[1]))
    print(n,len(result),sum(' ' in (a+b) for a,b,*_ in result),flush=True)
    print([r for r in result if ' ' in (r[0]+r[1])][:25])
    (D/'store/spans.json').write_text(json.dumps(result,separators=(',',':')))
if __name__=='__main__':main()
