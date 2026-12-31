"""Produce explainable arithmetic programs using only English observations and final scalars.
All values of a row are exact rationals. No annotated operators or external runtime are used.
"""
import re,json,itertools,functools
from fractions import Fraction as F
from collections import Counter,defaultdict
from pathlib import Path
NUMBER=r'(?<!\w)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
TOK=r'[a-z]+(?:\'s)?|[#]\d+|[$%.,?!;:]'
RATE=r'\b(?:each|every|per|apiece|equal\w*|same number|each one|one dozen|rate|shared|divide\w*|split|distributed|times|twice|average|dozen)\b'
AGG=r'\b(?:in all|altogether|together|in total|sum|total|combined|overall|all of|both|joined|entire|all together|among|in addition)\b'
LOSS=r'\b(?:lost|ate|used|gave|given|gives|spent|bought with|took away|paid|sells?|sold|burned|broke|cut|threw|consumed|removed|dropped|took out|borrowed|left|lent|donated|taken|gave away|disappeared|eats?|drank|used up|returned|lost|leaked|delivered|tore|discount|reduced|destroyed|put back|go away|flew|fled|died|recycled|leave|wasted|tossed|passed|broke|poured out|ran away|away|off|out of)\b'
GAIN=r'\b(?:another|more|joined|received|bought|got|added|won|earned|found|extra|picked|made|also|new|additional|increased|collected|purchased|restocked|gave him|gave her|gained|gave them|brought|saved|came|arrived|buys?|plus)\b'
COMPARE=r'\b(?:difference|more|fewer|less|greater|older|younger|longer|shorter|higher|lower|smaller|larger|taller|cheaper|faster|bigger|heavier|than|further|farther|exceed\w*|behind|ahead|minus)\b'
END=r'\b(?:left|remains?|remaining|rest|still|remain|change|now|end|finally|current\w*|has left|at last|after|survived)\b'
BEGIN=r'\b(?:initially|originally|at first|start\w*|begin\w*|began|before|original|initial|at the outset|to begin with)\b'
PRICE=r'\$|\b(?:dollars?|paid|pay|pays|spend|spent|costs?|price|cents?|money|euros?|worth|cash|pounds? sterling)\b'
EVENT=r'\b(?:buy|receive|give|eat|sell|pay|spend|take|lose|donate|use|purchase|gain|put|find|drink|make|gave|bought|received|lost|ate|sold|spent|used|donated)\b'
STOP=set("a an the and or now then on into onto from at to if by for this that those these than just far every as up of in is are how where why what who which did do does had have has not no all both with there left now much many total would could will after before some him it its they he she his her their them each another more other i you my per were was only still also".split())
def has(s,p):return re.search(p,s) is not None
def canon(s):
    return ' '.join(s.lower().replace('’',"'").replace("n't"," not").replace("’s","").replace('$',' $ ').replace('-',' ').split())
def unit(w):
    if w=='$':return 'dollar'
    if w in ('children','people','feet','mice'):return dict(children='child',people='person',feet='foot',mice='mouse')[w]
    if w.endswith('ies') and len(w)>4:return w[:-3]+'y'
    if w.endswith(('ches','shes','xes','sses')):return w[:-2]
    return w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith(('ss','us','is')) else w
def terms(s):return [unit(x) for x in re.findall(TOK,s) if x not in STOP and (x[0].isalpha() or x=='$')]
def extract(raw):
    values=[]
    def sub(m):
        values.append(F(m[0].replace(',','')));return ' #'+str(len(values)-1)+' '
    if not isinstance(raw,str) or len(raw)>1450 or re.search('[一-鿿]',raw):return
    a=re.sub(NUMBER,sub,raw)
    if not 2<=len(values)<=6:return
    s=' '.join(re.findall(TOK,canon(a)))
    matches=list(re.finditer(r'\b(?:how (?:much|many|far|long|old|tall|big|large|high|fast|wide|often|heavy|deep|small)|what (?:amount|is|was|are|will|would|number|did|does|fraction)|find the|calculate the)\b',s))
    if not matches:return
    idx=matches[-1].start()
    if idx<2:
        parts=s.split('?')
        if len(parts)==2 and parts[1].strip():s=parts[1].strip()+' . '+parts[0].strip();idx=s.rfind(' . ')+3
    q=s[idx:].strip();b=s[:idx].strip()
    return s,b,q,tuple(values)
def checknum(v):
    return str(v.numerator) if v.denominator==1 else ('%.10f'%float(v)).rstrip('0').rstrip('.')
def calc(op,x,y):
    if op=='+':return x+y
    if op=='-':return abs(x-y)
    if op=='*':return x*y
    if op=='/':return max(x,y)/min(x,y) if min(x,y)>0 else None
def value(expr,nums):
    if isinstance(expr,int):return nums[expr]
    op,x,y=expr
    a=value(x,nums);b=value(y,nums)
    if a is None or b is None:return
    return calc(op,a,b)
