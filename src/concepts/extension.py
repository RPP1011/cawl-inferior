"""New features after the first independent test. Keep reader.py as the frozen baseline."""
from .reader import answer,statement,split,salient,key,old,choose,spans
from .words import *
from .memory import Memory,get
from .structure import compare
from collections import defaultdict
import re,math
@lru_cache(None)
def topics():
    keys=[s[0] for s in get('terms')]
    return {w:{keys[t]:n/1000 for t,n in zip(r[::2],r[1::2])} for w,r in zip(keys,get('topics'))}
@lru_cache(90000)
def topic(a,b):
    u,v=stem(a),stem(b);d=topics()
    return max(d.get(u,{}).get(v,0),d.get(v,{}).get(u,0))
NOISE=set('use uses part parts get job time needs need look need choose want then given found finally still goes keeps goes would taking first different members room need must can somebody someone part component device crew his person went call among acts wants work job step should make do could see involved end item best option fits whose belongs claim'.split())
def terms(s):return [t for t in salient(s) if t not in NOISE and len(t)>2]
def distinct(x,y):return list(dict.fromkeys(t for t in x if stem(t) not in y))
def pattern(text,opts):
    # Match the longest non-overlapping names, tolerate articles and dropped common heads.
    arr=[re.sub(r'^(?:the|an?|her|their|his|my|our) +','',key(v)) for v in opts]
    occur=defaultdict(set)
    for i,x in enumerate(arr):
        for t in x.split():
            if t not in FILL:occur[t].add(i)
    patterns=[]
    for i,v in enumerate(arr):
        names=[v]
        names.extend(t for t in v.split() if len(t)>=3 and len(occur[t])==1 and t not in FILL)
        patterns.append(r"\b(?:"+'|'.join(re.escape(t) for t in names if t)+r")\b")
    hits=[]
    for i,p in enumerate(patterns):
        for m in re.finditer(p,text,re.I):hits.append((m.start(),m.end(),i))
    out=[]
    for h in sorted(hits,key=lambda x:(x[0],-x[1])):
        if not out or h[0]>=out[-1][1]:out.append(h)
    return out
def signature(doc,query,opts,mem):
    groups=[[] for _ in opts];others=[];nopt=set()
    optwords={stem(t) for v in opts for t in words(v)}
    sentences=[p.strip() for p in re.split(r'[.;!?\n]+',doc) if p.strip()]
    for j,v in enumerate(sentences):
        seq=pattern(v,opts);nopt.update(i for a,b,i in seq)
        if not seq:others.append((j,v));continue
        for k,(a,b,i) in enumerate(seq):
            prev=seq[k-1][1] if k else 0;end=seq[k+1][0] if k+1<len(seq) else len(v)
            right=re.split(r'\s+(?:while|whereas|and then)\b|,\s*(?:(?:and|or|but)\b)?',v[b:end],flags=re.I)
            left=re.split(r'\s+(?:while|whereas|and)\b|,',v[prev:a],flags=re.I)
            text=right[0] if right[0].strip() else ' '.join(right[1:2])
            if not text.strip() and (not k or len(left)>1):text=left[-1]
            if text.strip():groups[i].append((j,text))
            if not k and len(terms(v[:a]))>=2:groups[i].append((j,v[:a]))
    constraints=[]
    for j,s in others+[(len(sentences),query)]:
        if j<len(sentences)-2 and len(others)>1 and not re.search(r'\b(?:want|need|look|seeking|requires?|must|has to|could|only|should|which|who)\b',s,re.I):continue
        for w in distinct(terms(s),optwords):constraints.append((w,j,s))
    # Descriptive recipients in a sentence that also names an original holder.
    for j,s in enumerate(sentences):
        hit=re.search(r'\b(?:for|to|with|from|by) (?:the|our|whoever|someone who) ([a-z ]+)\b',s)
        if hit:
            for w in distinct(terms(hit[1]),optwords):constraints.append((w,j,s))
    f=defaultdict(set)
    for i,grp in enumerate(groups):
        for j,s in grp:
            for a in distinct(terms(s),optwords):f[stem(a)].add(i)
    vals=[]
    for i,grp in enumerate(groups):
        edges=[]
        for j,s in grp:
            for a in distinct(terms(s),optwords):
                for b,k,q in constraints:
                    if j==k:continue
                    v=mem.pair(a,b,'topic')
                    if mem.wiki:v=max(v,.95*topic(a,b))
                    if v<.17:continue
                    sign=1
                    negative=r'\b(?:no|not|neither|nor|except|without|lacks?|missing|doesn.t|never|cannot|isn.t)\b(?: [a-z]+){0,2} '
                    if bool(re.search(negative+re.escape(a)+r'\b',s.lower()))!=bool(re.search(negative+re.escape(b)+r'\b',q.lower())):sign=-1
                    if a in ('before','after'):continue
                    v*=1/(len(f[stem(a)])**.93)
                    if k==len(sentences)-1:v*=1.25
                    if re.search(r'\b(?:to|instead of|changed to|now|actually) +'+re.escape(b)+r'\b',q.lower()):v*=1.25
                    edges.append((round(sign*v,4),a,b,s,q))
        chosen=[];aa=set();bb=set()
        for link in sorted(edges,key=lambda x:-abs(x[0])):
            v,a,b,s,q=link
            if stem(a) in aa or stem(b) in bb:continue
            aa.add(stem(a));bb.add(stem(b));chosen.append(link)
            if len(chosen)>=5:break
        score=sum(x[0] for x in chosen)
        if len(chosen)>=2 and chosen[0][0]>0 and chosen[1][0]>0:score+=.18
        vals.append((score,chosen))
    return vals,len(nopt)
