"""Distinguish which words participate, in which direction, and which alternatives are licensed."""
import re,math
from collections import Counter
from .words import *
NEG=set('no not never neither nobody none nowhere without cannot hardly nothing unable lacks absent except excluding'.split())
OMIT=FILL|set('am an been any who by which while currently also have had being his about as into out from near onto next him it them this her there someone seen during some its doing through very that you wearing other along then'.split())|NEG
def clean(s):
    return re.sub(r"\b(\w+)n['’]t\b",r"\1 not",s.lower()).replace('no one','nobody')
def neg(s):return bool(NEG.intersection(words(clean(s))))
def tokens(s):return [w for w in words(clean(s)) if w not in OMIT]
def sig(s):return [stem(t) for t in tokens(s)]
def reverse(left,right):
    # One-word pivots whose arguments are exchanged. Moving a whole adjunct together is cheaper.
    A=sig(left);B=sig(right)
    keep={a for a in set(A)&set(B) if A.count(a)==B.count(a)==1}
    a=[w for w in A if w in keep];b=[w for w in B if w in keep]
    p={x:i for i,x in enumerate(b)}
    inversions=[(x,y) for i,x in enumerate(a) for y in a[i+1:] if p[x]>p[y]]
    if not inversions:return (0.,0,0)
    # Delete terms with a moved argument; detect crossing discontinuities and reversal within phrases.
    blocks=[];last=-2
    for v in a:
        if p[v]!=last+1:blocks.append([])
        blocks[-1].append(v);last=p[v]
    swap=any(p[x]>p[y]>p[z] for i,x in enumerate(a) for j,y in enumerate(a[i+1:],i+1) for z in a[j+1:])
    direction=sum(1 for x,y in inversions if x.isdigit() and y.isdigit())
    adj=sum(1 for i,x in enumerate(a[:-1]) if p[x]==p[a[i+1]]+1)
    score=(1.1 if swap else .0)+min(.5,.16*max(0,len(blocks)-2))+.7*min(direction,1)+.42*min(adj,1)
    return score,len(inversions),len(blocks)
def roles(s):
    toks=words(clean(s));d={}
    for i,w in enumerate(toks):
        if w in 'from to with by against than for before after during under over between into on at in near through until since until'.split():
            tail=[stem(t) for t in toks[i+1:i+5] if t not in OMIT]
            if tail:d.setdefault(w,set()).add(tail[0])
    return d
def switched(a,b):
    A,B=roles(a),roles(b)
    return any(A[p]&B[q] and B[p]&A[q] and not A[p]&B[p] for p in A.keys()&B.keys() for q in A.keys()&B.keys() if p!=q)
def passive(s):return re.search(r'\b(?:being |is |was |were |are |been |gets? )?\w+(?:ed|en|wn|nt|lt|ld|pt) by\b',s.lower()) is not None
def contrast(a,b):
    return int(neg(a)!=neg(b))
def measure(a,b,m):
    x=tokens(a);y=tokens(b)
    matched=m.align(x,y,'covers')
    hit=sum(p for i,j,p in matched)
    cover=hit/max(len(y),1);both=2*hit/max(1,len(x)+len(y))
    return dict(coverage=round(cover,5),balance=round(both,5),negation=contrast(a,b),reverse=reverse(a,b)[0],
                switched=switched(a,b),passive_change=passive(a)!=passive(b),words=[(x[i],y[j],round(p,4)) for i,j,p in matched])
def excluded(a,b):
    x,y=set(words(a)),set(words(b))
    for group in ('men women','man woman','male female','boy girl','standing sitting lying','before after','behind front','inside outside','entering leaving','rising falling','empty full','on off','black white red green yellow blue'):
        g=set(group.split())
        if len(g&x)==len(g&y)==1 and g&x!=g&y:return True
    return False
def infer(a,b,m):
    r=measure(a,b,m);cov=r['coverage'];ratio=r['balance']
    if excluded(a,b):pred=1
    elif r['negation']:pred=2 if (cov>=.65 and ratio>=.55 or ratio>=.71) else 1
    elif (r['switched'] or r['reverse']>=1.2 and not r['passive_change']):pred=1
    elif r['passive_change'] and cov>=.62 and ratio>.6:pred=0
    elif cov>=.84 or cov>=.75 and ratio>=.765:pred=0
    else:pred=1
    return dict(pred=pred,**r)
def equivalent(a,b,m):
    r=measure(a,b,m)
    diff=r['reverse']
    if r['switched']:diff+=1.
    if r['passive_change'] and 'by' in words(a+' '+b):diff*=.55
    # Detect an individual reassignment while preserving most of the surrounding clause.
    anchors={stem(t) for t in re.findall(r'\b(?:[A-Z][\w]+|\d+)\b',a) if t.lower() not in OMIT}
    x=[w for w in sig(a) if w in anchors];y=[w for w in sig(b) if w in anchors]
    if x!=y and len(set(x)&set(y))>=2 and set(x)==set(y) and diff>.12:diff+=.35
    if len(x)>=2 and set(x)!=set(y) and (set(x)-set(y)) and set(y)-set(x):diff+=.46
    if contrast(a,b):diff+=2
    score=r['balance']-.30*diff
    return dict(pred=int(score>=.765),score=round(score,5),risk=diff,**r)
