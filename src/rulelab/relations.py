"""Local, readable arithmetic reasoning. Numeric inputs become labelled facts.
Resolve argument references before selecting an expression. All conditions depend on the current text.
"""
from __future__ import annotations
import itertools,re,collections
from dataclasses import dataclass
if __package__:
    from .amount import unit,analyze,checknum,value,show,structural,STOP,PRICE,BEGIN,END,LOSS,GAIN,RATE,AGG,has,COMPARE
else:
    from amount import unit,analyze,checknum,value,show,structural,STOP,PRICE,BEGIN,END,LOSS,GAIN,RATE,AGG,has,COMPARE
SYN={}
for words in ['buy bought buys buying purchased purchase purchasing','sell sold sells selling','eat ate eaten eats eating','get got gets getting','grow grew grows','give gave given gives giving','take took taken takes taking','lose lost loses losing','weigh weighed weighs weighs','win won wins','spent spend spending spends','throw threw thrown throwing','remove deleted delete deletes removed deleting deleting removes','find found finds','make made makes','pay paid pays','need required needs','start started begin began initially originally','come came comes','go went gone goes','pick picked picks','use used uses using','join joined joins','stay stayed remain remained remaining','add added adds','receive receives received','travel travels traveled travelled','leave left leaves','collect collected collects','write wrote written','read reads','put puts','break broke broken','measured measures measure','ran run runs','keep kept','jump jumps jumped','work works worked','drive drove drives','play played plays','see saw sees','pack package packets packs packages packet','shelf shelves','bookshelf bookshelves','dollar dollars money cost costs priced price cash','day days','year years','child children kid kids','person persons people','cookie cookies','sheep sheep','foot feet'].copy():
    v=words.split()
    for x in v:SYN[x]=v[0]
EVENT=set('buy sell eat get grow give take lose win spent throw remove find make pay need come go pick use join add receive travel leave collect write read put break measured ran work drive play see'.split())
DROP=set('have has had makes did does been having made being is were be got most large different several at exactly half after entire yet new there just onto also like enough too while yet before along using put with of in into to but who whom if whose their from and some more few our later needs an have there get for upon until through time rest second first third us them remained left today now ever still going few last another than once any each that per his then on she her he was all when what how where why you my your ours'.split())|STOP
SKIP=set('can could should would wants want decide must need first after before while finally originally initial later together still just are does has have had for get give got more do day going go very back there only some left would wanted able really'.split())|STOP
CATEGORIES=set('week day monday tuesday wednesday thursday friday saturday sunday yesterday today tomorrow last previous next first second third january february march april may june july august september october november december morning evening afternoon'.split())
ACT_NEG=r'\b(?:ate|eating|spent|spends|lost|drank|sold|sell|selling|threw|throw|throwing|gave|give|giving|left|cut|removed|deleted|used|eats|paid|took out|took away|picked|donated|returned|discount|tossed|decreased|lost|burned|flew away|destroyed|removed|read|used|broke|spilled|missing|ran away|took|separated|sends|sent|wasted|passed|consumed|distributed|shared|dropped|discarded|left over|lesser|fewer|less|shorter|younger|slower|lower|smaller|off|reduced)\b'
ACT_POS=r'\b(?:joined|got|bought|added|add|found|gained|more|arrived|received|extra|picked up|took in|won|came|incoming|also|collected|new|purchase\w*|another|increased|longer|older|higher|heavier|taller|larger|further|farther|greater)\b'
BEFORE=r'\b(?:originally|initially|in the beginning|at first|to begin|to start|before|at the start|at the beginning|start with|did .+? have at first)\b'
CLOSED=r'\b(?:left|remain\w*|still|after|remaining|end|change|unsold|now)\b'
SHARE=r'\b(?:equally|every|distributed|equal|divided|divide|each|per|split|group\w* of|packs? of|box\w* of|package\w* of|shared|apiece|same number|same amount|times|twice)\b'
QUESTION=r'\b(?:how|what|which)\b'
def words(s):
    return [SYN.get(x,unit(x)) for x in re.findall('[a-z]+',s) if x not in DROP or x in CATEGORIES]
def basic(s):
    return [SYN.get(x,unit(x)) for x in re.findall('[a-z]+',s)]