def show(expr,vals):
    if isinstance(expr,int):return str(vals[expr])
    op,x,y=expr
    a,b=show(x,vals),show(y,vals)
    if op=='-':return f'|{a} − {b}|'
    if op=='/':return f'大数除以小数({a}, {b})'
    return f'({a} '+('×' if op=='*' else '+')+f' {b})'
@functools.lru_cache(None)
def formulas(n):
    seq=list(range(n));pool=[]
    # Simpler programs cost less. Absolute difference and larger/smaller ratio avoid sign duplicates.
    for i,j in itertools.combinations(seq,2):
        for op in '+-*/':pool.append((op,i,j))
    for a,b,c in itertools.combinations(seq,3):
        for op in '+*':pool.append((op,(op,a,b),c))
        for i,j,k in [(a,b,c),(b,c,a),(a,c,b)]:
            for op in '+-*/':
                for out in '+-*/':
                    if op==out and out in '+*':continue
                    pool.append((out,(op,i,j),k))
    return tuple(pool)
def analyze(raw):
    p=extract(raw)
    if not p:return
    s,b,q,v=p;n=len(v);features=set()
    def flag(label,cond):
        if cond:features.add(label)
        return bool(cond)
    for name,pat in [('rate',RATE),('loss',LOSS),('gain',GAIN),('total',AGG),('compare',COMPARE),('price',PRICE),('end',END),('start',BEGIN),('event',EVENT)]:
        for letter,x in [('b',b),('q',q)]:flag(letter+'_'+name,has(x,pat))
    qw=terms(q);query=set(qw)
    flag('q_delta',has(q,r'\b(?:how (?:many|much) (?:more|less|fewer)|difference|than|how (?:much|many) (?:further|farther)|need\w*|short of|additional)\b'))
    flag('q_rate',has(q,r'\b(?:each|every|per|one|single|unit|equally|apiece|same number|one of)\b'))
    flag('q_final',has(q,r'\b(?:left|remain\w*|rest|change|missing|still)\b'))
    flag('b_delta',has(b,r'\bthan\b'))
    flag('b_aggregate',has(b,r'\b(?:total|altogether|in all|in total|combined|together|among|of (?:which|them)|out of)\b'))
    flag('q_startpos',has(q,r'\b(?:originally|at first|start|before|initial\w*|beg\w+)\b'))
    flag('q_one',has(q,r'\b(?:one|single|each|per)\b'))
    flag('q_num',bool(re.search('#',q)))
    flag('q_oneitem',has(q,r'\b(?:does|did|would|will|for|of) (?:a|an|one)\b'))
    flag('each_is_num',has(b,r'\beach [^#.]{0,34}#'))
    flag('group',has(s,r'\b(?:equal\w*|divide\w*|shared|split|distribut\w*|partition\w*)\b'))
    flag('ratio',has(s,r'\b(?:times|twice|dozen|double|half|triple|average|product)\b'))
    flag('price_onetime',has(s,r'\b(?:discount|coupon|flat|additional fee|tax|change|saving\w*|paid back|off|profit|returned)\b'))
    flag('b_current',has(b,r'\b(?:now|currently|remaining|left|remain\w*|still|then had|ended up)\b'))
    flag('b_unknown',has(b,r'\b(?:some|several|few|bunch|number of|rest|remaining)\b'))
    flag('extra',has(b,r'\b(?:more|another|extra|additional|also)\b'))
    flag('q_times',has(q,r'\btimes\b'))
    flag('q_before',has(q,r'\bbefore\b'))
    flag('q_has',has(q,r'\b(?:has|have|does|own\w*)\b'))
    flag('q_diffobj',has(q,r'\b(?:each|both|all|combined|different|other|rest|together|total|altogether)\b'))
    flag('q_needs',has(q,r'\b(?:need|needed|required|reach|enough|lack\w*)\b'))
    flag('amount_repeated',len(v)>len(set(v)))
    flag('same_verb',has(b,r'\b(has|had|have|ate|sold|bought|picked|owns|made)\b.*\b\1\b'))
    flag('possess',has(b,r'\b(?:has|have|had|owns?|contained|contains|holding|there (?:are|were))\b'))
    tok=s.split();names=[];objs=[];context=[];matches=[];verb=[]
    for i in range(n):
        k=tok.index('#'+str(i))
        pre=' '.join(tok[max(0,k-7):k]);post=' '.join(tok[k+1:k+7])
        heads=[]
        for j,word in enumerate(tok[k+1:k+4]):
            if word[0] in '#.,!;:?' or word in STOP-{'more','other','new','another'} or word in ('cost','costs','went','go','bought','gave','weigh','used','got','spent','takes'):break
            if word not in STOP:heads.append(unit(word))
        if pre.endswith('$'):heads=['dollar']
        local=re.split(r'[.,;]| #\d+',pre)[-1]
        subj=terms(local);subj=subj[0] if subj else None
        t=str(i);obj=set(heads)
        flag('known'+t,bool(obj));flag('target'+t,bool(query&obj))
        flag('focus'+t, bool(subj and subj in query))
        flag('rate'+t,has(local+' '+post.split('#')[0],RATE))
        flag('money'+t,has(' '.join(tok[max(0,k-1):k+2]),PRICE))
        flag('loss'+t,has(local,LOSS))
        flag('gain'+t,has(local,GAIN) or post.startswith(('more ','additional ','extra ')))
        flag('relative'+t,has(post.split('#')[0],r'\b(?:than|fewer|more|less)\b'))
        flag('question'+t,'#'+t in q)
        names.append(subj);objs.append(obj);matches.append(len(query&obj));context.append((pre,post,local))
    for i,j in itertools.combinations(range(n),2):
        pair=f'{i}{j}';a,c=v[i],v[j]
        flag('unit'+pair,bool(objs[i]&objs[j]))
        flag('equal'+pair,bool(objs[i]) and objs[i]==objs[j]);flag('subject'+pair,names[i] and names[i]==names[j])
        flag('divisible'+pair,min(a,c)>1 and max(a,c)%min(a,c)==0)
        flag('larger'+pair,a>c)
    flag('same',bool(objs[0]&objs[1]));flag('targets',sum(x>0 for x in matches)>1)
    flag('diff',bool(objs[0] and objs[1] and not objs[0]&objs[1]))
    return dict(n=n,features=features,v=v,b=b,q=q,s=s,objs=objs,names=names,contexts=context,matches=matches)
