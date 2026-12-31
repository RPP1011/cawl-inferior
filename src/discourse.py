"""Resolve ellipsis and synonyms before composing relations. No option strings are required."""
from __future__ import annotations
import collections,re,itertools
import language as L
from scene import key,Frame,World,union,AX
from language import query,infer,parse,clauses

# Every comparison is directed towards the *smaller* argument on its own scale.
SCALES={
  'height':('taller higher tallest highest taller_than higher_than','lower shorter lowest shortest'),
  'time':('later after last latest slower slowest behind after_that','earlier before first earliest faster fastest ahead_of ahead sooner quickest quickest_than'),
  'mass':('heavier heaviest weightier','lighter lightest'),
  'age':('older oldest eldest elder','younger youngest newer newest'),
  'length':('longer longest','shorter shortest'),
  'size':('larger bigger largest biggest wider widest','smaller smallest narrower narrowest'),
  'cost':('more_expensive pricier costlier priciest most_expensive','less_expensive cheaper cheapest least_expensive'),
  'score':('more higher most highest greater greatest better best','less lower fewer fewest least lowest worse worst'),
  'line':('right_of right rightmost behind','left_of left leftmost ahead_of'),
}
TOK=collections.defaultdict(list)
for axis,(positive,negative) in SCALES.items():
    for sign,group in [(1,positive),(-1,negative)]:
        for token in group.split():TOK[token.replace('_',' ')].append((axis,sign))
ORD={'first':1,'second':2,'third':3,'fourth':4,'fifth':5,'last':-1,'second to last':-2,'penultimate':-2}
REL='|'.join(sorted(TOK,key=len,reverse=True))
def np(s):
    s=key(s).replace('’',"'")
    s=re.sub(r"(?:'s| was| is| did| today| in the end| of all| in line| of the three| of the four)$",'',s)
    return re.sub(r'^(?:then |also |both |but |and |only |just |the |either |while |even )+','',s).strip(' :,')
def pick_axis(body,q):
    both=body+' '+q
    for a,w in [('cost','cost|price|expensive|cheap|pric|sell'),('score','scor|point|grade|mark'),('line','left of|right of|queue|line up|stands|sits|sitting|position'),('length','length|longer|longest'),('mass','weigh|heav|lighter|lightest'),('time','finish|runner|race|arriv|earl|later|time|faster|slower|ran|depart|before|after|first|last'),('height','height|tall|short|high'),('age','elder|old|young|age')]:
        if re.search(r'\b(?:'+w+')',both):return a
    return ''
def relation(s,axis):
    s=s.strip(' ,')
    s=re.sub(r'\b(?:much|a little|a bit|slightly|considerably|far|somewhat|immediately|directly|just|also|only|clearly|still) ','',s)
    s=re.sub(r'\b(?:weighs?|weighed) (more|less) than',lambda m:('is heavier than' if m[1]=='more' else 'is lighter than'),s)
    s=re.sub(r'\b(?:costs?|cost|is priced|sells for) (more|less|higher|lower) than',lambda m:('is pricier than' if m[1] in ('more','higher') else 'is cheaper than'),s)
    s=re.sub(r'\b(?:is|was|sits|stands|sat|stood|lies) (?:to the |on the )?(left|right) of',r'is \1 of',s)
    if m:=re.fullmatch(r'(.+?) (outweighs|outweighed|outscored|topped|surpassed|outran|outpaced|beat|beats|defeated|preceded|follows|followed|trails|trailed|precedes|outlived) (.+)',s):
        a,v,b=m.groups();ax='mass' if v.startswith('outweigh') else 'age' if v=='outlived' else axis or 'time'
        sign=1 if ax in ('score','mass','age') or v.startswith(('follow','trail')) else -1
        return np(a),np(b),ax,sign
    if m:=re.fullmatch(r'(.+?) (?:was|is) (?:beaten|overtaken|outpaced|outrun|preceded) by (.+)',s):
        return np(m[2]),np(m[1]),axis or 'time',1 if axis=='score' else -1
    v=r'(?:is|are|was|were|seems|appears|looks|ranks|ranked|stands|stood|sits|sat|lies|came in|came|comes|finished|finishes|got there|arrived|arrives|started|starts|left|leaves|ran|runs|reached the finish line|crossed the line|crossed the finish line|placed|scored|ended|departed|went|took place|weighs|costs|weighed|has|had|did|got|happened)'
    if m:=re.fullmatch(r'(.+?) (?:(?:'+v+r') )?(?:the )?('+REL+r')(?: than| of)? (.+)',s):
        a,t,b=m.groups();a=re.sub(r' '+v+'$','',a)
        if t in ('first','last'):return
        if t in ('more','less','fewer') and ' than ' in b:b=b.split(' than ',1)[1]
        pos=[pair for pair in TOK[t] if pair[0]==axis] or TOK[t];ax,sign=pos[0]
        if t in ('more','less') and axis in ('cost','mass','score','length'):ax=axis
        if t=='after' and len(a.split())>4:return
        return np(a),np(b),ax,sign
