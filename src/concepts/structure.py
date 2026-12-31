"""Compare semantic operators independently of the vocabulary of the participants."""
from .reader import statement,semmatch
from .relations import passive,neg,sig
from .words import *
from collections import Counter
def strip(s):
    s=s.lower().replace('’',"'").replace("n't",' not')
    return ' '.join(words(s))
def detect(s,groups):
    for k,keys in groups:
        if re.search(r'\b(?:'+keys+r')\b',s):return k
def quant(s):
    return detect(s,[('partial',r'not (?:all|every|each)|some .*?not|at least one .*?(?:not|without|lacks?)|not everyone'),
                     ('none',r'no|neither|none|nobody|never|not a single|nothing'),
                     ('all',r'all|each|every|everyone|both'),('some',r'some|at least one|someone|a few')])
def limit(s):
    return detect(s,[('min','at least|no fewer than|no less than|or more|or higher|minimum|not less than'),
                     ('max','at most|no more than|or fewer|or less|up to|or lower|maximum|not more than'),
                     ('exact','exactly|precisely'),('under','less than|fewer than|under|below'),
                     ('over','more than|over|above|exceed')])
def modal(s):
    return detect(s,[('require','only if|required|requires?|must|has to|have to|necessary|need to|prerequisite|unless|cannot .* without'),
                     ('permit','permits?|allows?|may|can|allowed|permission|free to|authorized|go ahead'),
                     ('ban',r'forbid\w*|barred|prohibit\w*|not allowed|cannot|not permitted|cannot be|can not|must not'),
                     ('desire',r'asks?|asked|wants?|request\w*|wish\w*'),('oblige','compels?|forces?|forced|ordered')])
def direction(s):
    pattern=r'\b(before|after|prior to|following|earlier than|later than|ahead of|behind|precedes?|follows?|higher than|lower than|above|below|left of|right of|more\b.{0,25}?than|less\b.{0,25}?than|\w+er\b.{0,15}?than)\b'
    m=re.search(pattern,s)
    if not m:return
    a=s[:m.start()];b=s[m.end():]
    plus=m[0].split()[0] in 'before prior earlier ahead precedes precede higher above left more greater taller larger longer faster bigger older cheaper heavier wider'.split()
    if not a.strip() and ',' in b:b,a=b.split(',',1)
    if not a.strip() or not b.strip():return
    return (a,b) if plus else (b,a)
def antonym(s):
    return detect(s,[('mutual',r'each other|one another|mutual\w*'),('out',r'sends?|sent|gave|gives?|gave|handed|hands|provides?|supplies|supplied|sells?|sold|lent|offers?|offered|delivers?|delivered|lends?|lending|ships?|shipped'),
                     ('in',r'received|receives?|receiving|took|takes?|got|gets?|accepts?|buys?|bought|obtained|borrow\w*|acquire\w*')])
def markers(s):
    z=strip(s)
    trans=antonym(z)
    if trans=='out' and passive(s):trans='in'
    return dict(quant=quant(z),bound=limit(z),modal=modal(z),flow=trans,order=direction(s.lower()),
                cause=bool(re.search(r'\b(?:because|so that|reason|cause\w*|result\w*|led to|due to|therefore)\b',z)),
                condition=bool(re.search(r'\b(?:if|unless|provided|prerequisite|whenever|without|requires?|condition)\b',z)))
def labels(a,b):
    seq=[t for t in sig(a) if t not in ('same','more','less','time','before','after','than','only','each','all')]
    other=sig(b)
    return [x for x in seq if x in other and seq.count(x)==other.count(x)==1]
def polarity(a,b):
    return 1 if a==b else -1
def compare(a,b,m):
    sc,detail=semmatch(a,b,m)
    l=markers(a);r=markers(b);ops=[]
    common=labels(a,b);other=labels(b,a)
    # Track the order of referents even across passivization and changes of predicate.
    changed=len(common)>1 and other.index(common[0])>other.index(common[1])
    flip=passive(a)!=passive(b)
    if l['order'] and r['order']:
        A,B=l['order'];C,E=r['order']
        evidence=lambda x,y:len(set(sig(x))&set(sig(y)))
        alignment=evidence(A,C)+evidence(B,E)-evidence(A,E)-evidence(B,C)
        if alignment:
            sc=detail['balance']+.85*(1 if alignment>0 else -1)-.75*detail['negation']
            ops.append(('direction',alignment))
    elif bool(l['order'])!=bool(r['order']):sc-=.59
    if l['flow'] or r['flow']:
        if 'mutual' in (l['flow'],r['flow']) and l['flow']!=r['flow']:sc-=1.5
        elif l['flow'] and r['flow'] and len(common)>=2:
            invert=l['flow']!=r['flow'];consistent=invert==changed
            sc=detail['balance']+.68*(1 if consistent else -1)-.82*detail['negation'];ops.append(('same_transfer',consistent))
    if not any(k in ('direction','same_transfer') for k,x in ops):
        # When a comparison is restated in the passive, the two argument places exchange.
        if len(common)>1:
            if flip and changed:sc+=.59;ops.append(('passive',True))
            elif changed:sc-=.5
        for key,w in [('quant',.48),('bound',.64),('modal',.6)]:
            x,y=l[key],r[key]
            if x and y:
                sc+=w*polarity(x,y);ops.append((key,x==y))
            elif x or y:sc-=.24*w
        if l['quant']==r['quant']=='partial' or l['quant']==r['quant']=='none':
            sc+=.8*detail['negation']
        if l['condition']!=r['condition']:sc-=.45
    if l['cause']!=r['cause']:sc-=.35
    # Compare participant names separately from content words.
    def names(s):return [x.lower() for x in re.findall(r"\b[A-Z][a-z]+\b",s) if x.lower() not in STOP|{'before','after','under','every','each','both','not','only','until','either','neither','no','when','unless','without'}]
    u,v=names(a),names(b)
    if set(u)==set(v) and len(set(u))>=2 and not l['order'] and not l['flow'] and u[0]!=v[0] and not flip:sc-=.53
    detail.update(tests=ops)
    return round(sc,5),detail