def choose_pair(a):
    n=a['n'];f=a['features'];m=a['matches']
    if n==2:return 0,1
    def rank(pair):
        i,j=pair;t=f'{i}{j}'
        return (min(m[i],m[j]),m[i]+m[j],int('focus'+str(i) in f)+int('focus'+str(j) in f),int('unit'+t in f),-abs(i-j),j)
    return max(itertools.combinations(range(n),2),key=rank)
def structural(a):
    f=a['features'];v=a['v'];i,j=choose_pair(a)
    def yes(*x):return any(y in f for y in x)
    partial=bool(a['n']>=3 and min(a['matches'][i],a['matches'][j])>0 and sum(t>0 for t in a['matches'])==2)
    match=bool(a['objs'][i]&a['objs'][j]);div=min(v[i],v[j])>1 and max(v[i],v[j])%min(v[i],v[j])==0
    plus=('+',i,j);minus=('-',i,j);product=('*',i,j);divide=('/',i,j)
    if yes('q_delta') and not yes('q_times'):return minus
    if yes('b_delta') and not yes('ratio'):
        if yes('q_total'):return ('+',0,('+',0,1)) if has(a['b'],r'\bmore\b') else ('+',0,('-',0,1))
        if yes('focus0') and not yes('focus1'):return minus if has(a['b'],r'\bmore\b') else plus
        return plus if has(a['b'],r'\bmore|older|greater|taller|longer\b') else minus
    if yes('q_times'):return divide
    if yes('price_onetime') and not yes('q_total'):return minus
    if yes('q_final') and not yes('b_rate','group'):return minus
    if yes('q_startpos'):
        if yes('b_loss') and not yes('b_gain'):return plus
        if yes('b_gain'):return minus
    if yes('b_rate','group','q_rate','ratio') and not partial:
        if yes('q_rate','group') and div and not yes('q_total'):return divide
        if yes('q_total') and not match:return product
        if yes('q_total','q_num') and not yes('q_rate'):return product
        if yes('q_oneitem') and div:return divide
        if match and yes('b_loss','b_current','b_aggregate'):return minus
        if div and not yes('each_is_num') and not yes('b_price'):return divide
        return product
    if yes('q_total'):
        if a['n']>=3 and not partial and not yes('b_loss'):return functools.reduce(lambda x,y:('+',x,y),range(a['n']))
        return plus
    if yes('b_aggregate','b_current','q_final') or yes('b_loss') and not yes('same_verb'):return minus
    if yes('b_gain','extra') and not yes('q_event'):return plus
    if yes('q_event') and yes('b_unknown','q_startpos','b_end'):return minus
    if yes('b_price') and not match:return divide if div and yes('q_oneitem','q_rate') else product
    return plus
def execute(tree,f,trace=None):
    while 'if' in tree:
        cond=tree['if'];hit=cond in f
        if trace is not None:trace.append([cond,hit])
        tree=tree['yes' if hit else 'no']
    return tree
@functools.lru_cache(None)
def rules():
    return json.loads((Path(__file__).resolve().parent/'equations.json').read_text())
def result(a,mode='compiled'):
    if not a:return
    t=str(a['n']);trace=[]
    if t in ('2','3') and mode!='hand':
        node=execute(rules()[t],a['features'],trace);expr=node['expr']
        if mode=='guarded' and node['ok']*4<3*node['n'] and a['n']==2:expr=structural(a)
    else:expr=structural(a)
    v=value(expr,a['v'])
    if v is None:return
    formula=show(expr,[chr(65+i) for i in range(a['n'])]);answer=checknum(v)
    return dict(answer=answer,engine='arithmetic',expression=expr,formula=formula,kind='amount',
        steps=[', '.join(f'{chr(65+i)} = {checknum(x)}' for i,x in enumerate(a['v'])),formula+' = '+answer],path=trace)
def solve(text,mode='compiled'):
    a=analyze(text)
    if a and a['n'] in (2,3):return result(a,mode)
