"""Resolve referring descriptions, possession at a time and arithmetic scopes.
Only text is passed in. All outputs carry the supporting fragments or formula.
"""
import re,itertools,collections
from . import relations
from .amount import has,unit,value,checknum,show
from .roles import tokens
def arithmetic(a):
    fs=relations.facts(a);v=a['v'];s=a['s'];q=a['q'];b=a['b']
    if not 2<=len(fs)<=5:return
    def emit(expr,desc):
        val=value(expr,v)
        if val is None or val.denominator!=1:return
        formula=show(expr,[chr(65+i) for i in range(len(v))])
        return dict(answer=checknum(val),kind='amount',engine='unit',formula=formula,expression=expr,
                    steps=[desc,', '.join(f'{chr(65+i)} = {checknum(n)}' for i,n in enumerate(v)),formula+' = '+checknum(val)])
    # Bind repeated monetary rates to the category actually purchased.
    tariffs={}
    for i,x in enumerate(fs):
        m=re.match(r'(?:dollars? |euros? |pounds? |cents? )?(?:per|for each|for every|a|an) (\w+)',x.post)
        if m and has(x.post+' '+x.pre,r'\$|charge|cost|price|dollar|euro|pound|cent'):
            tariffs[relations.SYN.get(m[1],unit(m[1]))]=i
    if tariffs and not re.search('fee|flat|discount|tax|shipping',s):
        terms=[('*',i,x.i) for t,i in tariffs.items() for x in fs if t in x.topic and x.i not in tariffs.values()]
        if terms and len(terms)+len(tariffs)==len(v):return emit(relations.fold(terms),'按具体对象配对其单价，逐项合计')
    if len(fs)<3:return
    count=range(len(v))
    # A list may name the requested subgroups only in the sentence introducing the action.
    tail=s[s.rfind('#'):]
    if has(tail,r'\b(?:all|both)\b') and (' and ' in tail or ' both ' in tail):
        last=set(relations.words(re.split(r'\b(?:bought|chose|took|picked|used|selected|sold|collected|ordered)\b',tail)[-1]))
        tags=collections.Counter(x for f in fs for x in f.topic)
        chosen=[f.i for f in fs if any(tags[t]==1 and t in last for t in f.topic)]
        if 1<len(chosen)<len(v):return emit(relations.fold(chosen),'只合并动作中列出的类别')
    # Explicit group of N with a distribution denominator; ignore one-to-one restatements.
    if has(s,r'\b(?:each|equally|equal|per|divided|among|evenly|apiece|every|shared|split)\b') and not has(q,r'\bthan\b'):
        for i,j in itertools.combinations(count,2):
            x,y=fs[i],fs[j]
            if not x.topic&y.topic or not (x.rate or y.rate):continue
            if has(q,r'\b(?:how many|how much) (?:[a-z]+ )?(\w+)'):
                target=relations.words(q)
                if target and target[0] not in x.topic|y.topic and min(v[i],v[j])>1 and max(v[i],v[j])%min(v[i],v[j])==0 and not has(q,r'\b(?:left|remain|total|more|all)\b'):
                    outsiders=[z for z in fs if z not in (x,y)]
                    if not any(o.topic&set(target) for o in outsiders) and has(y.pre+' '+y.post,r'\b(?:each|per|every|holds?|fit|fits|contains?)\b'):
                        return emit(('/',i,j),'同单位总数除以每组数量，忽略异类计数')
        if has(s,r'\b(?:equal\w*|shared|divide\w*|evenly|among|split)\b') and not has(q,r'\b(?:in all|total|altogether)\b'):
            m=re.search(r'#(\d+) (?:\w+ ){1,2}of #(\d+)',s)
            if m:
                i,j=map(int,m.groups())
                extra=[t for t in count if t not in (i,j) and v[t]>1]
                if len(extra)==1:return emit(('/',('*',i,j),extra[0]),'先把包装数量换成总件数，再按目标分组')
            if len(fs)==3 and has(fs[-1].pre+' '+fs[-1].post,r'\b(?:extra|another|more|additional|added)\b') and has(fs[-1].pre,'each|every|received|got|added'):
                return emit(('+',('/',0,1),2),'先均分，再计入每一组额外得到的数量')
        if len(fs)==3 and has(q,r'left|remain|still|total|in all'):
            for i,j in itertools.combinations(count,2):
                x,y=fs[i],fs[j];other=next(z for z in count if z!=i and z!=j)
                shared=x.topic&y.topic
                if not shared or not any(t in shared for t in ('pack','bag','box','carton','case','tray','bundle','basket','crate','bottle','jar','rack','row','shelf','bucket','plate','group')):continue
                if has(y.pre,r'\b(?:bought|took|carried|discarded|removed|sold|emptied|lost|used|gave|sent)\b'):
                    return emit(('*',('-',i,j),other),'先扣除整组，再乘每组数量')
    if len(fs)==3:
        if has(s,r'\b(?:goal|target|aim|limit|need to|must finish|short of|short by|budget)\b') and not has(q,r'\b(?:total|altogether|than)\b'):
            a0=max(count,key=lambda i:v[i]);sm=[i for i in count if i!=a0]
            if v[a0]>=sum(v[i] for i in sm):return emit(('-',a0,('+',*sm)),'目标量连续扣除两项')
        if has(s,r'\b(?:off|away|lost|taken|sold|used|removed|discarded|gave|sent|paid)\b') and has(q,r'left|remain|still|stayed|need') and not has(s,r'\b(?:added|more than|each|every|extra|another)\b'):
            if v[0]>=v[1]+v[2] and has(s,r'put|gave|sent|lost|used|removed|spent|handed|sold|paid') and has(fs[1].pre,relations.ACT_NEG+'|put|sent|handed'):
                return emit(('-',0,('+',1,2)),'从原始量里扣除两次支出')
