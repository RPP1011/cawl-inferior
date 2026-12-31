"""Resolve residual sets, time windows, attributes and nested movable containers.
This extension was developed after examining the difficult reference tasks.
"""
from __future__ import annotations
import re
from scene import key
from situation import execute
from language import clauses,clean,GIVE
from bind import PACK,PUT,CARRY
WEEK='monday tuesday wednesday thursday friday saturday sunday'.split()
def unique_set(lines,q):
    if not re.search(r'\b(?:left|remaining|last|unclaimed|leftover|store|lock|keep|default|leave|left over|still|uncollected|unclaimed|nobody|unpicked|other|unused|unassigned|put away)\b',' '.join(lines)+' '+q):return
    if not re.search(r'what|which|how many',q):return
    terms=[];idx=-1
    for idx,line in enumerate(lines):
        heads=re.findall(r'\b(?:a|an|the) ([\w-]+)(?=,| and | or |$)',line)
        if len(heads)>=3 and len(set(heads))==len(heads):terms=heads;break
    if not terms:return
    rows=[(idx+1,'take','pool',x) for x in terms]
    for i,s in enumerate(lines[idx+1:],idx+2):
        for x in terms:
            if not re.search(r'\b'+re.escape(x)+r'\b',s):continue
            if re.search(r'\b(?:never|not|neither|declined|rejected|refused|ignored|except|remained|unclaimed|wanted but)\b',s):return
            if re.search(r'\b(?:chose|claimed|collected|took|picked|carried|grabbed|helped|wore|put on|got|owner|owners|went|used|ate|selected|won|removed|sold|bought|given|gave|handed|offered|packed|kept|received|drew|assigned|chose|had|chosen|decided on|borrowed|gets|eats|takes|selected)\b',s):
                rows.append((i,'take','allocated',x))
    return execute(rows,('list','pool'))
def nested(lines,q):
    m=re.search(r'\b(?:where (?:did .+? (?:deliver|leave|put|take|place)|would i find|can i find|should i look for|is|was|are|were)|(?:which|what) (?:\w+) (?:got|received|contains|held|holds)) (?:the |a |an |my |our )?([\w-]+)',q)
    if not m:return
    obj=m[1]
    rows=[];contains=set();loc=set();moving=set()
    # A nested prepositional phrase defines a chain, e.g. X in Y inside Z.
    for i,s in enumerate(lines,1):
        s=re.sub(r'\b(?:of )?(?:the|our|my|his|her|their|a|an|\w+’s|\w+\'s|empty|unopened|closed|sealed|hidden|intact|little|large|small|red|green|blue|yellow|old|new) ','',s)
        s=re.sub(r"\b(?:\w+'s|\w+’s) ",'',s)
        s=re.sub(r'\b(\w+) of \w+ (?:in|inside) ',r'\1 in ',s)
        s=re.sub(r'\b(?:after|before|while) [^,]{1,60}, ','',s)
        s=re.sub(r'\b(?:from|at) \w+ (?=was|is|went|got|in|inside) ','',s)
        s=re.sub(r'\b(?:was|is) (?:kept|placed|filed|hidden|locked|left|zipped|tucked|stored|put|dropped|sealed) ','',s)
        s=re.sub(r'\b(?:among|between) \w+ (?:inside|in) ', 'in ',s)
        s=re.sub(r'\b(?:dropped|dropping|drop) off ','left ',s)
        for a,b in re.findall(r"\b(\w+) (?:holds?|held|contained|contains) (\w+)",s):
            if b==obj:rows.append((i,'inside',b,a));contains.add(a)
        for m in re.finditer(r'(?=(?:^|\b)([\w-]+) (?:was |is |went |got |sits |lay |stayed )?(in|inside|within|into|on|at|to|onto|under) ([\w-]+))',s):
            a,link,b=m.groups()
            if a in ('it','them') and len(contains)==1:a=next(iter(contains))
            if a!=obj and a not in contains:continue
            if b in ('a','an','the','one','there','other','that','those','in','and'):continue
            if link in ('in','into','inside','within') and (a==obj or re.fullmatch(PACK,b)):
                rows.append((i,'inside',a,b));contains.add(b)
            else:rows.append((i,'at',a,b));loc.add(a)
        if re.search(r'\b(?:unpacked|emptied|took out|removed|pulled out|opened)\b',s):return
    if not contains or not loc:return
    out=execute(rows,('where',obj))
    if out and out['confidence']=='high':return out