MOTION=r'(?:put|puts|placed|stored|laid|lay|left|took|brought|carried|stashed|tucked|hid|moved|left|dropped|slid|packed|sent|returned|delivered|transferred|set|picked up|tossed|went|walked|arrived|goes|sits?|stood|lives?|stayed|is|was)'
MOVE=r'(?:put|puts|placed|stored|laid|left|took|brought|carried|stashed|tucked|hid|moved|dropped|slid|packed|sent|returned|delivered|transferred|set|tossed)'
GIVE=r'(?:handed|handing|hands|passed|sent|gave|gives|offered|lent|loaned|gave|delivered|returned|tossed|mailed|sold|shipped|transferred|pinned|pushed|threw|left|forwarded|presents?|awarded)'
RECEIVE=r'(?:got|gets|received|took|borrowed|kept|picked up|picks up|collects|collected|claimed|carries|accepted|held|holds|retrieved|owned|has|had|was handed|was given|wore|wears)'
def timeline(doc,q,opts):
    where=bool(re.search(r'\b(?:where|location|find|look|in which|place)\b',q,re.I))
    who=bool(re.search(r'\b(?:who|whom|which person|whose)\b',q,re.I))
    if not where and not who:return
    if who and not re.search(r'\b(?:had|have|has|holding|holds?|keeps?|wound|with|end|ends|owns?|wears?|wearing|got|received|carries|possess\w*|hands|currently|now|finally)\b',q,re.I):return
    ks=set(stem(t) for t in terms(q));events=[]
    for j,line in enumerate(re.split(r'[.;!?\n]+|,?\s+and (?:then )?|\bthen\b|\bwhile\b|\bbut\b',doc,flags=re.I)):
        hits=pattern(line,opts);ls=line.lower();ws={stem(t) for t in terms(ls)}
        hit=ks&ws;pro=bool(re.search(r'\b(?:it|them|both|everything|those|the other|this|they)\b',ls))
        if not hits or re.search(r"\b(?:not|never|didn't|planned|intended|will|wanted|could|would|nearly|almost|might|if|without|except)\b",ls):continue
        for a,b,i in hits:
            l=ls[:a].strip();r=ls[b:].strip()
            if where and re.search(r'\b(?:to|into|in|at|inside|under|on|behind|by|below|above|onto|beneath|near|within)\s*(?:the|a|an|her|my|his|our|their)?$',l):
                if re.search(r'\b(?:out of|from|away from)\s*(?:the|a|an)?$',l):continue
                if re.search(r'\b'+MOTION+r'\b',l):
                    if not hit and not (pro and re.search(r'\b'+MOVE+r'\b',l)):continue
                    events.append((j,i,line,'place'))
            elif who:
                if re.search(r'\b'+GIVE+r'\b',l) and (re.search(r'\b(?:to|on|with|for|'+GIVE+r')$',l)):
                    if pro or hit or not ks:events.append((j,i,line,'receive'))
                elif re.match(r'(?:(?:still|then|finally|already|later|initially|eventually|now) )*'+RECEIVE+r'\b',r):
                    if pro or hit or not ks:events.append((j,i,line,'hold'))
                elif re.match(r'\bborrow\b',r) and 'let' in l:events.append((j,i,line,'receive'))
    if not events:return
    first=bool(re.search(r'\b(?:before|originally|first|start|earliest|initially|beginning)\b',q,re.I))
    if len(events)==1 and events[0][-1]=='hold' and len(pattern(doc,opts))>2:return
    if first and len(events)>1:
        ask={i for a,b,i in pattern(q,opts)}
        for k,(_,person,s,_) in enumerate(events):
            if person in ask and k:return events[k-1][1],events
    return events[0 if first else -1][1],events

def solve(text,opts,m=None,prior=None):
    m=m or Memory()
    previous=old(text) if prior is None else prior
    v=answer(text,opts,m,previous)
    if v['reason']=='proposition':
        s=statement(text)
        arr=[compare(s,opt,m) for opt in opts]
        return choose([a for a,b in arr],opts,'structure',[b for a,b in arr])
    if v['reason']=='existing':return v
    doc,q=split(text)
    move=timeline(doc,q,opts)
    if move:
        idx,steps=move
        return choose([float(i==idx) for i in range(len(opts))],opts,'timeline',[steps]*len(opts))
    scores,n=signature(doc,q,opts,m)
    if n>=2 and max(p for p,t in scores)>.20:
        result=[round(a+.15*b,5) for (a,_),b in zip(scores,v['scores'])]
        return choose(result,opts,'description',[b for a,b in scores])
    return v