def clean(x):return ' '.join(re.sub(r"['’]s\b",'',x.lower()).strip(' "\n,.“”!?').split())
def track(text):
    if not re.search(r'\b(?:who|whose|where|which|what)\b',text,re.I):return
    chunks=[s.strip(' "\n,.“”!?') for s in re.split(r'[.!?;\n]',text) if s.strip(' "\n,.“”!?')]
    if len(chunks)<2:return
    q=clean(chunks.pop());doc=clean('. '.join(chunks))
    def out(value,why,src):
        if not value or value in ('the','and','what','who','a','he','his','her','hers','she','their','they','i','it','other','one','that','someone','whoever','which','person','us','him','we','there','this','my','next','our','everyone'):return
        return dict(answer=value,engine='references',kind='selection',steps=[why],evidence=src)
    # Residual elements in enumerations; repeated mentions require an action that removes the element.
    if re.search('left|still|remain|last|unclaimed|available|borrow|unused|unpicked|uncollected|stayed|unclaimed',q):
        for i,line in enumerate(chunks):
            m=re.search(r"\b(\w+), (?:an? |the )?(\w+), (?:an? |the )?(\w+)(?:,? and |, )(?:an? |the )?(\w+)\b",clean(line))
            if not m:continue
            items=set(m.groups());taken=set();carry=False
            for stmt in chunks[i+1:]:
                for part in re.split(r'\bthen\b|\bafter that\b|;',clean(stmt)):
                    z=items&set(tokens(part))
                    if z and (carry or re.search(r'\b(?:sold|bought|put on|lent|took|served|chosen|put away|borrowed|removed|claimed|collected|picked|chose|went|offered|got|ate|left|collect|handed|used|kept|wearing|disappeared|carried)\b',part)):taken|=z;carry=True
                    else:carry=False
            if len(items)==4 and len(items-taken)==1:return out(next(iter(items-taken)),'列出全部对象，去掉先后已分配或离开的对象。',sorted(items))
    # Event times are ordered by numeric timestamps, not by textual proximity.
    if re.search('who|whose',q):
        def hour(n,ap):return int(n)%12+12*(ap=='pm')
        if match:=re.search(r'\b(\d{1,2})\s*(am|pm)\b',q):
            h=hour(*match.groups());events=[];last=None
            for line in chunks:
                for c in re.split(r',? (?:and|then|until|when|but) |, ',clean(line)):
                    m=re.search(r'(\w+) (?:took|got|used|received|had|kept|held|picked up|started|began|borrowed|collected|claimed|was using|was given|was holding)\b',c)
                    n=re.search(r'(?:passed|handed|gave|returned|sent|lent|forwarded) .+? to (\w+)',c)
                    clock=re.search(r'\b(\d{1,2})\s*(am|pm)\b',c)
                    t=hour(*clock.groups()) if clock else 12 if 'noon' in c else last
                    person=n[1] if n else m[1] if m else None
                    if person:events.append((t if t!=None else 0,len(events),person))
                    if t!=None:last=t
            valid=[x for x in events if x[0]<=h]
            if valid:return out(max(valid)[2],'按钟点排序，只保留查询时刻以前的交接。',events)
    # Qualifiers can identify a person without the question containing a name.
    if q.startswith(('who','which')):
        links=[]
        for row in chunks:
            for seg in re.split(r', | and |; ',clean(row)):
                m=re.search(r'\b(\w+) (?:is|was|serves as|worked as|acts as|works as|plays|runs|operates) (?:the |a |an |our |my )?([\w-]+(?: [\w-]+)?)$',seg)
                if m:links.append((m[1],m[2],seg))
                m=re.search(r'\b(\w+) (?:sat |sits |stood |was |is )?(?:directly |right )?(?:across from|opposite|facing) (\w+)',seg)
                if m:links.append((m[1],'opposite '+m[2],seg));links.append((m[2],'opposite '+m[1],seg))
                m=re.search(r'(\w+) (?:had )?(\w+ed|made|cooked|prepared|brought|wrote|built|bought|won|drew|owns|wears|sings) (?:the |a |an )?([\w-]+)',seg)
                if m:links.append((m[1],m[2]+' '+m[3],seg))
            for m in re.finditer(r'\b(\w+), (?:the |our |a |an )?([\w-]+(?: [\w-]+)?),',clean(row)):
                links.append((m[1],m[2],m[0]))
        matches=[]
        for person,desc,src in links:
            if person in ('who','whoever','one','what','the','and'):continue
            base=re.sub(r'\b(?:the|a|an|had)\s+','',doc)
            if not re.search(r'\b(?:to|with|from|by|for|in front of) (?:(?:whoever|guest|one who|person who|person) )?'+re.escape(desc)+r'\b',base):continue
            if 'other person' in doc and 'other person' not in q:
                objects=set(tokens(q))-{'the','who','which','was','got','were','is','has'}
                if any(re.search(r'\b'+re.escape(x)+r' to (?:the )?other person',doc) for x in objects):
                    others=[k for k,s,u in links if k!=person and ',' in u]
                    if len(others)==1:person=others[0]
            matches.append((person,src))
        if len({p for p,s in matches})==1:return out(matches[0][0],'把动作中的身份描述和前文的角色、位置或行为相连。',[matches[0][1]])
    if has(doc,r'\b(?:correction|actually|mixed up|corrected|mistaken|mistake|sorry|wrong|meant|turns out|confused|rather|in fact|really|misremembered)\b'):
        for line in chunks[::-1]:
            s=clean(line)
            if q.startswith('who'):
                m=re.search(r'(?:it was |actually |really |meant |^)(\w+) (?:was the one|did|took|actually|really|had|picked|got|borrowed|was responsible|who)',s)
                if m and m[1] not in ('he','it','i','they','she'):return out(m[1],'用更正后的陈述替换原先的人物。',[s])
            if q.startswith('where'):
                loc=re.findall(r'\b(?:to|into|at|inside|in) (?:the |our )?(\w+)',s)
                if loc:return out(loc[-1],'采用更正后最后一次移动的目的地。',[s])
    if q.startswith('who'):
        for line in chunks[::-1]:
            s=clean(line)
            if m:=re.search(r'(?:when|as|once|after) (\w+) (?:came|showed up|arrived|walked in|returned|got there).*?(?:handed|gave|lent|passed|returned) (?:him|her|them) ',s):
                return out(m[1],'把刚到场的人与收件代词绑定。',[s])
            m=re.match(r"(\w+), (?:the |an? )?.{1,26}, (?:collected|picked up|got|received|took|retrieved|claimed|borrowed)\b",s)
            if m:return out(m[1],'跳过姓名旁的身份说明，读取最后一次收取动作。',[s])
