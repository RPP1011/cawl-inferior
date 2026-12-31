"""Map a description to a participant using evidence found elsewhere in the same passage."""
from .memory import Memory
from .words import *
import re,math
from collections import defaultdict
EXCLUDE=set('first then later new originally last second next after before back already today someone person place people everyone morning afternoon evening tomorrow never yesterday also do did does only still was kept gave brought got left sent put pick took hand handed passed let gave give left moved delivered went brought turn left came looked got each end find arrive returned right now final finally really day used find bought had until following rather choose person item job thing object room one found their come back gave rather told takes wanted needed told asked'.split())
def key(s):return ' '.join(words(s))
def salient(s):return [v for v in content(s) if v not in EXCLUDE]
def spans(line,opts):
    hits=[]
    for i,opt in enumerate(opts):
        opt=key(opt).removeprefix('the ').removeprefix('a ').removeprefix('an ')
        if not opt:continue
        for m in re.finditer(r'(?<!\w)'+re.escape(opt)+r'(?!\w)',line,re.I):hits.append((m.start(),m.end(),i))
    return sorted(hits)
def split(s):
    end=list(re.finditer(r"(?i)(?:^|[?!.:;\n]\s*|\s+)(who(?:se|m)?|where|which|when|what|why|how|at what|to whom|from whom|in which|by whom)\b",s.strip()))
    chunks=re.split(r'[.!?\n]+\s*',s.strip(' \n?.!'))
    if len(chunks)>1 and len(chunks[-1].split())>=2:return '. '.join(chunks[:-1]),chunks[-1]
    if end:
        j=end[-1].start()
        if j>3:return s[:j],s[j:]
    return s,''
def segment(text):
    return [s.strip() for s in re.split(r'(?i)[.;!?\n]+|\b(?:whereas|while|but|then|instead|meanwhile|however|afterwards)\b|,\s*(?=and\b|or\b)',text) if s.strip()]
def information(doc,q,opts):
    choices=set(t for o in opts for t in words(o));tags=defaultdict(list);unbound=[]
    for line in segment(doc):
        low=line.lower().replace('’',"'")
        hits=spans(low,opts)
        if not hits:unbound.append(line);continue
        for j,(a,b,i) in enumerate(hits):
            prev=hits[j-1][1] if j else 0;end=hits[j+1][0] if j+1<len(hits) else len(low)
            l=low[prev:a];r=low[b:end]
            left=re.split(r'\b(?:and|or|as well as)\b|,',l)
            right=re.split(r'\b(?:and|or|as well as)\b|,',r)
            # Split descriptions on coordination. When the name ends its clause, also use the phrase before it.
            ls=left[-1].strip();rs=right[0].strip()
            if not rs and len(right)>1:rs=right[1].strip()
            if not ls and len(left)>1:ls=left[-2].strip()
            for side,v in [('R',rs),('L',ls)]:
                if not v:continue
                if side=='L' and j and len(left)==1:
                    if not re.search(r'\b(to|with|from|by|for|at|inside|in|on)\s*$',v):continue
                if j and side=='L' and ls and len(left)>1 and not left[-1].strip():continue
                tags[i].append((v,side,line))
    return tags,unbound,choices
def find(doc,q,opts,m):
    tags,unbound,choices=information(doc,q,opts)
    features={i:[] for i in range(len(opts))};freq=defaultdict(set)
    for i in features:
        for phrase,side,line in tags[i]:
            for w in salient(phrase):
                if w in choices:continue
                sign=-1 if re.search(r"\b(?:not|never|no)\s+(?:a |the |an )?"+re.escape(w)+r"\b",phrase) else 1
                features[i].append((w,sign*(1 if side=='R' else .92),line));freq[stem(w)].add(i)
    # Terms in the question, unattached events and descriptions used in place of a person's name.
    focus=[(w,1.2,None) for w in salient(q) if w not in choices]
    for s in unbound:
        focus.extend((w,.93,s) for w in salient(s) if w not in choices)
    for line in segment(doc):
        s=line.lower()
        for match in re.finditer(r"\b(?:to|for|from|by|with|whoever|whomever|who|the one who|the person who) (?:the |our |a |an )?([a-z' -]{3,60})",s):
            focus.extend((w,1.04,line) for w in salient(match[1])[:4] if w not in choices)
    ranked=[]
    for i,o in enumerate(opts):
        edges=[];used=set();terms=set()
        for u,p,line in features[i]:
            for v,f,src in focus:
                if src==line:continue
                s=m.pair(v,u,'topic')
                if s<.13:continue
                weight=s*f*p/(max(1,len(freq[stem(u)]))**.85)
                edges.append((weight,u,v,line))
        proof=[];score=0
        for val,u,v,line in sorted(edges,key=lambda e:-abs(e[0])):
            if stem(v) in used or stem(u) in terms:continue
            used.add(stem(v));terms.add(stem(u));proof.append([u,v,round(val,3),line]);score+=val
            if len(proof)>=5:break
        ranked.append((round(score,5),proof))
    return ranked
def outside(doc,q,opts,m):
    # A candidate can itself be an unseen object or role.
    focus=sorted(set(salient(q)+salient(doc))-{'best','definition','description','refers','fits','defined','described','word','following','answer','term'});out=[]
    for o in opts:
        x=salient(o);items=[]
        for a in x:
            e=[(m.pair(a,b,'topic'),a,b) for b in focus if not same(a,b)]
            if e:items.extend([z for z in sorted(e,reverse=True)[:5] if z[0]>.12])
        related=sum(t[0]**2 for t in items)/max(1,len(x))
        out.append((related,items))
    return out
