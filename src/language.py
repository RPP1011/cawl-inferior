"""Rule-based semantic front end, with explicit separation between language and reasoning."""
from __future__ import annotations
import re,collections,functools,itertools
from scene import key,union,Frame,World,Answer,DIR,AX,SENSE,singular
TENSE={'yesterday':-10,'last night':-7,'this morning':1,'this afternoon':3,'this evening':5,'tonight':6,'昨天':-10,'上午':1,'下午':3,'晚上':5}
MOTION='went|walked|jogged|hurried|went back|travelled|traveled|returned|came|headed|rushed|drove|ran|wandered|journeyed|moved|goes|travels|walks|moves|heads|returns|flew|crossed over|proceeded|cycled|rode|steps|stepped'
GIVE='passed|handed|gave|lent|sold|sent|offered|tossed|delivered|transferred|returned|forwarded|brought|gives|hands|passes|lends|sends|gifting|gifted|paid|loaned|tosses'
TAKE='picked up|picks up|took|takes|is holding|held|holds|collected|grabbed|got|carried|found|received|has|had|owns|is carrying|carries|was carrying|was holding|kept|started with|began with|acquired|retrieved|bought'
DROP='dropped|discarded|left|set down|put down|let go of|put aside|abandoned|drops|puts down|sets down|leaves'
POS='is|was|are|were|stands|remains|is still|sits|lay|lies|stayed|waited|started|began|starts|arrived|ended up|finished|waits|is waiting|is standing|is located'
PLACE='into|inside of|in|at|on|inside|within|near|under'
PRO={'they','them','she','he','him','her','it','this','that','他','她','他们','它'}
COLOR={'blue','red','yellow','green','grey','gray','pink','white','orange','purple','brown','black','violet','silver','gold','golden','beige','indigo','teal'}
DIRPAT='|'.join(DIR)
CMP='|'.join(sorted(AX,key=len,reverse=True))
INVERT=dict(north='south',south='north',west='east',east='west',left='right',right='left',above='below',below='above',under='over',over='under')
DIREC=rf'(?:(?:immediately|directly|just|to the|to) )?({DIRPAT})(?: of| to)?'
SEQ=r"(?i)^(?:(?:after that|afterwards|later on|afterward|following (?:that|this)|subsequently|next|earlier|at first|initially|meanwhile|then|finally|later|soon|now|eventually|at last|first|in the end|at the start|at the beginning|before long|at present|a moment later)\b[, ]*|(?:一开始|起初|后来|然后|接着|之后|最后|现在|随后|再后来)[，, ]*)+"
def clean(s):
    return re.sub(SEQ,'',s.strip()).strip(' ,，:：.!?。！？').lower()
def trim(o):
    return key(re.sub(r' (?:with (?:him|her|them)|there|here|now|again|instead|at the moment|currently|right now|at present|at the end|this time|as well|safely|today)$','',o))
def clauses(text):
    text=re.sub(r"(?i)\b(mr|ms|dr|mrs)\.","",text)
    text=re.sub(r'(?:,? (?:and |but )?then |, (?:and |but )?after that |, but |, and (?=[A-Z]))','; ',text)
    text=re.sub(r'(\b(?:to|at|in|for|from|on|by|with) (?:the )?[a-zA-Z-]+|\b(?:has|held|grabbed|took|owns) (?:a |the )?\w+) and (?=[A-Z][a-z]+ (?:went|walked|moved|took|gave|picked|was|is|had)\b)',r'\1; ',text)
    text=re.sub(r'\s+and (?=(?:'+MOTION+'|'+GIVE+'|picked up|dropped|took|put down|put|left|grabbed|carried)\b)','; ',text)
    return [s.strip() for s in re.split(r'(?<!\d)\.(?:\s+|$)|\.(?!\d)|[;。！？?!；\n]+|[，,](?=然后|之后|接着|随后|后来|再|最后|现在|谁|他|她|把|再把)',text) if s.strip()]
def order(s):
    s=clean(s)
    for word,idx in TENSE.items():
        if s.startswith(word+' ') or s.endswith(' '+word) or s.startswith(word) and ord(word[0])>127:
            return idx,s.removeprefix(word).removesuffix(word).strip(' ，,')
    return 2,s