def aliases(names,x):
    if x in names:return x
    found=[n for n in names if x in n.split() or n.endswith(' '+x) or x.endswith(' '+n)]
    return found[0] if len(found)==1 else x
def order_answer(text):
    lines=clauses(text)
    if len(lines)<2:return
    q=L.clean(lines.pop()).replace('’',"'")
    if not re.match('who|what|which|of |between |is |did |whose|among ',q):return
    body=' '.join(lines).lower()
    axis=pick_axis(body,q)
    changes=[];subject=None;topic=None;pending=[];events=[];ordered=[]
    for i,raw in enumerate(lines,1):
        s=L.clean(raw).replace('’',"'")
        if 'in that order' in s or 'in this order' in s:
            listing=re.split(' in (?:that|this) order',s)[0].split('with ')[-1].split(':')[-1]
            listing=re.split(' (?:arrived|finished|ran|stood|sat|lined|went|attended|gave|presented|were|spoke|appeared|took|led|started|entered) ',listing)[0]
            ordered=[np(k) for k in re.split(r', (?:and )?| and ',listing) if np(k)]
            if len(ordered)>1:continue
        if ordered and (m:=re.search(r'(\w+) (?:swapped|switched|traded|exchanged) (?:places|positions|seats) with (\w+)',s)):
            if m[1] in ordered and m[2] in ordered:
                a,b=ordered.index(m[1]),ordered.index(m[2]);ordered[a],ordered[b]=ordered[b],ordered[a]
            continue
        s=re.sub(r"(\w+), who ",r"\1, \1 ",s)
        s=re.sub(r" (?:in speed|in height|in weight|in age|in price|in points|in size|in cost)(?=,|$)","",s)
        for clause in re.split(r',? (?:but|and|while|whereas|yet) |, ',s):
            if not clause:continue
            if subject:
                clause=re.sub(r'^(?:she|he|it|they|this one)\b',subject,clause)
                if re.match(r'(?:is |was |outweighs |has |weighs |costs |scored |looks |(?:'+REL+r')\b)',clause):clause=subject+' '+clause
            if topic:clause=re.sub(r'\bone\b',topic,clause)
            if m:=re.fullmatch(r'(.+?) (?:finished|came in|came|left|was|arrived|ranked|placed|departed|went|got there) (?:the )?(first|last)',clause):
                pending.append((np(m[1]),m[2],i));continue
            rel=relation(clause,axis)
            if not rel:continue
            a,b,ax,d=rel;subject=a
            if len(a.split())==2:topic=a.split()[-1]
            if not a or not b or len(a.split())>5 or len(b.split())>6:continue
            if a==b:continue
            events.append((a,b,ax,d,i,raw))
    if ordered and len(ordered)>1:
        for a,b in zip(ordered,ordered[1:]):events.append((a,b,'time',-1,1,' → '.join(ordered)))
    if not events:return
    def match_term():
        for t in sorted(TOK,key=len,reverse=True):
            if re.search(r'\b'+t+r'\b',q):return t
    term=match_term()
    if 'runner-up' in q:q=q.replace('runner-up','second')
    if 'won' in q or 'winner' in q:term='best' if axis=='score' else 'first'
    if 'between' in q or 'in the middle' in q:term='left'
    if not term and not re.search('second|third|fourth|last|penultimate|heaviest|weighs|longest|cheapest',q):return
    ax=collections.Counter(r[2] for r in events).most_common(1)[0][0]
    if term and ax not in dict(TOK[term]) and term not in ('first','last','most','least','after','before','right','left','behind','ahead of'):return
    sign=dict(TOK[term]).get(ax) if term else None
    if not sign:sign=1 if ax=='score' else -1
    names=list(dict.fromkeys(v for e in events if e[2]==ax for v in e[:2]))
    names.extend(a for a,t,i in pending if a not in names)
    if not 2<=len(names)<=24:return
    w=World()
    for a,b,dim,d,i,s in events:
        if dim==ax:w.apply(Frame(i,'gt',(a,b,ax) if d>0 else (b,a,ax),(i,)))
    for a,side,i in pending:
        for b in names:
            if a!=b:w.apply(Frame(i,'gt',(a,b,ax) if side=='last' else (b,a,ax),(i,)))
    graph=w.ranks[ax]
    def higher(a,b):return bool(w.prove(graph,a,b))
    desc=sorted(names,key=lambda n:-sum(higher(n,k) for k in names))
    if any(higher(y,x) for x,y in zip(desc,desc[1:])):return
    mentioning=[a for a in names if re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',q)]
    result=None
    if ('between' in q or 'middle' in q) and len(mentioning)==2:
        a,b=mentioning
        c=[n for n in names if (higher(a,n) and higher(n,b)) or (higher(b,n) and higher(n,a))]
        if len(c)==1:result=c[0]
    elif 'middle' in q and len(names)%2==1 and all(higher(x,y) for x,y in zip(desc,desc[1:])):result=desc[len(desc)//2]
    elif 'between' in q and len(mentioning)!=2:return
    elif len(mentioning)==1 and re.search(r'(?:before|after|behind|ahead of|left of|right of)\b',q):
        a=mentioning[0];delta=-1 if re.search(r'after|behind|right of',q) else 1
        b=desc.index(a)+delta
        if 0<=b<len(desc) and all(higher(x,y) for x,y in zip(desc,desc[1:])):result=desc[b]
    elif re.match(r'(?:is|did|was) ',q):
        return
    else:
        if len(mentioning)==2 and re.search(r'\bor\b|between',q):names=mentioning
        index=next((j for k,j in ORD.items() if k not in ('last','first') and k in q),1)
        if term=='last' and ax!='score':sign=1
        if index<0:index=-index;sign=1 if ax!='score' else -1
        for n in names:
            n_plus=sum(higher(a,n) for a in names)
            n_minus=sum(higher(n,a) for a in names)
            if n_plus+n_minus!=len(names)-1:continue
            if (n_plus if sign>0 else n_minus)==index-1:
                result=n;break
    if not result:return
    return dict(answer=result,engine='relations',kind=ax,confidence='high',facts=[vars(f) for f in w.events],support=sorted(set(f.line for f in w.events)),steps=[f.render() for f in w.events]+['仅当已知关系能唯一确定所问名次时才采用。'])

def expand(text):
    # Restore omitted subjects, relative pronouns and verbs shared by two objects.
    s=re.sub(r', and (?=he |she |they |it )','; ',text)
    s=re.sub(r" (wore|wears) ",' had ',s)
    s=re.sub(r' and (?=carried |set |took |held |has |had )','; ',s)
    s=s.replace('’',"'")
    s=re.sub(r", who(?: in turn| then)? (?=(?:"+L.GIVE+r"|"+L.TAKE+r") )",'; WHO ',s)
    s=re.sub(r"([\w-]+), who [^,]+, ",r"\1 ",s)
    s=re.sub(r"([\w-]+) (at|in) (?:the )?([\w-]+) (?:had|held|has) ",r"\1 is \2 \3; \1 has ",s)
    rows=[]
    for line in clauses(s):
        line=re.sub(r'^(?:Before|After|On |At |In |By |Later |During |As |While )[^,]{1,60},\s+','',line)
        line=re.sub(r'^WHO ',(rows[-1].split()[-1]+' ') if rows else '',line)
        line=re.sub(r"^(\w+) (?:took|brought|picked) (it|them) up\b",r"\1 picked up \2",line)
        line=re.sub(r' (?:while|after|before|when) .+$','',line)
        line=re.sub(r' (?:in turn|later|then|also|first|now|immediately|finally|just|subsequently) ',' ',line)
        line=re.sub(r' (?:along |on |over |back |right )to ',' to ',line)
        line=re.sub(r' with (.+?) on$',r' with \1',line)
        line=re.sub(r' (?:again|together|for safekeeping|afterwards|afterward|the whole time|as usual)$','',line)
        line=re.sub(r'^(?:and |but |so |next )','',line)
        line=re.sub(r' ((?:'+L.MOTION+r')) (?:from|through|via|out of) .+? (?:on)?to ',r' \1 to ',line)
        line=re.sub(r' (?:through|via) .+? to ',' to ',line)
        line=re.sub(r'\b(?:was|is|stayed|remained) (?:zipped |stored |tucked |kept |hidden |sealed |locked |packed )?(?:inside|within) ', 'is in ',line)
        line=re.sub(r' (?:set|put) (.+?) down (in|at|on) ',r' put \1 \2 ',line)
        line=re.sub(r'\b(forgot|abandoned) (.+?) (in|at|on) ',r'left \2 \3 ',line)
        line=re.sub(r' (?:still |while )?(?:holding|carrying|wearing|bringing) ', ' with ',line)
        if m:=re.fullmatch(r"(.+?) (?:picked up|found|collected|grabbed) (.+?) (?:in|at|from) (.+)",line):
            rows.extend([m[1]+' was in '+m[3],m[1]+' took '+m[2]]);continue
        if m:=re.fullmatch(r"(.+?) (?:was|is) (?:handed|sent|given|passed|delivered|returned|lent) to ([\w-]+)",line):
            rows.append(f'{m[2]} has {m[1]}');continue
        if m:=re.fullmatch(r"(.+?) (?:was|is) in (.+?) (in|at|on) (.+)",line):
            rows.extend([m[2]+' is in '+m[4],m[1]+' is in '+m[2]]);continue
        if m:=re.fullmatch(r"(.+?) (?:traded|swapped|exchanged) (.+?) for (\w+)'s (.+)",line):
            rows.extend([m[1]+' gave '+m[2]+' to '+m[3],m[3]+' gave '+m[4]+' to '+m[1]]);continue
        if m:=re.fullmatch(r"(.+?) ("+L.GIVE+r"|"+L.TAKE+r"|put|placed|left) (.+?) and (.+)",line):
            subj,v,one,two=m.groups()
            if ' to ' in two and not ' to ' in one:one+=' to '+two.split(' to ')[1]
            if v in L.TAKE.split('|') and re.match(r"^[A-Z]\w* (a |an |the )",two):
                sub2,two=two.split(' ',1)
            else:sub2=subj
            rows.extend([f'{subj} {v} {one}',f'{sub2} {v} {two}']);continue
        rows.append(line)
    return rows

def event_answer(text):
    if re.search('[一-鿿]',text):return
    rows=expand(text)
    if len(rows)<2 or len(rows)>200:return
    q=L.clean(rows.pop())
    q=re.sub(r' (?:when|once|after|by the time) .+$','',q)
    q=re.sub(r'\b(?:then|still|now|most recently|last|currently|eventually|finally|afterward|afterwards|by then|at this point|at that moment|at the end|in the end|in the trade|in this exchange|in the meantime)\b','',q)
    q=' '.join(q.strip(' ,').split())
    ask=query(q)
    if m:=re.fullmatch(r"(?:who|which person) (?:ended up (?:holding|with)|had|has|held|owns|kept|got|received|possesses|is holding|was holding|walked away with|is carrying|was carrying|is the recipient of|was the recipient of|wound up with|has possession of) (.+)",q):ask=('owner',key(m[1]))
    if m:=re.fullmatch(r"(?:what|which)(?: \w+)? (?:did|does) ([\w-]+) (?:receive|get|have|keep|take|hold|own|end up with|pick up|carry)",q):ask=('recent',key(m[1]))
    if m:=re.fullmatch(r"(?:what|which)(?: \w+)? (?:came|went|was handed|was given) to ([\w-]+)",q):ask=('recent',key(m[1]))
    if m:=re.fullmatch(r"where (?:did|does) (?:\w+) (?:leave|put|set|drop|store) (.+)",q):ask=('where',key(m[1]))
    if m:=re.fullmatch(r"which (?:\w+|of them) (?:contained|contains|held|holds|is holding|was holding|has) (.+)",q):ask=('container',key(m[1]))
    if not ask or ask[0] not in ('where','container','owner','transfer','recent','list','has','present'):return
    w=World();missing=[];last='';item='';people=[];names=set();origin={};refs=[]
    def name(x):
        v=re.sub(r"^\w+'s ",'',key(x))
        v=re.sub(r"^(.+?) (?:to|for) the (.+)$",r"\2 \1",v)
        if v in ('it','this','that','them') and item:
            v=item;refs.append(origin.get(v,i))
        if v in ('she','he','they') and last:v=last
        if v in ('her','him','them'):
            v=next((p for p in people[::-1] if p!=last),v)
        if v not in names:
            candidates=[n for n in names if n.endswith(' '+v) or v.endswith(' '+n) or len(v)>=4 and n.endswith(v)]
            if len(candidates)==1:
                v=candidates[0]
                if v in origin:refs.append(origin[v])
        return v
    for i,line in enumerate(rows,1):
        s=L.clean(line);refs=[]
        if m:=re.fullmatch(r"([\w-]+) (?:traded|exchanged|swapped)(?: \w+)? with ([\w-]+)",s):
            a,b=m.groups()
            if len(w.inventory[a])==len(w.inventory[b])==1:
                one,two=next(iter(w.inventory[a])),next(iter(w.inventory[b]))
                p=union((i,),w.parent[one][2],w.parent[two][2])
                w.apply(Frame(i,'give',(a,one,b),p));w.apply(Frame(i,'give',(b,two,a),p));continue
        if last and re.match(r'(?:'+L.GIVE+'|'+L.MOTION+'|'+L.TAKE+'|put|set|placed|left|dropped) ',s):s=last+' '+s
        if s.startswith(('he ','she ','they ')) and w.handoffs and w.handoffs[-1][0]==last:
            if re.search(r'\b(?:him|her|them)\b',s):last=w.handoffs[-1][2]
        e=L.event(s)
        if not e:missing.append(i);continue
        for f in (e if isinstance(e,list) else [e]):
            op,*args=f
            if op not in ('take','give','drop','at','put','inside','not_at','either'):continue
            args[0]=name(args[0]);last=args[0]
            if op in ('take','give','put','drop'):people.append(last)
            args[1:]=[name(x) for x in args[1:]]
            if op=='give':people.append(args[2])
            if op in ('take','give','put','drop'):item=args[1]
            if op=='inside':item=args[0]
            if op=='put' and re.search(r'\b(?:in|into|inside|within)\b',s) and ('container' in ask or re.search(r'\b(?:box|sack|bag|tin|case|pack|drawer|pocket|basket|container|suitcase|jar|bowl|cup|mug|bottle|glass|basket|pouch|backpack|envelope|carton)\b',args[2])):
                op='inside';args=args[1:]
            if op in ('give','take'):
                for child,(loc,t,p) in list(w.parent.items()):
                    if loc==item and t=='place':w.set_edge(child,loc,'inside',p)
            for a in args:
                if a:names.add(a);origin.setdefault(a,i)
            if all(args):w.apply(Frame(i,op,tuple(args),union((i,),refs)))
    if not w.events:return
    ask=(ask[0],*(name(v) if v else v for v in ask[1:]))
    if ask[0]=='recent':
        a=ask[1];owned=w.inventory.get(a,())
        got=[e for e in w.events if (e.op=='give' and e.args[2]==a or e.op=='take' and e.args[0]==a) and e.args[1] in owned]
        if not got:return
        e=got[-1];answer=L.Answer(e.args[1],e.origins,'回看这个人最后收到、现在仍然持有的物品。')
    else:answer=w.resolve(*ask)
    if not answer:return
    return dict(answer=answer.value,engine='roles',kind=ask[0],query=ask,confidence=answer.reliability,missing=missing,state=w.snapshot(),
        facts=[dict(source=rows[f.line-1],**vars(f)) for f in w.events],support=answer.proof,steps=[f.render() for f in w.events if f.line in answer.proof]+[answer.how])