def endname(s):
    return {x for x in re.findall('[a-z]+',s) if x not in SKIP and x not in SYN and len(x)>1}
@dataclass
class Fact:
    i:int
    pre:str
    post:str
    topic:set
    unit:str
    events:set
    actor:str
    period:set
    loss:bool
    gain:bool
    rate:bool
    total:bool
    final:bool
    rel:bool
def facts(a):
    ctx=a['s'];indices=list(re.finditer(r'#(\d+)',ctx));out=[]
    for j,z in enumerate(indices):
        i=int(z[1]);lo=indices[j-1].end() if j else 0
        hi=indices[j+1].start() if j+1<len(indices) else len(ctx)
        before=ctx[lo:z.start()];after=ctx[z.end():hi]
        pre=re.split(r'[.,?!;:]| and | while | but | if | then | whereas | how ',before)[-1].strip()
        post=re.split(r'[.,?!;:]| and | while | but | if | then | whereas | how | what ',after)[0].strip()
        if not pre and out and not re.search(r'[.?!]',before):
            pre=out[-1].pre
        t=[]
        if pre.endswith('$'):t=['dollar']
        for name in post.split()[:5]:
            if name in ('more','less','fewer','other','additional','extra','new','different','another'):continue
            if t and name in ('joined','came','lived','used','could','living','finally','ran','remaining','sitting','spent','working','working','standing','belong','left','long','tall','wide'):break
            if name=='of' and post.split('of ')[-1].startswith(('them','it')):break
            if name in ('of','the'):continue
            if name in STOP or not name.isalpha() or name in ('go','times','goes','costs','were','went','need','needs','from','require','requires','would','can','every','equally','still','gets','further','older','longer','farther','each','lesser','cheaper','above','visit','away','yesterday','today','tomorrow','did','cost','her','their','a','will'):break
            t.append(SYN.get(name,unit(name)))
            if len(t)>=3:break
        tag=t[-1] if t else ''
        if not t and out and re.match('^(?:of |them|more |less |left|new |remaining|each|today|yesterday|on |$)',post):tag=out[-1].unit
        sent=re.split('[.?!;]',ctx[:z.start()])[-1]
        subject=next((x for x in re.findall('[a-z]+',sent) if x not in SKIP and x not in ('there','were','some','if','when')), '')
        if (not subject or re.match(r'^(?:he|she|they|it|after|if he|if she|if they|then he|then she)\b',sent.strip())) and out:subject=out[-1].actor
        nears=pre[-65:]+' '+post
        ev=set(basic(pre)) & EVENT
        if not ev and out and not re.search(r'[.?!]',before) and not re.search(r'\b(?:was|had|contains|is)\b',pre):ev=out[-1].events
        lost=has(pre,ACT_NEG) or has(post,r'\b(?:went away|were lost|left the|did not|did n t|do n t|not come|never|fewer|less|lesser|shorter)\b')
        gain=has(pre,ACT_POS) or has(post,r'\b(?:joined|more|extra|further|longer|farther|greater|older|new)\b')
        if re.search(r'gave (?:him|her|them)|picked up',pre):gain=True;lost=False
        if re.search(r'not |n t ',post):lost=True;gain=False
        rate=has(nears,SHARE)
        total=has(nears,AGG)
        final=has(post,r'\b(?:remaining|left|still|remain\w*)\b') or has(pre,r'\b(?:now|remaining|still|end|finally)\b')
        rel=has(post,r'\b(?:than|lesser|fewer|more|older|longer)\b')
        out.append(Fact(i,pre,post,set(t) or ({tag} if tag else set()),tag,ev,subject,set(words(nears)) & CATEGORIES,lost,gain,rate,total,final,rel))
    return out
def fold(indices,op='+'):
    it=iter(indices);ans=next(it)
    for i in it:ans=(op,ans,i)
    return ans