def comparison(s):
    if (m:=re.fullmatch(rf'(.+?) (?:is |was |seems |looks |ranks |stands |came |finished |arrived |comes |finished |came in |got there )?(?:a bit |slightly |much |just |somewhat |far |directly |immediately )?({CMP})(?: than)? (.+)',s)):
        a,term,b=m.groups();axis,sign=AX[term]
        if term in ('after','before') and len(a.split())>5:return
        return key(a),key(b),axis,sign
    if (m:=re.fullmatch('(.+?) (?:fit|fits|can fit) (?:in|inside|into) (.+)',s)):return key(m[1]),key(m[2]),'size',-1
    if (m:=re.fullmatch('(.+?) (?:outweighs|is heavier than|weighs more than|weighs less than|is lighter than) (.+)',s)):return key(m[1]),key(m[2]),'mass',-1 if any(w in s for w in ['less than','lighter than']) else 1
    if (m:=re.fullmatch('(.+?) (?:outran|beat|outpaced|preceded|finished ahead of|is ahead of) (.+)',s)):return key(m[1]),key(m[2]),'time',-1
    return zh_compare(s)
def zh_compare(s):
    m=re.fullmatch('(.+?)比(.+?)(?:更|还)?(高|低|矮|快|慢|重|轻|大|小|早|晚|贵|便宜|年长|年轻)',s)
    if not m:return
    axis,sign=AX[{'高':'taller','矮':'shorter','低':'lower','快':'faster','慢':'slower','重':'heavier','轻':'lighter','大':'larger','小':'smaller','贵':'pricier','便宜':'cheaper','早':'earlier','晚':'later','年长':'older','年轻':'younger'}[m[3]]]
    return m[1],m[2],axis,sign

def zh_noun(s):
    return re.sub('^(?:一(?:个|本|部|封|只|把|件|枚|支|张|台|串|条|杯|顶|块|袋|份)|那(?:个|本|只|把|份)|这(?:个|只|本|把)|自己的|那|这)','',s.strip(' ，')).removesuffix('了')
def zh_place(s):
    return zh_noun(s).removesuffix('里面').removesuffix('里').removesuffix('上')
def parse_zh(s):
    if (m:=re.fullmatch('(.+?)把(.+?)(?:转交|递|还|送|交|转送|借|传|转|卖|拿|让)给(?:了)?(.+)',s)):return 'give',m[1],zh_noun(m[2]),m[3]
    if (m:=re.fullmatch('(.+?)把(.+?)(?:放|放进|装入|装|塞|留|搁|藏|丢|放入|收|拿)(?:了)?(?:在|到|进|入)(?:了)?(.+)',s)):return 'put',m[1],zh_noun(m[2]),zh_place(m[3])
    if (m:=re.fullmatch('(.+?)(?:拿着|握着|带着|背着|拎着)(.+?)(?:去了|来到|走到|去往|到了|进入)(.+)',s)):return [('take',m[1],zh_noun(m[2])),('at',m[1],zh_place(m[3]))]
    if (m:=re.fullmatch('(.+?)(?:把)?(.+?)放下(?:了)?',s)) and '把' in s:return 'drop',s.split('把')[0],zh_noun(s.split('把')[-1].split('放下')[0])
    if (m:=re.fullmatch('(.+?)(?:给了|递给|送给|交给)(.{2,3}?)(一(?:个|本|把|只|串|张|份|支).+)',s)):return 'give',m[1],zh_noun(m[3]),m[2]
    if (m:=re.fullmatch('(.+?)(?:手里有|拿着|拿起了?|带着|拥有|背着|抱着|收到了|捡起了?|有|保管着)(.+)',s)):return 'take',m[1],zh_noun(m[2])
    if (m:=re.fullmatch('(.+?)(?:放下了?|扔掉了?|丢掉了?)(.+)',s)):return 'drop',m[1],zh_noun(m[2])
    if (m:=re.fullmatch('(.+?)在(.+?)(?:的)?(?:里面|里|之中|内)',s)) and re.search('包|箱|筐|盒|柜|屉|袋|篮|罐',m[2]):return 'inside',zh_noun(m[1]),m[2]
    if (m:=re.fullmatch('(.+?)(?:去了|去往|跑到|走到|移动到|来到了?|到了|前往|回到|进入了?|走进|搬到|去了|回到了|随后去|位于|现在在|在|去)(.+)',s)):return 'at',zh_noun(m[1]).removesuffix('现在').removesuffix('原来'),zh_place(m[2]).removeprefix('了')
