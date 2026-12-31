"""Take only text and possible answers; deliver a short account of evidence."""
from __future__ import annotations
from .resolve import *
from .relations import measure,passive,neg,excluded,sig,switched
from .memory import Memory
from .words import *
from collections import Counter
from functools import lru_cache
import re
def statement(question):
    quotes=re.findall(r'["“]([^"”]{10,})["”]',question)
    if quotes:return max(quotes,key=len)
    parts=[v.strip(' .:?') for v in re.split(r'[?\n:]|\. +(?=(?:Which|What|Pick|Choose|Select|Find)\b)',question) if v.strip(' .:?')]
    if not parts:return question
    return max(parts,key=lambda s:len(words(s))-(12 if re.search(r'\b(which|meaning|restate|sentence|paraphrase|closest)\b',s,re.I) else 0))
def direction(s):
    t=words(s);d=defaultdict(set)
    for i,v in enumerate(t):
        if v in ('before','after','earlier','later','following','precedes','follows','prior','until','than','below','above','higher','lower','from','to','by','with','if','unless','only','except'):
            left=[stem(w) for w in t[:i] if w not in FILL]
            right=[stem(w) for w in t[i+1:] if w not in FILL]
            if left and right:
                x,y=left[-1],right[0]
                if v in ('after','later','following','follows','below','lower','unless'):x,y=y,x
                if v in ('after','before','earlier','later','precedes','following','follows','prior','above','below','higher','lower'):d['order'].add((x,y))
                else:d[v].add((x,y))
    return d
def semmatch(text,c,m):
    info=measure(text,c,m);balance=info['balance'];risk=info['reverse']
    p=direction(text);q=direction(c)
    order=0
    for k in p.keys()&q.keys():
        if p[k]&q[k]:order+=1
        elif p[k]&{(v,u) for u,v in q[k]}:order-=1
    if order>0 or info['passive_change']:risk*=.12
    left=words(text);right=words(c)
    flags=set('only except unless never all every most some more fewer least exactly maximum always both neither either must might could cannot should may required forbidden possible allowed instead'.split())
    # Verify both event arguments and the scope of restrictions.
    special=len(flags.intersection(left)^flags.intersection(right))
    numeric=lambda w:{x for x in w if x[0].isdigit()}
    weight=balance-.48*risk-.95*info['negation']-.52*info['switched']-.27*excluded(text,c)+.48*order-.12*special
    if numeric(left)!=numeric(right):weight-=.45
    if 'and' in left and 'or' in right or 'or' in left and 'and' in right:weight-=.3
    if set(left)&{'by'}!=set(right)&{'by'} and not info['passive_change']:weight-=.12
    # Matching ordered neighbors is evidence, not a requirement for a paraphrase.
    A=sig(text);B=sig(c)
    def edges(a):return set(zip(a,a[1:]))
    weight+=.1*len(edges(A)&edges(B))/max(1,len(A)-1)
    return round(weight,6),dict(info,order=order,keyword_difference=special)
def old(q):
    try:
        from rulelab import unified
        return unified.solve(q) or {}
    except ImportError:return {}