def timed(lines,q):
    if not q.startswith(('who ','which person ')):return
    end=None;target_day=next((i for i,d in enumerate(WEEK) if d in q),None)
    mid=re.search('midpoint|halfway|during|in the middle|partway',q)
    pre=re.search(r'\bbefore\b',q)
    if not (mid or pre or target_day is not None):return
    rows=[];t=0;who=None
    for s in lines:
        if mid and re.search(r'\b(?:then )?(?:returned|gave back|handed back|got it back)\b',s):end=t;break
        if pre and re.search(r'\b(?:returned|took it back|got it back|reclaimed)\b',s):end=t;break
        for phrase in re.split(r', (?:when )?| and | then | until ',s):
            day=next((i for i,d in enumerate(WEEK) if d in phrase),None)
            if target_day is not None and day!=None and day>target_day:end=t;break
            to=re.search(r'\b(?:passed|handed|gave|lent|returned|sent|offered|transferred|sold|brought|delivered|mailed|shipped|tossed|gave back|left) (?:\w+ ){1,5}?to (\w+)',phrase)
            let=re.search(r'\b(?:lent|let|handed|gave) (\w+) (?:take|use|borrow|on|the|a|her|his|an)\b',phrase)
            got=re.search(r"(\w+) (?:took|borrowed|received|held|had|kept|got|picked up|accepted) ",phrase)
            m=to or let or got
            if m and m[1] not in ('he','she','it','they','that','who','official','the','a','an','until','immediately','him','her'):
                t+=1
                rows.append((t,'give',who,'object',m[1]) if who else (t,'take',m[1],'object'))
                who=m[1]
        if end!=None:break
    if not rows or end==None:return
    # Only the events before the bound enter the answer.
    return execute(rows,('owner','object'),until=end)
def attributed(lines,q):
    text=' '.join(lines);rows=[];tags=[]
    if not re.search('who |which |where ',q):return
    for i,s in enumerate(lines,1):
        for pattern,kind in [(r"\b(\w+) (?:runs|works|operates|is in charge of|handles|manages|takes care of) (?:the )?(\w+)",'job'),
                             (r"\b(\w+) (?:wore|wears|was dressed in|is wearing|was wearing|is dressed in) (?:a |the )?(\w+)",'clothes'),
                             (r"\b(\w+) (?:has |had |with )?(?:a |an )(\w+) (?:front )?(?:door|one)\b",'door'),
                             (r"\b(\w+)['’]s (?:door )?(?:is|was) (\w+)",'door')]:
            for m in re.finditer(pattern,s):
                name,v=m.groups()
                if name in ('with','has','had','is','the','and','at','for','to','in','a','her','whose','person','one'):continue
                if v=='lighting':v='lights'
                rows.append((i,'prop',name,v,kind))
                if (v,kind) not in tags:tags.append((v,kind))
        if 'dressed in' in s:
            for m in re.finditer(r' and (\w+) in (\w+)',s):
                rows.append((i,'prop',m[1],m[2],'clothes'));tags.append((m[2],'clothes'))
    if len(tags)<2:return
    refs=[]
    for v,k in tags:
        c=re.escape(v)
        if k=='job':pattern=r'(?:operating|running|working|handling) (?:the )?'+c+r'\b|'+c+r' (?:operator|technician)'
        elif k=='clothes':pattern=r'(?:cousin|person|one|woman|man|boy|girl|friend|child|student|player|dancer|visitor|guest) (?:in|wearing) '+c+r'\b'
        else:pattern=r'(?:one |address |building |house )?with (?:the |a |an )?'+c+r' (?:front )?door'
        if re.search(pattern,text):refs.append((v,k))
    if len(refs)!=1:return
    v,k=refs[0]
    if k=='door':
        rows.append((len(lines)+1,'at','delivery','@'+k+'='+v));return execute(rows,('where','delivery'))
    if not re.search(r'handed|gave|give|delivered|took|brought|passed|put|sent',text):return
    rows.append((len(lines)+1,'take','@'+k+'='+v,'object'))
    return execute(rows,('owner','object'))
def read(text):
    if len(text)>1400 or re.search('[一-鿿]',text):return
    ls=[clean(s) for s in clauses(text)]
    if len(ls)<2:return
    q=ls.pop()
    for f in (unique_set,timed,attributed,nested):
        out=f(ls,q)
        if out:
            out['method']=f.__name__
            return out