def reason(a):
    fs=facts(a);b=a['b'];q=a['q'];s=a['s'];v=a['v'];n=len(fs)
    terms=set(words(q));events=set(basic(q)) & EVENT
    which=set(re.findall('[a-z]+',q))
    def yes(x):return has(q,x)
    def isdiv(x,y):return x and y and max(x,y)%min(x,y)==0
    def rate_pair(ids,prefer_div):
        i,j=ids
        return ('/' if prefer_div and isdiv(v[i],v[j]) else '*',i,j)
    def emit(expr,msg):
        return expr,msg
    def pick(fs,fn):
        chosen=[f for f in fs if fn(f)]
        return chosen if len(chosen)>=2 else fs
    total=yes(AGG);delta=yes(r'\b(?:how (?:many|much) (?:more|fewer|less|farther|longer|larger|older)|than|difference|need\w* .+? to|additional|short of)\b')
    rate=has(s,SHARE);qr=yes(SHARE) or yes(r'\b(?:one|single|a single)\b')
    before=yes(BEFORE);closed=yes(CLOSED);rem=yes(r'\b(?:left|still|remaining|remain\w*|unsold|change)\b')
    paid=has(s,PRICE)
    diff=has(b,r'\b(?:than|lesser)\b')
    # Attach unique descriptions (e.g. colour or date) to the affected facts, before arithmetic.
    alltags=set.union(*(f.topic for f in fs))
    attr=terms&alltags
    head=re.search(r'how (?:many|much) (?:more |fewer |less )?([a-z]+)',q)
    head=SYN.get(head[1],unit(head[1])) if head else ''
    requested=[x for x in fs if head in x.topic]
    if head and len(requested)==len(fs) and total and not has(b,r'\b(?:per|every|each|times)\b') and not delta:
        return emit(fold([x.i for x in fs]),'同类分量合计')
    if len(requested)==2 and len(fs)>2 and not (total or delta or qr) and (rem or yes(EVENT_LOCAL)) and any(f.final for f in requested):
        return emit(('-',requested[0].i,requested[1].i),'从已知同单位存量确定总变化')
    def relevant(f):return bool(f.topic&terms)
    def rank(f):
        return (len(f.topic & terms),int(f.actor in which),int(bool(f.events & events)),len(f.period&terms))
    act=[f for f in fs if f.events & events]
    actors=[f for f in fs if f.actor in which]
    dated=[f for f in fs if f.period&terms]
    specific=[f for f in fs if (f.topic & terms) and (len(f.topic & terms)>=2 or (f.topic&terms)-set.intersection(*(x.topic for x in fs)))]
    hits=[f for f in fs if relevant(f)]
    prices=[f for f in fs if f.unit=='dollar' or f.pre.endswith('$')]
    if n>=3 and has(b,r'\b(?:square|length|long)\b') and has(b,r'\b(?:wide|width)\b'):
        if n==3 and (delta or rem):return emit(('-',('*',0,1),2),'先计算面积，再扣去已有面积')
    if n==2 and has(b,r'\b(?:rest|remaining|remainder|others|balance)\b') and not total and not qr:return emit(('-',0,1),'从总量中去掉已知的一组')
    if delta and len(fs)==2 and yes(r'\bthan\b') and has(s,r'\b(?:stayed|survived|remained|the rest|staying)\b'):
        small,big=sorted(range(2),key=lambda x:v[x])
        return emit(('-',('-',big,small),small),'总数拆为互补的两组后求差')
    if delta and len(fs)>=3 and yes('than') and has(b,r'\bsome\b') and fs[-1].final and any(f.gain for f in fs[1:-1]) and yes(r'add|spen|bought|receiv|earn|gain'):
        return emit(('-',fs[0].i,fs[-1].i),'同一存量的增加量与减少量相差起止净值')
    if len(fs)>=3 and delta and rem and yes('than'):
        current=[f for f in fs if f.final or has(f.pre,'after|still|now')]
        if len(current)>=2:fs=current
        elif len(current)==1:
            alt=[f for f in fs if f.topic&terms and not f.topic&current[0].topic]
            if len(alt)==1:fs=alt+current
    if n>=3 and rate and not delta and not qr:
        multi=[f for f in fs if has(f.pre+' '+f.post,r'\b(?:per|each|every)\b')]
        if not multi and all(f.topic&fs[0].topic for f in fs) and total:return emit(fold(range(n)),'合计同单位的各份数量')
        if len(multi)==n and n==3 and len(hits)<=1 and total:return emit(fold(range(n),'*'),'连乘各层数量')
        if len(hits)>=2 and all(not m in hits for m in multi) and multi and len(hits)<n:
            return emit(fold([f.i for f in hits]),'求的是份数，省略每份的内容')
        if len(act)==1 and total and act[0].rate and len(fs)==3 and fs[-1].final and act[0]!=fs[-1]:
            return emit(('*',0,1),'用已知份数计算发生的动作数量')
        if len(hits)==2 and (rem or yes(r'\bdid .+(?:give|sell|spend|lose|use|eat)\b')) and (hits[1].final or hits[0].final):
            return emit(('-',hits[0].i,hits[1].i),'从前后数量计算转出总量')
    if len(dated)>=2 and len(dated)<n:fs=dated
    if len(actors)>=2 and len(actors)<len(fs) and not total and not qr and not (rate and len(hits)<2):
        fs=pick(fs,lambda f:f.actor in which)
    if len(act)>=2 and len(act)<len(fs) and not qr and (delta or (not rate and (total or yes(r'\bdid\b')))) and (not hits or any(x in act for x in hits)):
        fs=pick(fs,lambda f:bool(f.events&events))
    if len(specific)>=2 and len(specific)<len(fs) and not qr and not (rate and total and not delta):
        fs=pick(fs,lambda f:f in specific)
    if len(hits)>=2 and len(hits)<len(fs) and not qr and (delta or not rate or (len(hits)==2 and (rem or not total))):
        fs=pick(fs,relevant)
    if len(prices)==2 and yes(PRICE) and (delta or rem or before):fs=prices
    idx=[f.i for f in fs];i,j=idx[:2];p,m=('+',i,j),('-',i,j)
    first,second=fs[:2];same=bool(first.topic&second.topic or first.unit and first.unit==second.unit)
    if len(fs)==2:
        if yes(r'\btimes\b'):return emit(('/',i,j),'求倍数')
        if delta and not (yes('than') and has(b,r'\bmore\b') and not yes('more|fewer|less')):
            if yes('than') and (first.total or second.total or has(b,r'\btogether\b')) and not diff:
                big=max(idx,key=lambda t:v[t]);other=j if big==i else i
                return emit(('-',('-',big,other),other),'先由总量减去已知分量，再比较两部分')
            return emit(m,'比较问题中指向的两个量')
        if diff and (first.rel or second.rel):
            rel,known=(first,second) if first.rel else (second,first)
            positive=has(rel.post,r'\b(?:more|greater|larger|older|higher|longer|further|farther|heavier|taller)\b')
            if total:
                return emit(('+',known.i,('+' if positive else '-',known.i,rel.i)),'先恢复相差的数量，再合计')
            # Inverse relation when the quantity supplied is the larger/smaller subject itself.
            subject_in_q=rel.actor in which
            reverse=bool(rel.actor==known.actor and not subject_in_q and rel.actor)
            if rel.topic and known.topic:
                key=rel.topic&known.topic
                if not rel.actor or not subject_in_q or rel.actor not in rel.pre.split()[:1]:
                    if key and not key&terms:reverse=True
                    if not key and known.topic&terms:reverse=True
            return emit(p if positive!=reverse else m,'根据比较方向恢复未知量')
        if not total and not delta and len(fs)==2 and has(b,r'\b(?:more|fewer|less)\b') and has(b,'while others|the others') and not rem:
            return emit(m,'由两组的差恢复另一组')
        if has(s,r'\bdiscount|coupon|paid .*change|money .+left|change .+back'):return emit(m,'扣除已知金额')
        if before and (first.loss or second.loss or has(b,r'\b(?:sold|gave|spent|lost|removed|ate|eating|after using|used|gave away)\b')) and not has(b,BEFORE):
            return emit(p,'初始量等于剩余量加支出')
        if before and (first.gain or second.gain or has(b,BEGIN)):return emit(m,'初始量扣除后来增加的部分')
        if has(b,r'\bsome\b') and (first.final or second.final) and (first.loss or second.loss) and not yes(r'\b(?:give|gave|sell|sold|spend|lose|eat|use|left)\b'):
            return emit(p,'合并已交出和仍持有的数量')
        if len(idx)<n and (delta or rem or yes('how many more|than') or not rate or (total and len(hits)==2 and len(hits)<n and not any(f.rate for f in fs))):
            return emit(m if delta or (any(f.loss or f.final for f in fs) and not total) else p,'按问题中的属性过滤无关数量')
        if qr and isdiv(v[i],v[j]) and not total and not delta:return emit(('/',i,j),'按份分配或反求每份')
        if has(b,SHARE) and not delta:
            if (rem or yes(r'\b(?:give|use|gave|sell|spend|eat)\b')) and same and not qr:return emit(m,'同类存量取差')
            if (first.total or second.total or has(b,r'\btotal\b')) and not total and isdiv(v[i],v[j]):return emit(('/',i,j),'总量除以每份或份数')
            if total or yes(r'\b(?:in all|altogether)\b'):return emit(('*',i,j),'每份乘份数')
            if isdiv(v[i],v[j]) and (same or not has(b,r'\beach [^#.]{0,40}#') or has(b,r'split|equally|package\w* of|group\w* of|shared|distributed')):return emit(('/',i,j),'用整除关系反求份数')
            return emit(('*',i,j),'单位数量换算')
        if total and not rem:return emit(p,'合计给出的分量')
        if second.gain and not second.loss and closed and not first.final and not second.final:return emit(p,'存量加上新增数量')
        if (first.final or second.final or has(b,AGG)) and not rem and not total:return emit(m,'由已知总量反推缺少的分量')
        if yes(r'\b(?:start|begin|before|originally|initially)\b') and has(b,ACT_NEG):return emit(p,'把减少量还原')
        if rem or first.loss or second.loss:return emit(m,'扣除已移出的数量')
        if has(b,r'\b(?:before|after|originally|at first|at the start)\b') and yes(r'\b(?:did|had|how much)\b'):return emit(m,'由前后快照求变化量')
        if (first.gain or second.gain) and (closed or yes('how many .+have')):return emit(p,'新增数量并入存量')
        if paid and not same and not total and not closed:return emit(rate_pair(idx,qr or yes(r'\b(?:a|one|an)\b')),'单价与数量的换算')
        if len(fs)==n:return emit(structural(a),'应用两量关系')
        return emit(p,'合计筛选后的记录')
    # Three or more operands. First try an explicit contrast with two named sides.
    if delta and ' than ' in q:
        left,right=[set(words(x)) for x in q.split(' than ',1)]
        def align(f):
            tags=f.topic|f.period|f.events|{f.actor}
            return len(tags&(left-right))-len(tags&(right-left))
        lft=[f.i for f in fs if align(f)>0];rgt=[f.i for f in fs if align(f)<0]
        if lft and rgt:
            def subtotal(ix):
                ordered=[f for f in fs if f.i in ix];x=ix[0]
                for f in ordered[1:]:x=('-' if f.loss and not f.gain else '+',x,f.i)
                return x
            return emit(('-',subtotal(lft),subtotal(rgt)),'分别计算比较两侧的数量')
        if any(f.final for f in fs) and any(f.gain for f in fs) and yes(r'\b(?:lost|deleted|spent|gave|sold|ate|used|removed|bought)\b'):
            return emit(('-',idx[0],idx[-1]),'增减两次的差等于起止净变化')
    if diff and not delta and not rate:
        acc=idx[0]
        for f in fs[1:]:acc=('-' if f.loss or has(f.post,'less|fewer|shorter') else '+',acc,f.i)
        return emit(acc,'沿连续比较关系逐次计算')
    if rate and not delta:
        if len(hits)==1 and not qr:
            target=hits[0];partners=[f for f in fs if f!=target and (f.topic&set(words(target.pre+' '+target.post)))]
            if partners and (not total or len(fs)>2):return emit(('*',target.i,partners[0].i),'配对单位和所问项目')
        # Unit labels and rates constrain which two numbers form a group.
        links=[]
        for x,y in itertools.combinations(fs,2):
            weight=2*int(bool(x.topic&y.topic))+int(x.unit==y.unit and x.unit!='')
            if weight:links.append((weight,x.i,y.i))
        if len(fs)==3 and links and len(links)<3:
            _,u,w=max(links);z=next(t for t in idx if t not in (u,w))
            if not total and not hits and isdiv(v[u],v[w]) and not closed:return emit(('/',u,w),'同一单位总量除以每份量')
            if qr and not total:
                if len(hits)==1 and hits[0].i in (u,w) and isdiv(v[hits[0].i],v[z]):
                    return emit(('/',hits[0].i,z),'取问题指明的类别，按份均分')
                if len(hits)==1 and hits[0].i==z and not (first.loss or second.loss or any(f.final for f in fs)):
                    return emit(('/',u,w),'两个同单位数量相除')
                if v[u]!=v[w] and isdiv(abs(v[u]-v[w]),v[z]):return emit(('/',('-',u,w),z),'先扣减，再按份均分')
                if isdiv(v[u]+v[w],v[z]):return emit(('/',('+',u,w),z),'合并后平均分配')
                return emit(('/',u,w),'用同单位量反推份数')
            if len(hits)==2 and not total and (rem or yes(EVENT_LOCAL)):return emit(('-',hits[0].i,hits[1].i),'只比较同类数量')
            if len(hits)==1 and hits[0].i in (u,w):return emit(('*',hits[0].i,z),'选定所问类别并乘份数')
            if (total or closed) and len(hits)>=2 and paid and (fs[0].loss or fs[-1].loss):return emit(('*',('-',u,w),z),'先算出每期净收入')
            if total and len(hits)>=2:return emit(('*',('+',u,w),z),'合并每份的同类分量后乘份数')
        if len(fs)==3:
            if qr and not total:
                valid=[]
                for x,y,z in [(idx[0],idx[1],idx[2]),(idx[1],idx[2],idx[0]),(idx[0],idx[2],idx[1])]:
                    for op in ('-','+'):
                        t=('/',(op,x,y),z);val=value(t,v)
                        if val and val.denominator==1:valid.append(t)
                if valid:return emit(valid[0],'选择可整分的组合')
            if rem or has(b,r'\b(?:gave|sold|away|sent|sends|used)\b'):return emit(('-',('*',i,j),idx[-1]),'先算总量，再扣除变化量')
            if total and len(hits)==2 and not all(f.rate for f in fs):
                rest=next((k for k in idx if k not in [h.i for h in hits]),None)
                if rest!=None:return emit(('*',('+',hits[0].i,hits[1].i),rest),'分类汇总后乘以份数')
            if total and not qr and not has(b,'each|per |every |times|twice'):return emit(fold(idx),'合并相同单位的分量')
            if total:return emit(fold(idx,'*'),'连乘各层数量')
    if len(fs)==3 and (fs[-1].final or has(b,AGG) or has(b,r'\b(?:after|remaining|some)\b') and has(b,ACT_NEG)) and not total:
        k=idx[-1]
        if second.gain and not second.loss:return emit(('-',('+',i,j),k),'合并增加量后扣除终值')
        return emit(('-',max(idx,key=lambda a:v[a]),fold([x for x in idx if x!=max(idx,key=lambda a:v[a])])),'从总量中扣除已知分量')
    if delta:
        x,y=sorted(fs,key=rank,reverse=True)[:2];return emit(('-',x.i,y.i),'对齐问题中的两个对象')
    if total and not closed:return emit(fold(idx),'合并所有相关分量')
    x=idx[0]
    for f in fs[1:]:
        negative=f.loss and not f.gain or f.final or rem and not f.gain
        x=('-' if negative else '+',x,f.i)
    return emit(x,'按出现次序跟踪库存增减')
EVENT_LOCAL=r'\b(?:gave|sold|spent|cost|give|sell|use|eat|lose|purchase)\b'
def solve(a,verbose=False):
    if not a:return
    expr,why=reason(a);v=value(expr,a['v'])
    if v is None:return
    formula=show(expr,[chr(65+i) for i in range(a['n'])])
    out=dict(answer=checknum(v),expression=expr,formula=formula,engine='relations_math',kind='amount',
        steps=[why,', '.join(f'{chr(65+i)} = {checknum(x)}' for i,x in enumerate(a['v'])),formula+' = '+checknum(v)])
    if verbose:out['links']=[dict(index=f.i,subject=f.actor,terms=sorted(f.topic),events=sorted(f.events),time=sorted(f.period)) for f in facts(a)]
    return out