def event(s):
    if not s:return
    if re.search('[一-鿿]',s):
        if r:=parse_zh(s):return r
    if m:=re.fullmatch(rf'(.+?) (?:is |was |stands |lies )?{DIREC} (.+)',s):
        if m[2] not in ('left','right') or ' of ' in s:return 'dir',m[1],m[3],m[2]
    if m:=re.fullmatch(r'(.+?) (?:is |was )?(?:either )?(?:in|at) (.+?) or (?:(?:in|at) )?(.+)',s):return 'either',m[1],m[2],m[3]
    if m:=re.fullmatch(r'(.+?) (?:is |was )(?:no longer|not) (?:in|at) (.+)',s):return 'not_at',m[1],m[2]
    if m:=re.fullmatch(r'(.+?) (?:is|was|has been|got) (?:given|handed|passed|lent|sent|sold|returned) (?:over )?to (.+?) by (.+)',s):return 'give',m[3],m[1],m[2]
    if m:=re.fullmatch(r'(.+?) (?:was|is|got) (?:given|handed|passed|lent|sent|sold) (.+?) by (.+)',s):return 'give',m[3],m[2],m[1]
    if m:=re.fullmatch(r'(.+?) (?:received|got|accepted|took|borrowed|bought|picked up|collected) (.+?) from (.+)',s):return 'give',m[3],m[2],m[1]
    if m:=re.fullmatch(rf'(.+?) (?:{GIVE}) (?:over )?(.+?) (?:over |back )?to (.+)',s):return 'give',m[1],m[2],m[3]
    if m:=re.fullmatch(rf'([\w-]+) (?:{GIVE}) (?:over )?([\w-]+) ((?:an?|the|his|her|their|this|that) .+)',s):return 'give',m[1],m[3],m[2]
    if m:=re.fullmatch(r'(.+?) (?:put|placed|left|set|slid|hid|dropped|stored|packed|tucked|puts|places|leaves|drops) (.+?) (?:down )?(?:in|into|inside|on|at|onto) (.+)',s):return 'put',m[1],m[2],m[3]
    if m:=re.fullmatch(r'(.+?) (?:carried|took|brought|moved|brings|takes|carries) (.+?) (?:over )?to (.+)',s):return [('take',m[1],m[2]),('at',m[1],m[3])]
    if m:=re.fullmatch(rf'(.+?) (?:{MOTION}) (?:back |over |on )?(?:to|into|towards|for|through) (.+?)(?: with (.+))?',s):
        return [('take',m[1],m[3]),('at',m[1],m[2])] if m[3] else ('at',m[1],m[2])
    if m:=re.fullmatch(r'(.+?) (?:entered|reached|visited|enters|reaches) (.+)',s):return 'at',m[1],m[2]
    if m:=re.fullmatch(r'(.+?) (?:is|was) (?:in|inside) (.+)',s):
        if re.search(r'\b(?:bag|box|case|basket|drawer|cupboard|wallet|pack|pouch|backpack|suitcase|envelope|pocket|satchel|crate|folder|jar|tin|container)\b',m[2]):return 'inside',m[1],m[2]
    if m:=re.fullmatch(r'(.+?) (?:is|was) (?:held|carried|owned|kept) by (.+)',s):return 'take',m[2],m[1]
    if m:=re.fullmatch(r'(.+?) (?:is|was) with (.+)',s):return 'take',m[2],m[1]
    if m:=re.fullmatch(rf'(.+?) (?:{POS}) (?:{PLACE}) (.+)',s):return 'at',m[1],m[2]
    if m:=re.fullmatch(rf'(.+?) (?:{DROP}) (.+)',s):return 'drop',m[1],m[2]
    if m:=re.fullmatch(rf'(.+?) (?:{TAKE}) (.+)',s):return 'take',m[1],m[2]
    if c:=comparison(s):
        a,b,k,d=c;return ('gt',a,b,k) if d>0 else ('gt',b,a,k)
    if m:=re.fullmatch(r'(.+?) (?:is|are) (?:afraid|scared|frightened) of (.+)',s):return 'afraid',singular(m[1]),singular(m[2])
    if m:=re.fullmatch(r'(.+?) (?:is|was) (?:an? |one of the )(.+)',s):return 'isa',m[1],singular(m[2])
    if m:=re.fullmatch(r'(.+?) (?:is|was|feels|felt) (\w+)',s):
        if m[2] in COLOR:return 'prop',m[1],m[2],'color'
        if m[2] in SENSE:return 'need',m[1],m[2]
