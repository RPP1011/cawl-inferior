"""Read only plain Simple English Wikipedia leads. Extract roles and learn suffix correspondences by recurrence."""
import json,sqlite3,math,re,collections
from words import *
from induce import dump
from collections import Counter,defaultdict
EX=set('usually commonly often known people working place person kind type form something someone human means different parts group word called used named english time world area name make water famous born united part often example first important city population south district north town county village based american largest east west local european country place species genus family found region province history created written company states located state'.split())
HUM=re.compile(r"\b(a person|person who|somebody|someone|worker|people who|individual who|a professional|works as|profession|a specialist|a man who|woman who|a job)\b")
def load():
    db=sqlite3.connect('file:'+str(D.parent/'kb/library.db')+'?mode=ro',uri=True)
    for title,doc in db.execute("select title,substr(body,1,530) from docs where src like 'https://simple.wikipedia.org/wiki/%' order by rowid"):
        if not re.fullmatch('[A-Za-z]{3,22}',title):continue
        title=title.lower()
        lead=' '.join(doc.split())
        if len(lead)<18 or 'may refer to' in lead[:90].lower() or 'can refer to' in lead[:90].lower():continue
        if title not in words(lead[:140]):continue
        if re.search(r'\b(?:municipality|municipalities|commune|town|village|district|county|canton|province|region|city|surname|capital|born|died|league|division|river|genus|species)\b',lead[:125].lower()):continue
        yield title,lead
def cut(x,y):
    i=0
    while i<min(len(x),len(y)) and x[i]==y[i]:i+=1
    if i>=3 and i>=min(len(x),len(y))*.60 and len(x)-i<=5 and len(y)-i<=5 and x!=y:return x[i:],y[i:]
def build():
    source=dict(load());print('eligible',len(source))
    stats=Counter();links={};roles=set();prefix=defaultdict(set);examples=defaultdict(list)
    for w,text in source.items():
        info=set(content(text))
        stats.update(info)
        if HUM.search(text[:200].lower()):
            roles.add(w)
            for v in sorted(info):
                pair=cut(w,v)
                if pair and pair[0] and not same(w,v):
                    prefix[pair].add(w);examples[pair].append((w,v))
    rules=sorted([[x,y,len(ws),examples[x,y][:4]] for (x,y),ws in prefix.items() if len(ws)>=3],key=lambda a:(-a[2],a[0],a[1]))
    print(len(roles),len(rules),rules[:5])
    for w,text in source.items():
        seq=words(text[:380]);possible=Counter()
        for j,t in enumerate(seq):
            if t in STOP or t in EX or len(t)<3 or same(t,w):continue
            possible[t]+=1
        tags={}
        for t,n in possible.items():
            info=min(1,math.log((len(source)+1)/(stats[t]+1))/7.5)
            pos=seq.index(t)
            strength=info*(1 if pos<14 else .71 if pos<28 else .54)*min(1.25,1+.16*(n-1))
            if w in roles and pos<16:strength=max(strength,.57)
            if strength>.21:tags[t]=round(strength,3)
        if tags:links[w]=dict(sorted(tags.items(),key=lambda p:-p[1])[:15])
    dump('leads',links);dump('agents',dict(roles=sorted(roles),rules=rules))
    dump('examples',{w:source[w].split('. ')[0][:155] for w in sorted(roles)})
if __name__=='__main__':build()
