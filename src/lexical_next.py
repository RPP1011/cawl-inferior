"""Learn a local verb construction from the change between two observations.
The learner has no list of novel verbs. It sees a sentence, a before world and an after world.
A learned construction is a slot pattern plus a state transition, not a saved answer.
"""
from __future__ import annotations
import re,collections
from scene import World,Frame,key,union
from language import clauses,parse,query
def tokenize(s):
    return re.findall(r"[\w'-]+",s.casefold())
def snapshot(s):
    w=World()
    for f in parse(clauses(s))[0]:w.apply(f)
    return w
def changes(old,new):
    # An action can be identified only if its operands can be located in the event.
    for thing,(dest,mode,_) in new.parent.items():
        prev=old.parent.get(thing)
        if prev and prev[:2]==(dest,mode):continue
        if mode=='hold':
            if prev and prev[1]=='hold':yield 'give',{'source':prev[0],'item':thing,'goal':dest}
            else:yield 'take',{'goal':dest,'item':thing}
        elif mode=='place':yield 'at',{'item':thing,'goal':dest}
        elif mode=='inside':yield 'inside',{'item':thing,'goal':dest}
def learn(before,event,after):
    source,target=snapshot(before),snapshot(after)
    proposals=[]
    for op,slots in changes(source,target):
        words=tokenize(event)
        for role,val in sorted(slots.items(),key=lambda pair:-len(pair[1])):
            term=tokenize(val);occurs=[i for i in range(len(words)) if words[i:i+len(term)]==term]
            if len(occurs)!=1:break
            idx=occurs[0];words[idx:idx+len(term)]=['@'+role]
        else:
            pattern=tuple(w for w in words if w not in ('a','an','the'))
            if not any(not w.startswith('@') for w in pattern):continue
            proposals.append((pattern,op,tuple(slots)))
    if len(proposals)==1:return proposals[0]
def build(row):
    patt,op,args=row
    fields=[r'(?P<'+k[1:]+r">[\w'-]+ (?:holder|owner)|[\w'-]+(?: [\w'-]+){0,4}?)" if k.startswith('@') else re.escape(k) for k in patt]
    return re.compile(' '.join(fields)),op,args
def instantiate(program,text,world,i):
    pattern,op,args=program
    m=pattern.fullmatch(' '.join(w for w in tokenize(text) if w not in ('the','a','an')))
    if not m:return
    p=(i,);values=[]
    for a in args:
        v=key(m[a])
        if v.endswith(' holder') or v.endswith(' owner'):
            v,why=world.owner(v.rsplit(' ',1)[0])
            if not v:return
            p=union(p,why)
        values.append(v)
    return Frame(i,op,tuple(values),p)
def dissect(text):
    parts=re.split(r'(?im)^\s*(Before|Event|After|Story|Question|之前|动作|之后|故事|问题)\s*[:：]\s*',text.strip())
    if len(parts)<11:return
    chunks=[s.strip() for s in parts[2::2]]
    if (len(chunks)-2)%3:return
    return [chunks[i:i+3] for i in range(0,len(chunks)-2,3)],chunks[-2],chunks[-1]
def read(text,mode='induce'):
    split=dissect(text)
    if not split:return
    demos,story,q=split
    templates=set()
    for b,e,a in demos:
        rule=learn(b,e,a) if mode!='reverse' else learn(a,e,b)
        if rule and mode!='off':templates.add(rule)
    patterns=[build(t) for t in sorted(templates)]
    world=World();missing=[];applied=[]
    for idx,line in enumerate(clauses(story),1):
        matches=[f for pat in patterns if (f:=instantiate(pat,line,world,idx))]
        if len(matches)==1:
            f=matches[0]
            # A noun once taken or transferred can carry its contents.
            if f.op in ('give','take'):
                for obj,(loc,t,p) in list(world.parent.items()):
                    if t=='place' and loc==f.args[1]:world.set_edge(obj,loc,'inside',p)
            world.apply(f);applied.append(idx);continue
        if len(matches)>1:return
        facts,miss=parse([line])
        for f in facts:world.apply(Frame(idx,f.op,f.args,(idx,)))
        if miss:missing.append(idx)
    ask=query(q)
    answer=world.resolve(*ask) if ask else None
    if not answer:return
    return dict(answer=answer.value,engine='learn',kind=ask[0],confidence=answer.reliability,state=world.snapshot(),support=answer.proof,missing=missing,learned=sorted(templates),applied=applied,steps=[f.render() for f in world.events]+[answer.how],facts=[vars(f) for f in world.events])
if __name__=='__main__':
    demo="""Before: Em has the tin. Bo has the cap.
Event: Em wugs the tin with Ada.
After: Ada has the tin. Bo has the cap.
Story: The seed is in the jar. Eve wugs the jar with Gus. Gus is at the beach. Eve is in the canyon.
Question: Where is the seed?"""
    for policy in ('induce','off','reverse'):print(policy,read(demo,policy))