def query(s):
    s=re.sub(r"\b(where|who|what)'s\b",r"\1 is",clean(s))
    s=re.sub(r'^(?:question:|tell me |can you tell me |please tell me |so,? |so |given all of this,? |based on this,? |at the end,? )+','',s).strip()
    s=re.sub(r'\b(?:currently|still|right now|now|at the end|at this point|in the end|out of them|of them all|among them|in total|altogether|today|at present|at last|by the end|of all|overall)\b',' ',s)
    s=' '.join(s.strip(' ,').split())
    def groups(pattern):
        m=re.fullmatch(pattern,s);return tuple(map(trim,m.groups())) if m else None
    if a:=groups('where (?:was|is) (.+?) (?:just |immediately )?(before|after) (?:going to |entering )?(.+)'):return 'when',a[0],a[2],a[1]
    if a:=groups('where will (.+?) go'):return 'destination',a[0]
    if a:=groups('why did (.+?) (?:go to|get|take|pick up|grab) .+'):return 'why',a[0]
    if a:=groups('where (?:is|are|was|were|can i find|would i find|could one find|can we find) (.+)'):return 'where',key(re.sub(' (?:located|kept|found|sitting|stored|standing|being kept|to be found)$','',a[0]))
    if a:=groups('where did (.+?) (?:end up|go|finish|stop)'):return 'where',a[0]
    if a:=groups('(?:which|what) (?:room|location|place|building|area) (?:is|does|can) (.+?) (?:in|at|end up in|be found in)'):return 'where',a[0]
    if a:=groups('(?:is|was|are) (.+?) (?:in|at|inside) (.+)'):return 'present',*a
    if a:=groups('how many (?:objects|items|things|possessions) (?:is|does|was) (.+?) (?:carrying|carried|holding|hold|have|own|carry)'):return 'count',a[0]
    if a:=groups('(?:what|which items|which objects) (?:is|does|was) (.+?) (?:carrying|holding|hold|have|own|carry)'):return 'list',a[0]
    if a:=groups('(?:what|which item) did (.+?) (?:give|hand|pass|lend|send|sell) to (.+)'):return 'transfer',a[0],'',a[1],'1'
    if a:=groups('(?:who|whom) did (.+?) (?:give|hand|pass|send|lend|sell) (.+?) to'):return 'transfer',a[0],a[1],'','2'
    if a:=groups('who (?:received|got|was given|was handed|took) (.+)'):return 'transfer','',a[0],'','2'
    if a:=groups('who (?:gave|passed|handed|sent|lent) (.+?) to (.+)'):return 'transfer','',a[0],a[1],'0'
    if a:=groups('who (?:gave|passed|handed|lent|sent) (.+)'):return 'transfer','',a[0],'','0'
    if a:=groups('(?:who|which person) (?:has|holds|is holding|owns|is carrying|carries|is in possession of|ends up with|ended up with|keeps|is left with|still has) (.+)'):return 'owner',a[0]
    if a:=groups('(?:who|whom) (?:is|does|was) (.+?) (?:belong to|with|held by|carried by|in the hands of)'):return 'owner',a[0]
    if a:=groups("in whose (?:hands|possession) is (.+)"):return 'owner',a[0]
    if a:=groups('(?:which|what) (?:bag|box|container) (?:is|has|contains|holds) (.+?)(?: in)?'):return 'container',a[0]
    if a:=groups('(?:does|is) (.+?) (?:have|hold|own|carrying|holding) (.+)'):return 'has',*a
    if a:=groups('(?:how do you go|how can (?:i|we|you) get|how to get|what is the route) from (.+?) to (.+)'):return 'route',*a
    if a:=groups(f'what is {DIREC} (.+)'):return 'neighbour',a[1],a[0]
    if a:=groups(f'what is (.+?) {DIREC} of'):return 'neighbour',a[0],INVERT[a[1]]
    if a:=groups(f'(?:is|was) (.+?) {DIREC} (.+)'):return 'affect',a[2],a[0],a[1]
    if a:=groups('what (?:is|are) (.+?) (?:afraid|scared|frightened) of'):return 'fear',a[0]
    if a:=groups('what colou?r is (.+)'):return 'attribute',a[0],'color'
    if re.match('(?:is|does|was) ',s) and (v:=comparison(s.split(' ',1)[1])):return 'larger',v[2],str(v[3]),v[0],v[1]
    if re.match(r'^(who|which|what|of |between )',s):
        if m:=re.search(r'\b('+CMP+r')\b',s):
            axis,direction=AX[m[1]]
            match=re.search(r'(?:(?:between|of) )?([\w-]+) (?:or|and|vs\.?) ([\w-]+)',s)
            choices=(match[1],match[2]) if match else ()
            return 'winner',axis,str(direction),*choices
    if re.search('[一-鿿]',s):
        s=re.sub(r'现在|目前|最后|到底|此刻|这时|这时候|如今|究竟|请问|呢$|啊$','',s)
        if m:=re.fullmatch('(.+?)(?:是)?在谁(?:那里|那儿|手里|手上|身上|这儿|处)?',s):return 'owner',zh_noun(m[1])
        if m:=re.fullmatch('谁(?:的手里有|手里有|拿着|拿到了|拥有|保管着|在保管|有|带着|背着)(.+)',s):return 'owner',zh_noun(m[1])
        if m:=re.fullmatch('(.+?)(?:在|到了|去了|在哪个地方)(?:哪儿|哪里|哪|什么地方|哪个房间|哪个地点|哪个城市|何处)',s):return 'where',zh_noun(m[1])
        if m:=re.fullmatch('(.+?)在(.+?)吗',s):return 'present',m[1],zh_place(m[2])
        if m:=re.fullmatch('(.+?)把(.+?)(?:交给|给|递给)(?:了)?谁',s):return 'transfer',m[1],zh_noun(m[2]),'','2'
        if m:=re.fullmatch('谁把(.+?)(?:交给|给|递给)(?:了)?(.+)',s):return 'transfer','',zh_noun(m[1]),m[2],'0'
        if m:=re.search('谁(?:最|更)?(重|轻|高|矮|早|晚|快|慢|大|小|贵|便宜|年轻|年长)',s):
            a=zh_compare('甲比乙'+m[1]);return 'winner',a[2],str(a[3])
        if s.endswith('吗') and (a:=zh_compare(s[:-1])):return 'larger',a[2],str(a[3]),a[0],a[1]
