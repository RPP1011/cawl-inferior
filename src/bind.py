"""Incremental discourse references. Edges preserve statement ids, including constraints used to pick a complement."""
from __future__ import annotations
import re
from scene import World,Frame,key,union
import language as L

GIVE=L.GIVE+'|mailed|showed|brought over|delivered|awarded|gifted|issued|distributed|handed over|transferred|slipped|shipped|returned|gave back|passed on|handed back|gave away|donated|bequeathed|assigned|offered'
PICK=L.TAKE+'|wore|was wearing|keeps|was given|accepted|retained|took out|removed|carried away|held onto|hung on to|kept hold of|packed up|pulled out|took back|picked|brought back|reclaimed|slipped out|retrieved'
PUT='put|dropped|left|placed|set|tucked|slipped|loaded|popped|pushed|slid|shoved|packed|put away|hung|stowed|deposited|laid|hid|stored|put down|stashed|stuffed|wrapped|sealed|zipped|inserted|locked|dropped off|unloaded|unpacked|parked|forgot|sent'
CARRY='moved|carted|carried|took|drove|brought|pushed|pulled|rolled|wheeled|hauled|dragged|transported|walked|sent|shifted|shipped|relocated|lifted|delivered'
PACK='bag|box|case|basket|drawer|pack|pouch|backpack|suitcase|envelope|satchel|crate|folder|jar|tin|container|bin|cup|mug|cooler|tray|van|car|bus|cart|truck|boat|trunk|pocket|wallet|handbag|coat|sack|tote|backpack|tub|bucket|can|bottle|purse|file|backpack|briefcase|bowl|canister|jacket|luggage|packet|parcel|package|trolley|chest|pencil case|knapsack|toolbox|backpack|cabinet|locker|cab|sleeve|duffel|duffel bag|caddy|hamper'
ITEM='object|one|item|thing|piece|belonging|possession|stuff'
OTHER=r'(?:other|remaining|leftover|second|last|rest|only remaining)(?: \w+)?(?: .+? left)?|(?:one|item|thing) (?:still |that was )?left|(?:one|item|thing) (?:that |which )?(?:was |is )?(?:remaining|left over)|(?:whatever|what) (?:was|is) left'
PRON={'he','she','we','they','i','you','him','her','them'}
def split(text):
    v=text.replace('’',"'").replace('‘',"'")
    v=re.sub(r'(?i)\b(it|them) (?:back )?up\b',r'\1',v)
    v=re.sub(r'(?i), who (?:then )?('+GIVE+r'|'+PICK+r'|'+PUT+r') ',r'; @recipient \1 ',v)
    v=re.sub(r', who (?:was |is |stood |sat |had )[^,.]+(?=[,.])', '',v)
    v=re.sub(r', (?:and |but )?(?=(?:he|she|they|it) )','; ',v)
    v=re.sub(r'(?i)(?:, | and | but )(?=(?:'+GIVE+'|'+PICK+'|'+PUT+'|'+CARRY+'|'+L.MOTION+r'|emptied|unpacked|switched|opened)\b)','; ',v)
    v=re.sub(r' and (?=[A-Z][a-z]+ (?:'+GIVE+'|'+PICK+'|'+PUT+r') )','; ',v)
    v=re.sub(r'\b(was|is|were) then ',r'\1 ',v)
    return L.clauses(v)
def query(q):
    q=L.clean(q)
    q=re.sub(r'\b(?:now|then|right now|eventually|ultimately|finally|currently|still|at last|after all this|in the end|when .+|at the end(?: of .+)?|that (?:afternoon|day|morning|evening|night)|by (?:then|the end)|afterwards?|last)\b','',q)
    q=' '.join(q.strip(' ,').split())
    if m:=re.fullmatch(r"(?:who|which \w+) (?:took|brought|carried|went home with|went away with|left with|has|had|received|holds|held|owns|gets|got|kept|ended up with|ended up holding|is holding|was holding|is carrying|was carrying|went off with|will have|now has|wound up with|walked away with|walked out with|is in possession of) (.+?)(?: home| with them| with her| with him| on leaving)?",q):return 'owner',key(m[1])
    if m:=re.fullmatch(r"(?:which|what) (?:\w+ )?(?:contains|holds|held|contained|has) (.+)",q):return 'container',key(m[1])
    if m:=re.fullmatch(r"(?:what|which \w+) (?:did|does) ([\w-]+) (?:receive|get|have|keep|take|hold|own|end up with|carry|pick up|take home)",q):return 'owned_item',key(m[1])
    if m:=re.fullmatch(r"(?:which|what) (?:\w+ )?(?:is|was|did) (.+?) (?:in|inside|at|end up in|end up at|end up on|on)",q):return 'where',key(m[1])
    return L.query(q)