def refscore(doc,q,opts):
    loc=bool(re.search(r'\b(where|room|location|place|building|destination|look for|find)\b',q,re.I))
    past=bool(re.search(r'\b(before|originally|previously|initially|at first|used to|beginning)\b',q,re.I))
    recipient=bool(re.search(r'\b(get|receive|got|received|have|has|holds?|holding|keeping|ends?|left with|possess|kept|carries|now|owns?|custody|given to|picked up|next|finally|borrowed)\b',q,re.I))
    source=bool(re.search(r'\b(gave|lent|loaned|sent|passed|handed|donated|delivered|from whom|borrow.* from)\b',q,re.I))
    anchors=set(stem(w) for w in salient(q))
    events=segment(doc)
    origin=recipient and source and re.search('from|by',q,re.I)
    borrow=r'(?:took|takes|accepted|borrowed|picked up|got|received|grabbed|carries|took over|claimed|still has|holds|kept|keeps|had|owned|owns|has|was handed|was given|collects|collected|uses|wore|wears|won|retrieved)'
    send=r'(?:gave|gives|handed|hands|passed|passes|lent|sent|loaned|delivered|tossed|returned|shipped|offered|sold|awarded|brought|forwarded|left|mailed|transferred|paid)'
    values=[0.]*len(opts);proof=[[] for _ in opts]
    for j,line in enumerate(events):
        low=line.lower().strip();hits=spans(low,opts);keys={stem(w) for w in salient(low)}
        shared=len(keys&anchors);hasobject=shared>0
        for a,b,i in hits:
            left,right=low[:a].strip(),low[b:].strip()
            if re.search(r"\b(?:not|never|except|without|rather than|instead of|neither|nor)\s+(?:the\s+)?$",left+' ') or re.match(r"(?:didn't|wasn't|did not|never|does not|is not|isn't|has no)\b",right):
                values[i]-=.68;proof[i].append((-.68,line));continue
            if re.search(r"\b(?:not|never|almost|intended to|planned to|might|wanted to|going to|decided against|didn't|would|could|will|if)\b",low) and 'will' not in q.lower() and 'going to' not in q.lower():continue
            r=.0
            if loc:
                if re.search(r'\b(?:in|at|on|inside|into|to|under|by|behind|beside|near|outside|above|inside of)\s*(?:the|a|an|her|his|its|our|my|their)?$',left):r=.60
                if re.search(r'\b(?:put|placed|moved|carried|hid|slipped|stored|left|dropped|set|packed|tucked|resting|stayed|remained|kept|went|goes|brought|returned|took|walked|arrived)\b',left) and r:r=1.22
                if re.search(r'\b(?:out of|from|away from)\s*(?:the|a|an)?$',left):r=-.32
                if re.search(r'\b(?:holds|contains|has|still holds|stores)\b',right[:25]):r=.87
            if re.search(r'\b'+send+r'\b',left) and (re.search(r'\b'+send+r'$|\b(?:to|with|for|over to)$',left) or re.match('the |a |an ',right)):
                r=1.14 if not source or recipient and not origin else -.28
            if re.match(r'(?:(?:still|eventually|later|finally|now|also|then|already|just|suddenly|first|actually|subsequently) )*'+borrow+r'\b',right):
                r=1 if not source or recipient else .1
            if re.match(r'(?:(?:still|later|finally|then|originally) )*'+send+r'\b',right):
                r=1.15 if source and not recipient else -.22
            if re.search(r'\b(?:from|by)$',left) and (source or origin):r=1.05
            if not r and hasobject:r=.3 if len(hits)==1 else .08
            if not r:continue
            # Recency only for a current location or possession. Keep evidence from earlier mentions.
            recency=(len(events)-1-j if past else j)/(max(1,len(events)-1))
            v=r*(1+.48*min(shared,2))*(.52+.85*recency)
            if re.search(r'\b(?:actually|instead|correction|really|finally|now|ultimately)\b',low):v*=1.34
            if v>0:values[i]=max(values[i],v)
            elif v<0:values[i]+=v
            proof[i].append((round(v,3),line))
    return list(zip(values,proof))
def choose(values,opts,why,evidence):
    idx=max(range(len(opts)),key=values.__getitem__)
    return dict(pred=idx,answer=opts[idx],reason=why,scores=[round(x,4) for x in values],evidence=evidence[idx])
def answer(text,options,m=None,previous=None):
    if not isinstance(text,str) or len(text)>12000 or not isinstance(options,list) or not 2<=len(options)<=12 or any(not isinstance(v,str) or not v.strip() or len(v)>1200 for v in options):raise ValueError('请输入题目和2至12个候选。')
    m=m or Memory();q=text.strip()
    if sum(len(words(o))>=5 for o in options)>=len(options)-1 and (re.search(r'\b(?:restate\w*|equivalent|means?|same|meaning|expresses|conveys|summary|summari\w*|paraphras\w*|statement|sentence|accurate|wording|closest|rewrite|says|consistent|describes|version|preserve\w*)\b',q,re.I) or sum(len(words(o)) for o in options)>len(words(q))*1.5):
        s=statement(q);arr=[semmatch(s,o,m) for o in options]
        return choose([x for x,y in arr],options,'proposition',[y for x,y in arr])
    doc,question=split(q)
    prior=previous if previous is not None else old(q)
    original=key(str(prior.get('answer') or ''))
    mapped=[i for i,s in enumerate(options) if key(s)==original]
    if len(mapped)==1 and original:
        return choose([float(i==mapped[0]) for i in range(len(options))],options,'existing',[prior.get('steps',[])]*len(options))
    facts=find(doc,question,options,m);situ=refscore(doc,question,options);topic=outside(doc,question,options,m)
    seen=sum(key(x) in key(doc) for x in options)
    ranks=[];proof=[]
    for i,o in enumerate(options):
        val,fproof=facts[i];event,eproof=situ[i];general,links=topic[i]
        if len(mapped)==1 and i==mapped[0]:event+=.7
        degree=general*(.11 if seen>=2 else 1)
        score=val*1.36+event+degree
        ranks.append(score);proof.append(dict(links=fproof,events=eproof,topic=links,contributions=[round(v,4) for v in (val*1.36,event,degree)]))
    return choose(ranks,options,'binding',proof)