def parse(lines):
    facts=[];last=[];subject_ids=();obj=None;obj_id=0;miss=[]
    seen=set()
    for i,raw in enumerate(lines,1):
        time,s=order(raw)
        missing=re.match(rf'(?:{MOTION}|{GIVE}|{TAKE}|{DROP}|put|placed)\b',s)
        if missing and last:s=('they' if len(last)>1 else 'he')+' '+s
        if s.startswith(('把','又去','去了')) and last:s='他'+s.removeprefix('又')
        got=event(s)
        if not got:miss.append(i);continue
        for row in (got if isinstance(got,list) else [got]):
            op,*args=row;args=list(map(trim,args))
            subjects=[key(v) for v in re.split(r' and |, |和|与',args[0]) if key(v)] if op in ('at','not_at','take','drop','give','either','need') else [args[0]]
            origins=(i,)
            if len(subjects)==1 and subjects[0] in PRO:
                if subjects[0] in ('it','它') and obj:
                    subjects=[obj];origins=union(origins,(obj_id,))
                elif last:
                    subjects=last;origins=union(origins,subject_ids)
            if op in ('take','give','drop','put'):
                if args[1] in ('it','them','它','这个','它们') and obj:
                    args[1]=obj;origins=union(origins,(obj_id,))
                obj=args[1];obj_id=i
            if op=='at':
                # An inanimate holder can itself acquire a known location later.
                seen.update(subjects)
            for x in subjects:
                if not x or not all(args[1:]):continue
                facts.append((time,Frame(i,op,(x,*args[1:]),origins)))
            last=subjects;subject_ids=origins
    return [x for _,x in sorted(facts,key=lambda pair:pair[0])],miss
def infer(facts,ask,follow=True):
    w=World(follow=follow)
    for f in facts:w.apply(f)
    return w,w.resolve(*ask)
def read(text,verbose=True,follow=True):
    if not isinstance(text,str) or len(text)>14000:return
    ls=clauses(text)
    if len(ls)<2 or len(ls)>240:return
    q=ls.pop()
    ask=query(q)
    if not ask:return
    facts,miss=parse(ls)
    if not facts:return
    w,answer=infer(facts,ask,follow)
    if not answer:return
    value=answer.value
    out=dict(answer=value,support=answer.proof,kind=ask[0],confidence=answer.reliability,missing=miss)
    if verbose:out.update(question=q,query=ask,facts=[dict(source=ls[f.line-1],**vars(f)) for f in facts],steps=[f.render() for f in facts if f.line in answer.proof]+[answer.how],state=w.snapshot())
    return out