def pack(s):return bool(re.search(r'\b(?:'+PACK+r')$',s))
def unify(s):
    return key(re.sub(r' (?:from .+|with (?:her|him|them)|for .+|to keep.*|to hold.*|to use.*|to take.*|before .+|after .+|when .+|that .+|later|again|instead|as well|there|now)$','',s.strip(' ,')))
class Memory:
    def __init__(self):
        self.world=World();self.focus='';self.person='';self.recipient='';self.source='';self.known={};self.last_ref={};self.groups={};self.note=[];self.missing=[];self.proofs=();self.i=0;self.lines=[]
    def put(self,op,*args):
        if not all(args) or any(len(x.split())>7 for x in args):return
        w=self.world
        if op=='give':
            a,x,b=args
            if a==b:return
            self.recipient=b;self.source=a
            self.groups.setdefault(a,set()).add(x);self.groups.setdefault(b,set()).add(x)
        if op=='take':self.groups.setdefault(args[0],set()).add(args[1])
        if op in ('give','take','put','drop'):self.focus=args[1]
        if op=='inside':self.focus=args[0]
        if op=='at' and args[0] not in w.agents:self.focus=args[0]
        for x in args:self.known.setdefault(x,self.i);self.last_ref[x]=self.i
        if op in ('give','take','at','inside'):
            movable=args[1] if op in ('give','take') else args[0]
            for child,(loc,t,p) in list(w.parent.items()):
                if t=='place' and loc==movable:w.set_edge(child,loc,'inside',p)
        w.apply(Frame(self.i,op,tuple(args),union((self.i,),self.proofs)))
    def ref(self,x,agent=None,role='object'):
        x=unify(x)
        if not x:return ''
        if x in ('it','them','this','that','both','itself','one','same one','same item','former item') and self.focus:
            self.proofs=union(self.proofs,(self.last_ref[self.focus],));return self.focus
        if x in ('her','him','them','@recipient') and role=='person':
            return self.source if self.recipient==agent else self.recipient
        if re.fullmatch(OTHER,x) and agent:
            group=self.groups.get(agent,set())
            choices=sorted(y for y in group if self.world.owner(y)[0]==agent)
            proof=union(*(self.world.owner(y)[1] for y in group),tuple(self.known[y] for y in group))
            self.note.append(dict(line=self.i,expression=x,agent=agent,objects=sorted(group),possible=choices,proof=proof))
            if len(choices)!=1:return ''
            self.proofs=union(self.proofs,proof)
            return choices[0]
        x=re.sub(r'^(?:own|empty|full|only|sealed|other|remaining|same|new|small|large) ','',x)
        x=re.sub(r"^[\w-]+'s ",'',x)
        x=re.sub(r' (?:inside|out|back|away|down|up)$','',x)
        if x not in self.known:
            match=[n for n in self.known if (n.endswith(' '+x) or x.endswith(' '+n)) and (pack(x)==pack(n))]
            if len(match)==1:x=match[0]
        return x
    def handle(self,line):
        s=L.clean(line)
        if not s:return
        s=re.sub(r'^(?:when|before|after|while|during|standing|on|at|in|as|by|during) [^,]+,\s*','',s)
        s=re.sub(r'^(?:at|in|from|inside|outside|by) (?:the )?\w+ (?=[\w-]+ (?:'+GIVE+'|'+PICK+'|'+PUT+r') )','',s)
        s=re.sub(r'\b(?:in turn|later|then|also|first|now|immediately|finally|just|subsequently|next|only|quickly|carefully)\s+','',s)
        s=re.sub(r' (?:straight |back |over |on |along |away |up |down )to ',' to ',s)
        s=re.sub(r' (?:along|away|over|back) (?:to|into) ', ' to ',s)
        s=re.sub(r' (?:through|via) .+? to ',' to ',s)
        s=re.sub(r' (?:for|to) (?:safekeeping|keep|hold|borrow|use|take|later|the afternoon|a while|good|lunch)\b.*','',s)
        if m:=re.fullmatch(r'(.+?) after (?:leaving|placing|putting) (.+)',s):
            self.handle('left '+m[2]);s=m[1]
        if re.match(r'(?:'+GIVE+'|'+PICK+'|'+PUT+'|'+CARRY+'|'+L.MOTION+r'|emptied|opened)\b',s) and self.person:s=self.person+' '+s
        if s.startswith(('@recipient ','he ','she ','they ')):
            antecedent=self.recipient if (self.recipient and (s.startswith('@') or self.person==self.source)) else self.person
            if antecedent:s=antecedent+' '+s.split(' ',1)[1]
        if m:=re.fullmatch(r"(.+?) (?:received|got|was given|had|held|took) (?:two|several|three|some) (?:things|items|objects|gifts)(?: from (.+?))?[, :] +(.*)",s):
            a=self.person=key(m[1])
            for x in re.split(r', (?:and )?| and ',m[3]):
                if m[2]:self.put('give',key(m[2]),self.ref(x),a)
                else:self.put('take',a,self.ref(x))
            return
        if m:=re.fullmatch(r"(.+?) (?:went|passed|was passed on) to ([\w-]+)",s):
            x=self.ref(m[1]);a=self.world.owner(x)[0]
            if a:self.put('give',a,x,key(m[2]));return
        if m:=re.fullmatch(r"(.+?) ("+PUT+r") (.+?) (in|into|inside|on) (.+?) and (.+?) (in|into|inside|on) (.+)",s):
            self.handle(' '.join(m.groups()[:5]))
            z=re.sub(r'\bone\b',key(m[5]).split(' ')[-1],m[8])
            self.handle(' '.join([m[1],m[2],m[6],m[7],z]));return
        if m:=re.fullmatch(r"(.+?) (?:was|is|got|has been) (?:taken|moved|brought|carried|wheeled|transported|delivered) (?:to|into|onto) (.+)",s):
            x=self.ref(m[1]);dst=re.split(' and (?:the )?(?:other|remaining one) to ',m[2])
            self.put('at',x,self.ref(dst[0]))
            if len(dst)==2:
                others=[z for z in self.known if z!=x and z.split()[-1]==x.split()[-1]]
                if len(others)==1:self.put('at',others[0],self.ref(dst[1]))
            return
        if m:=re.fullmatch(r"(.+?) (?:was|is|got|has been) (?:handed|given|passed|lent|sent|delivered|sold|returned) to (.+?)(?: by (.+))?",s):
            x=self.ref(m[1]);b=self.ref(m[2]);a=self.ref(m[3]) if m[3] else self.world.owner(x)[0]
            if a:self.put('give',a,x,b)
            else:self.put('take',b,x)
            return
        if m:=re.fullmatch(r"(.+?) (?:was|is|started out|started|began|lay|sat|sits|remained|stayed|lies|was kept|was stored|was left|was placed|was put|ended up) (?:on|at|inside|in|under|within) (.+)",s):
            x=self.ref(m[1]);z=self.ref(m[2]);self.put('inside' if pack(z) else 'at',x,z);return
        if m:=re.fullmatch(r"(.+?) (?:contains|contained|held inside) (.+)",s):
            self.put('inside',self.ref(m[2]),self.ref(m[1]));return
        if m:=re.fullmatch(r"(.+?) (?:emptied|tipped|dumped|unpacked|poured) (?:the contents of )?(.+?) (?:inside|into|onto|in|on) (.+)",s):
            a=self.person=key(m[1]);box=self.ref(m[2]);dest=self.ref(m[3])
            for x in sorted(self.world.inventory.get(box,())):
                self.proofs=union(self.proofs,self.world.parent[x][2]);self.put('inside' if pack(dest) else 'at',x,dest)
            return
        if m:=re.fullmatch(r"(.+?) (?:"+PUT+r") (.+?) (?:away |down )?(?:in|on|onto|into|at|inside|within|under) (.+)",s):
            a=self.person=key(m[1]);x=self.ref(m[2],a);part=m[3]
            explicit=re.match(r"([\w-]+)'s (.+)$",part)
            owner=explicit[1] if explicit else a if part.startswith(('her own ','his own ','my own ','their own ')) else ''
            parts=re.split(r' (?:at|in|on) ',part,maxsplit=1)
            dest=self.ref(parts[0],a)
            if dest.endswith(' pocket') and dest!='pocket':
                outer=dest.removesuffix(' pocket')
                self.put('inside',dest,outer);dest=outer
            if len(parts)==2 and pack(dest):self.put('at',dest,self.ref(parts[1]))
            if owner and pack(dest):self.put('take',owner,dest)
            if pack(dest) or dest in self.world.parent:self.put('inside',x,dest)
            else:self.put('at',x,dest)
            return
        if m:=re.fullmatch(r"(.+?) (?:"+CARRY+r") (.+?) (?:to|into|onto) (.+)",s):
            if not s.split(' ')[1] in ('sent','delivered') or m[3].startswith(('the ','a ','an ')):
                a=self.person=key(m[1]);x=self.ref(m[2],a);z=self.ref(m[3])
                self.put('take',a,x);self.put('at',a,z);return
        if m:=re.fullmatch(r"(.+?) (?:got|borrowed|received|took|accepted|collected|picked up|retrieved) (.+?) from (.+)",s):
            b=self.person=key(m[1]);a=self.ref(m[3]);x=self.ref(m[2],a)
            self.put('give',a,x,b);return
        if m:=re.fullmatch(r"(.+?) (?:"+GIVE+r") (.+)",s):
            a=self.person=key(m[1]);obj=m[2]
            if ' to ' in obj:
                what,who=obj.rsplit(' to ',1)
            elif ' ' in obj and not obj.startswith(('the ','a ','an ','his ','my ')):
                who,what=obj.split(' ',1)
            else:what=who=''
            b=self.ref(who,a,'person')
            if b:
                for part in re.split(' and ',what):
                    things=re.split(r' (?:containing|with|holding) ',part,maxsplit=1)
                    x=self.ref(things[0],a)
                    if len(things)==2:self.put('inside',self.ref(things[1]),x)
                    self.put('give',a,x,b)
                return
        if m:=re.fullmatch(r"(.+?) (?:"+PICK+r"|borrowed) (.+)",s):
            a=self.person=key(m[1])
            for x in re.split(' and ',m[2]):self.put('take',a,self.ref(x,a))
            return
        if m:=re.fullmatch(r'(.+?) (?:'+L.MOTION+r'|relocated) (?:to|into|onto) (.+?)(?: with (.+))?',s):
            a=self.person=key(m[1]);z=self.ref(m[2])
            if m[3]:self.put('take',a,self.ref(m[3],a))
            self.put('at',a,z);return
        if m:=re.fullmatch(r'(.+?) (?:dropped|discarded|put down|set down|left|dropped off) (.+)',s):
            a=self.person=key(m[1]);self.put('drop',a,self.ref(m[2],a));return
        self.missing.append(self.i)
    def read(self,rows,q):
        ask=query(q)
        if not ask or ask[0] not in ('owner','container','where','owned_item','transfer','has'):return
        self.lines=rows
        for self.i,s in enumerate(rows,1):
            self.proofs=()
            if re.search('[一-鿿]',s):
                ev=L.parse_zh(L.clean(s))
                if not ev:self.missing.append(self.i);continue
                for op,a,*args in (ev if isinstance(ev,list) else [ev]):
                    if op in ('give','take'):
                        for obj in re.split(r'和|、|以及|还有',args[0]):
                            obj=L.zh_noun(obj)
                            if re.fullmatch('另(?:外)?一(?:件|个|样|份|本)(?:东西|物品)?|剩下的(?:那|另)?(?:一)?(?:件|个|样|东西|物品)?|其余的',obj):
                                obj=self.ref('other item',a)
                            self.put(op,a,obj,*args[1:])
                    else:self.put(op,a,*args)
            else:self.handle(s)
        if any(len(note['possible'])!=1 for note in self.note):
            return dict(answer=None,engine='binding',kind='ambiguous',confidence='low',choices=self.note,steps=['现有条件还允许多种指代。'],facts=[vars(e) for e in self.world.events],state=self.world.snapshot())
        ask=(ask[0],*(self.ref(x) if x else x for x in ask[1:]))
        w=self.world
        if not w.events:return
        if ask[0]=='owned_item':
            opts=w.inventory.get(ask[1],())
            if len(opts)!=1:return
            x=next(iter(opts));out=L.Answer(x,w.owner(x)[1],'查这个人仍持有的物品。')
        else:out=w.resolve(*ask)
        if not out:return
        if ask[0]=='where' and out.reliability=='medium':
            cur=ask[1];visited=set();proof=()
            while cur in w.parent and cur not in visited and w.parent[cur][1]=='inside':
                visited.add(cur);cur,_,p=w.parent[cur];proof=union(proof,p)
            if cur!=ask[1] and cur not in visited:out=L.Answer(cur,proof,'沿包含关系查到最外层已知容器。','medium')
        return dict(answer=out.value,kind=ask[0],engine='binding',query=ask,confidence=out.reliability,
            support=out.proof,state=w.snapshot(),missing=self.missing,choices=self.note,
            steps=[e.render() for e in w.events if e.line in out.proof]+[out.how],
            facts=[dict(source=rows[e.line-1],**vars(e)) for e in w.events])
def read(text):
    lines=split(text)
    if 2<=len(lines)<=100:return Memory().read(lines[:-1],lines[-1])
