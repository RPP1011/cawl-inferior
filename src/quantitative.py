"""Numeric multiple-choice reasoning with hand-written units and constraints.

Questions are converted to quantities. Cues license candidate formula families,
which vote only when an answer option is reachable within rounding tolerance.
An exact constraint or unit calculation outranks a generic reachable value.
No benchmark IDs, learned weights, answer files or executable input.
"""
from __future__ import annotations

import ast
import itertools
import math
import operator
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass


def match(pattern, q):
    return re.search(pattern, q, re.I)


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
WORD = {v: i for i,v in enumerate(ONES)}
WORD.update({v: 10*i for i,v in enumerate('zero ten twenty thirty forty fifty sixty seventy eighty ninety'.split())})
WORD.update({'twice':2,'double':2,'doubles':2,'doubled':2,'thrice':3,'triple':3,'tripled':3,'dozen':12,'half':.5,'quarter':.25})
N = r'(?:\d+(?:\.\d+)?|\.\d+)'
VALUED = rf'(?:\d+\s+\d+\s*/\s*\d+|{N}\s*/\s*{N}|{N})'
UP = (r'(?:km\s*/\s*(?:hr?s?|hours?)|k(?:ilo)?m(?:eters?|etres?)?\s+per\s+(?:hr|hour)|kmph|kph|'
      r'm(?:iles?)?\s+per\s+hour|mph|m\s*/\s*(?:sec|s)|m(?:eters?|etres?)\s+per\s+sec(?:ond)?|'
      r'seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|yrs?|'
      r'kg|kilograms?|gms?|grams?|lbs?|miles?|kilometers?|kilometres?|km|meters?|metres?|cm|centimeters?|centimetres?|mm|m|feet|ft|inch(?:es)?|inches|'
      r'litres?|liters?|ml|paisa|paise|cent[s]?|percent(?:age)?|p\.?c\.?p\.?a\.?|%|°)')
UNITS = re.compile(r'^\s*('+UP+r')(?![a-z])',re.I)
WORDNUM = '|'.join(sorted(WORD,key=len,reverse=True))
FINDNUM = re.compile(rf'(?<![\w.])(-?{VALUED}|(?:{WORDNUM})(?!\w))',re.I)
FRACTIONS = str.maketrans({'−':'-','–':'-','×':'*','÷':'/', '⁄':'/', '％':'%', '：':':','²':'^2','³':'^3','√':'sqrt','½':' 1/2','¼':' 1/4','¾':' 3/4', 'π':'pi'})
TIME = {'second':1/3600,'minute':1/60,'hour':1,'day':24,'week':24*7,'month':24*365/12,'year':24*365}
DIST = {'mm':.001,'cm':.01,'m':1,'km':1000,'mile':1609.344,'ft':.3048,'inch':.0254}
SPEED = {'kmph':1,'mps':3.6,'mph':1.609344}
MASS = {'kg':1,'g':.001,'lb':.45359237}
VOL = {'l':1,'ml':.001}
SCALE = {**TIME,**DIST,**SPEED,**MASS,**VOL,'cent':.01,'paisa':.01,'percent':1,'':1}
UPWARD = r'increas|more|gain|profit|raise|grew|rose|greater|larger|apprecia'
DOWNWARD = r'decreas|less|lose|lost|loss|discount|fall|reduc|declin|deprecia|lower|cheaper|diminish|smaller'


def normalize(s):
    t = s.lower().translate(FRACTIONS)
    t = re.sub(r'(?<=\d),(?=\d{3}(?:\D|$))', '', t)
    t = re.sub(r'(?<=\d),(?=\d\d,\d{3}\b)', '', t)
    t = re.sub(r'\b(?:rs|inr|usd|rupees?)\.?\s*', ' ',t)
    t = re.sub(r'[$₹£€]', ' ',t)
    t = re.sub(r'\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[ -](one|two|three|four|five|six|seven|eight|nine)\b', lambda m:str(WORD[m[1]]+WORD[m[2]]),t)
    t = re.sub(r'\b(?:one|a)\s+(half|quarter|dozen)\b',r'\1',t)
    t = re.sub(r'\bper\s+cent\b','percent',t)
    t = re.sub(r'\bkms\b', 'km',t)
    t = re.sub(r'\b(?:a|one) third\b','1/3',t)
    t = re.sub(r'\b(?:a|one) fourth\b','1/4',t)
    return re.sub(r'[ \t]+',' ',t).strip()


def unit(raw):
    w=raw.strip().lower().rstrip('.')
    if not w:
        return ''
    if w.startswith(('percent','%','p.c','pcp')):
        return 'percent'
    if w.startswith('k') and any(x in w for x in ('/','per','ph')):
        return 'kmph'
    if w.startswith('m') and ('/' in w or 'per' in w or 'mph' in w):
        return 'mps' if 's' in w and ('sec' in w or '/' in w) else 'mph'
    for key, names in [
        ('minute',('min',)), ('second',('sec',)), ('hour',('hr','hour')), ('year',('yr','year')),
        ('day',('day',)), ('month',('month',)), ('week',('week',)), ('kg',('kg','kilogram')),
        ('km',('km','kilometer','kilometre')), ('cm',('cm','centim')), ('m',('metre','meter')),
        ('mile',('mile',)), ('inch',('inch',)), ('ft',('feet','ft')), ('g',('gm','gram')),
        ('lb',('lb',)), ('l',('litre','liter')), ('cent',('cent',)), ('paisa',('pais',))]:
        if w.startswith(names):
            return key
    return w if w in SCALE else ''


def parse_num(s):
    s=s.strip()
    if s in WORD:
        return float(WORD[s])
    if '/' in s:
        a,b=s.split('/')
        if ' ' in a.strip():
            n,k=a.split()
            return float(n)+math.copysign(1,float(n))*float(k)/float(b)
        return float(a)/float(b)
    return float(s)


def bounded(n):
    if isinstance(n,complex) or abs(n)>1e60 or not math.isfinite(n):
        raise ValueError
    return n


def arithmetic(s, values=None):
    """Walk a small arithmetic AST. Never evaluate submitted Python source."""
    values=values or {}
    s=s.strip(' ?;\n\t').replace('^','**')
    if len(s)>240 or not s or '//' in s or '___' in s:
        return None
    s = re.sub(r'(?<=[\d)])\s*[xX]\s*(?=[\d(])','*',s)
    s = re.sub(r'\bsqrt\s*(\d+(?:\.\d+)?)',r'sqrt(\1)',s)
    s = re.sub(r'(\d+(?:\.\d+)?)\s*%',r'(\1/100)',s)
    s = re.sub(r'(?<=\d)\s*(?=pi\b|sqrt|\(|[a-z]\b)','*',s)
    s = re.sub(r'(?<=\))\s*(?=[(a-z0-9])','*',s)
    if not re.fullmatch(r'[\s0-9a-z.+*/()!-]+',s):
        return None
    s=re.sub(r'(\d{1,3})!',r'fact(\1)',s)
    def visit(n):
        if isinstance(n,ast.Constant) and type(n.value) in (float,int):
            return bounded(float(n.value))
        if isinstance(n,ast.Name):
            if n.id=='pi':
                return math.pi
            if n.id in values:
                return bounded(values[n.id])
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            return -visit(n.operand) if isinstance(n.op,ast.USub) else visit(n.operand)
        if isinstance(n,ast.BinOp):
            a,b=visit(n.left),visit(n.right)
            if isinstance(n.op,ast.Pow):
                if abs(b)>100 or (a<0 and b!=int(b)):
                    raise ValueError
                return bounded(a**b)
            f={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}.get(type(n.op))
            if f:
                return bounded(f(a,b))
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and len(n.args)==1 and not n.keywords:
            x=visit(n.args[0])
            if n.func.id=='sqrt':
                return math.sqrt(x)
            if n.func.id=='fact' and 0<=x<=45 and int(x)==x:
                return math.factorial(int(x))
        raise ValueError
    try:
        return visit(ast.parse(s, mode='eval').body)
    except (OverflowError,ValueError,SyntaxError,ArithmeticError,RecursionError,TypeError):
        return None


@dataclass(frozen=True)
class Quantity:
    x:float
    u:str
    start:int
    end:int
    raw:str


def quantities(q):
    out=[]
    last=-1
    for m in FINDNUM.finditer(q):
        if m.start()<last:
            continue
        token=m[0]
        if len(token)>32:
            continue
        if token.startswith('-') and m.start() and q[m.start()-1].isdigit():
            token=token[1:]
        tail=q[m.end():]
        if token.isalpha() and token in ('one','two','three','four') and re.match(r'\s+(?:of the|of them|of these|another|such|different|same|consecutive|times as|number(?:s)?\b)',tail):
            continue
        if token.isalpha() and token in ('half','quarter') and re.match(r'[- ](?:yearly|annually)',tail):
            continue
        if token.isalpha() and re.match(r'\s+(?:more|less|other|side)\b',tail) and token=='one':
            continue
        if m.start()>0 and q[m.start()-1] in '^' or re.match(r'(?:st|nd|rd|th)\b',tail):
            continue
        try:
            x=parse_num(token)
        except (ValueError,ZeroDivisionError):
            continue
        if not math.isfinite(x) or abs(x)>1e16:
            continue
        scale=re.match(r'\s+(hundred|thousand|million|billion|lakh|crore)\b',tail)
        end=m.end()
        if scale:
            x *= {'hundred':100,'thousand':1000,'million':1e6,'billion':1e9,'lakh':1e5,'crore':1e7}[scale[1]]
            end+=scale.end()
        up=UNITS.match(q[end:])
        u=unit(up[1]) if up else ''
        end+=up.end() if up else 0
        out.append(Quantity(x,u,m.start(),end,token))
        last=end
    return out


def option(s):
    s=normalize(s)
    s=re.sub(r'^[a-e]\s*[).:]\s*','',s)
    if not s or re.search(r'\b(?:none|cannot|either|between|greater than|less than|insufficient|not enough|more than|all of)\b',s):
        return None,''
    loss=bool(match(r'\bloss\b',s))
    s=re.sub(r'\b(?:loss|gain|profit|decrease|increase|approximately|about|only|exactly)\b','',s).strip(' :=-' if loss else ' :=').rstrip('.')
    r=re.fullmatch(rf'({N})\s*:\s*({N})',s)
    if r:
        return (float(r[1])/float(r[2]),'ratio') if float(r[2]) else (None,'')
    if match(r'^(?:\d[\d ,]+|\d+)\s*(?:am|pm|a\.m\.?|p\.m\.?)$',s):
        return float(re.match(N,s)[0]),'hour'
    if s.isalpha() and s in WORD:
        return WORD[s],''
    parts=quantities(s)
    if len(parts)==2 and all(p.u in TIME for p in parts):
        return sum(p.x*TIME[p.u] for p in parts),'hour'
    if not re.search(r'\d|pi',s):
        return None,''
    s=re.sub(r'(?<=\d)\s+(?=\d+\s*/)','+',s)
    u=''
    m=match(r'(?<=[0-9)])\s*('+UP+r')\b(?:\s*(?:square|sq|cubed|each))?\.?$',s)
    if m:
        u=unit(m[1])
        s=s[:m.start()].strip()
    if s.endswith('%') or s.endswith('°'):
        u='percent' if s.endswith('%') else ''
        s=s[:-1].strip()
    s=re.sub(r'\s*(?:sq\.?|square|cubic)\s*[a-z.]+(?:\^?[23])?$','',s)
    s=re.sub(r'(?<=\d)\s*(?:cm|mm|m|ft|in)\^?[23]$','',s)
    s=re.sub(r'(?<=\d)\s+[a-z]{2,14}\.?$','',s)
    x=arithmetic(s)
    return (-abs(x) if x is not None and loss else x),u


def feasible(x):
    return type(x) in (float,int) and math.isfinite(x) and abs(x)<1e30


def safe_div(a,b):
    return a/b if b else float('nan')


def integer(x):
    return abs(x-round(x))<1e-7


class Ballot:
    def __init__(self,q,options,parsed):
        self.q=q
        self.ops=options
        self.values=[x for x,u in parsed]
        self.units=[u for x,u in parsed]
        common=Counter(u for u in self.units if u)
        self.out=max(sorted(common), key=common.get, default='')
        self.ok=[i for i,x in enumerate(self.values) if x is not None]
        self.int_answers=all(integer(self.values[i]) for i in self.ok)
        self.approx=bool(match('approximately|nearest|closest|approx|about how',q))
        self.data=quantities(q)
        self.n=[v.x for v in self.data if v.u!='percent']
        self.plain=[v.x for v in self.data if v.u!='percent' and not v.raw.isalpha()]
        self.rates=[v.x/100 for v in self.data if v.u=='percent']
        self.groups=defaultdict(dict)

    def emit(self, group, value, weight=3, *, tolerance=0, absolute=False):
        if not feasible(value) or abs(value)>1e29:
            return
        x=abs(value) if absolute else value
        ds=[(abs(self.values[i]-x),i) for i in self.ok]
        d=min(t[0] for t in ds)
        eps=1e-7*max(1,abs(x))
        if d>eps:
            if not tolerance and weight<1.5 and not self.approx:
                return
            limit=max(tolerance, .005 if weight>=2 else .0001, .07 if self.approx else 0.)
            rounding=.501 if self.int_answers and weight>=2 and abs(x)>2 else 0.
            if d>max(rounding,abs(x)*limit):
                return
            weight*=.83 if weight>=2 else .55
        for difference,i in ds:
            if difference<=d+eps:
                self.groups[group][i]=max(weight,self.groups[group].get(i,0))

    def check(self, group, predicate, weight=4):
        wins=[]
        for i in self.ok:
            try:
                if predicate(self.values[i]):
                    wins.append(i)
            except (ArithmeticError,ValueError,OverflowError,TypeError):
                pass
        if wins and len(wins)<len(self.ok):
            for i in wins:
                self.groups[group][i]=max(self.groups[group].get(i,0),weight)

    def votes(self):
        signals=[[] for _ in self.ops]
        for name,ballots in self.groups.items():
            if not ballots:
                continue
            top=max(ballots.values())
            close=sum(v>=.92*top for v in ballots.values())
            if len(ballots)>=len(self.ok) and min(ballots.values())>.89*top:
                continue
            for i,w in ballots.items():
                signals[i].append(w/(close**.48))
        scores=[]
        for votes in signals:
            votes.sort(reverse=True)
            scores.append(sum(x*f for x,f in zip(votes,(1,.22,.10,.05))))
        if max(scores)<.16 or max(scores)-min(scores)<1e-9:
            return None
        return scores

    def emit_unit(self,group,value,u,weight):
        v=value*SCALE[u]/SCALE[self.out] if u in SCALE and self.out and self.out in SCALE else value
        self.emit(group,v,weight)

    def alone(self):
        q=self.q
        core=re.sub(r'^(?:please\s+)?(?:what is|evaluate|find|calculate|compute|simplify|solve|what will be|the value of)\s*(?:the value of|the following|expression)?\s*[:=]?\s*','',q)
        core=re.sub(r'(?:=|is|equals?|value|\.|\?)\s*[?._]*$','',core).strip()
        expr=arithmetic(core)
        if expr is not None:
            self.emit('arithmetic',expr,5)
        fixed={}
        for key,v in re.findall(r'\b([a-z])\s*=\s*(-?\d+(?:\.\d+)?)\b',q):
            fixed[key]=float(v)
        if fixed:
            wanted=match(r'(?:value of|evaluate|find|calculate|what is)\s*([a-z0-9()+*/^ .-]+?)(?:\?|$|\s+if\b)',q)
            if wanted:
                self.emit('substitute',arithmetic(wanted[1],fixed),5)
        for m in re.finditer(r'(?<![a-z0-9])((?:\d*\.?\d+|[a-z]|[+*/^()-])(?:[+*/^0-9()a-z.\- ]{0,80}))\s*=\s*([0-9a-z.+*/^() -]{1,70})',q):
            a,b=m.groups()
            a=re.split(r'\b(?:if|given|solve|that|equation|when|where|and|for)\s+',a)[-1].strip()
            b=re.split(r'\s+(?:what|if|then|and|find|where|when|is|calculate)\b',b)[0].strip()
            symbols=(set(re.findall('[a-z]',a+b))-set(fixed))
            if len(symbols)!=1:
                continue
            symbol=next(iter(symbols))
            def valid(v):
                env={**fixed,symbol:v}
                x,y=arithmetic(a,env),arithmetic(b,env)
                return x is not None and y is not None and math.isclose(x,y,rel_tol=1e-7,abs_tol=1e-7)
            self.check('substitute',valid,4.5)
        parts=re.findall(r'(?<!\w)[-+]?\d+(?:\.\d+)?',q)
        if not self.n and match(r'fraction|following.*(?:largest|smallest|greatest|least)|which.*(?:maximum|minimum)',q) and match(r'largest|smallest|greatest|least|maximum|minimum',q):
            if not self.n and not match('integer|divis|multiple|number of|prime|factor',q):
                self.emit('extreme',(max if match('largest|greatest|maximum',q) else min)(self.values[i] for i in self.ok),3.5)

    def financial(self):
        q=self.q; n=self.n; rates=self.rates; emit=self.emit
        percent=bool(match(r'%|per\s*cent|percentage|percent|p\.?c\.?p\.?a',q)) or self.out=='percent'
        money=bool(match(r'price|profit|sale|discount|loss|gain|sold|sell|cost|tax|buy|bought|investment',q))
        tail=q[max(q.rfind('? ',0,-1),q.rfind('. ',0,-1),int(.50*len(q))):]
        if percent and not rates and len(n)>=2:
            nums=sorted((x for x in n if x>0),reverse=True)
            if len(nums)>=2:
                big,small=nums[:2]
                direction=bool(match(DOWNWARD,q))
                target_pct=bool(match(r'percent|%',tail)) or self.out=='percent'
                if match(UPWARD+'|'+DOWNWARD+'|change|difference|variation|improv',q):
                    emit('percent-change',(big-small)/(big if direction else small)*100,3.3 if len(nums)==2 else 1.6)
                    emit('percent-change',(big-small)/(small if direction else big)*100,1.25)
                emit('share',100*small/big,2.8 if len(nums)==2 and target_pct else 1.2)
                emit('share',100*big/small,1.2)
                if match('winning|winner|largest|highest|majority|maximum',q):
                    emit('part-total',100*big/sum(nums),3.8)
                for x in nums[:7]:
                    emit('part-total',100*x/sum(nums),1.15)
                if match(r'from\s+'+N+r'\s+to\s+'+N,q):
                    m=match(r'from\s+('+N+r')\s+to\s+('+N+r')',q)
                    a,b=map(float,m.groups())
                    emit('from-to',safe_div(abs(b-a)*100,a),4)
        if match(r'interest|p\.?a\.?|compound(?:ed)?\s*(?:annual|quarterly)|annual rate|invest',q):
            spans=[v.x*TIME[v.u]/TIME['year'] for v in self.data if v.u in TIME]
            principal=[v.x for v in self.data if v.u not in TIME and v.u!='percent' and v.x>0]
            if principal and len(principal)<=6:
                base=max(principal)
                numperiods=4 if match(r'quarterly|quarterly|every\s+3 months',q) else 2 if match(r'half[- ]yearly|semi[- ]annual',q) else 12 if 'monthly' in q else 1
                per=match(r'every\s+(\d+)\s+months?',q)
                if per and int(per[1]):
                    numperiods=12/int(per[1])
                years=spans[0] if spans else 1
                compound=match(r'compound|quarterly|monthly|half[- ]yearly|reckoned',q)
                if 0<years<200 and rates and 0<rates[0]<10:
                    rate=rates[0]
                    simple=years*rate
                    advanced=(1+rate/numperiods)**(years*numperiods)-1
                    factor=advanced if compound else simple
                    asks_interest=match(r'how much interest|find (?:the )?(?:simple|compound)?\s*interest|interest (?:earned|received|accrued|on)|what (?:is|will be) the (?:simple |compound )?interest',q)
                    emit('interest',base*(1+factor),3.1 if asks_interest else 4)
                    emit('interest',base*factor,4.1 if asks_interest else 2.8)
                    emit('interest',base/(1+factor),3.7 if match('principal|sum (?:invested|deposited)|what sum',tail) else 1.1)
                    if match('difference|excess',q):
                        emit('difference',base*(advanced-simple),4.5)
                    if match('time|how (?:many|long)|years?',tail) and len(principal)>1:
                        smaller=min(principal)
                        emit('time',safe_div(base-smaller,smaller*rate),2.9)
                if len(principal)>=2 and years:
                    smaller=min(principal)
                    emit('interest-rate',smaller/base/years*100,3.9)
                    emit('interest-rate',(base/smaller-1)/years*100,3.1)
                    if compound and 0<years<=100 and base/smaller<1e5:
                        emit('interest-rate',((base/smaller)**(1/years)-1)*100,4.)
        if rates:
            basevals=[v.x*(.01 if v.u in ('cent','paisa') else 1.) for v in self.data if v.u!='percent' and v.x>0]
            if len(rates)==1:
                r=rates[0]
                sign=-1 if match(DOWNWARD,q) else 1
                if 0<r<50:
                    for x in basevals[:7]:
                        direct=3.7 if match(r'what is .*% of|(?:percent|%)\s*(?:of|times)\s*\d+|tax amount|commission|discount amount',q) else 2.2
                        reverse=3.7 if match(r'of (?:what|which|a number)|original (?:price|value|number)|total number|is (?:equal to )?\d+% of',q) else 1.75
                        emit('percent',x*r,direct)
                        emit('percent',x/r,reverse)
                        if match(UPWARD+'|'+DOWNWARD+'|change|remain|price|tax|interest|balance',q):
                            asks_base=match(r'cost price|original|before|initial|previous|paid for|purchase price',tail)
                            emit('adjust',x*(1+sign*r),2.2 if asks_base else 3.3)
                            emit('adjust',safe_div(x,1+sign*r),3.7 if asks_base else 2.3)
                            emit('adjust',x*(1-sign*r),1.1)
                            emit('adjust',safe_div(x,1-sign*r),1.0)
                    if match('more|less|increas|decreas|change|compensate|remain|constant|same',q):
                        emit('counter-rate',safe_div(100*r,1+sign*r),3.2,absolute=True)
                        emit('counter-rate',safe_div(100*r,1-sign*r),1.6,absolute=True)
                    if match('election|vote|candidate|defeat|won|lose',q) and basevals:
                        x=max(basevals)
                        for z in (r, abs(2*r-1)):
                            emit('vote',safe_div(2*x*z,1-z),2.8)
                            emit('vote',safe_div(x,z),2.3)
                    if len(basevals)==2 and 'tax' in q:
                        x,y=sorted(basevals)
                        emit('tax',y-x-x/r,3.6)
            if len(rates)>=2:
                a,b=rates[:2]
                signs=[]
                for v in (v for v in self.data if v.u=='percent'):
                    prior=q[max(0,v.start-45):v.start]
                    up=list(re.finditer(UPWARD,prior)); down=list(re.finditer(DOWNWARD,prior))
                    signs.append(-1 if down and (not up or down[-1].start()>up[-1].start()) else 1)
                p=(1+signs[0]*a)*(1+signs[1]*b)
                emit('combined',abs(p-1)*100,3.2)
                for aa,bb in itertools.product((1,-1),repeat=2):
                    emit('combined',abs((1+aa*a)*(1+bb*b)-1)*100,1.6)
                if basevals:
                    x=max(basevals)
                    emit('combined-money',x*p,2.4)
                    emit('combined-money',x*abs(a-b),3.8 if match('difference|change|decreased from|reduced from',q) else 1.9)
                    if money:
                        m=match(r'(\d+(?:\.\d+)?)\s*%\s*discount',q)
                        discount=float(m[1])/100 if m else a
                        profit=b if discount==a else a
                        emit('cost',safe_div(x*(1-discount),1+profit),4 if 'discount' in q and 'profit' in q else 2)
                        emit('cost',safe_div(x*(1+profit),1-discount),2.5)
        if money or match(r'c\.?\s*p\.?|s\.?\s*p\.?',q):
            if len(self.plain)==2 and min(self.plain)>0:
                a,b=self.plain
                if match(r'cost price|c\.?p\.?',q) and match(r'selling price|s\.?p\.?',q) and 'equal' in q:
                    v=(a/b-1)*100
                    emit('same product',v,4.1)
                    emit('same product',abs(v),3.4)
                if 'profit' in q or 'loss' in q or 'gain' in q:
                    emit('margin',abs(b-a)/a*100,3.4)
                    emit('margin',abs(b-a),2.6)

    def motion(self):
        q=self.q; emit=self.emit
        train=bool(match('train|platform|bridge|pole|railway|crosses|crossing',q))
        distances=[v for v in self.data if v.u in DIST]
        times=[v for v in self.data if v.u in TIME]
        speeds=[v for v in self.data if v.u in SPEED]
        meters=[d.x*DIST[d.u] for d in distances]
        hours=[t.x*TIME[t.u] for t in times]
        kmh=[v.x*SPEED[v.u] for v in speeds]
        if match('average speed|average velocity|average rate',q):
            if len(kmh)>=2 and all(kmh):
                emit('average velocity',len(kmh)/sum(1/v for v in kmh),3.3)
                emit('average velocity',sum(kmh)/len(kmh),2.)
                if len(kmh)==len(meters):
                    avg=safe_div(sum(meters),sum(d/v for d,v in zip(meters,kmh)))
                    self.emit_unit('weighted velocity',avg,'kmph',4.3)
                    emit('weighted velocity',safe_div(avg,SPEED[speeds[0].u]),4.2)
                if len(hours)==len(kmh):
                    self.emit_unit('weighted velocity',safe_div(sum(h*v for h,v in zip(hours,kmh)),sum(hours)),'kmph',4.2)
            if len(meters)>=1 and hours:
                self.emit_unit('average velocity',safe_div(sum(meters)/1000,sum(hours)),'kmph',3.5)
        if len(kmh)>=2:
            fast,slow=sorted(kmh,reverse=True)[:2]
            opposite=match('opposite|towards? (?:each|one)|meet|head.on',q)
            relative=fast+slow if opposite else fast-slow
            if match('stationary|still water|boat|stream|current|downstream|upstream',q):
                for value,cue in [((fast+slow)/2,r'still water|boat speed'),((fast-slow)/2,r'current|stream speed'),(fast+slow,r'downstream'),(fast-slow,r'upstream')]:
                    self.emit_unit('water velocity',value,'kmph',3.2 if match(cue,q[-75:]) else 1.7)
            if match('stoppage|halts?|stops?|rest',q):
                emit('stop fraction',safe_div(60*(fast-slow),fast),4)
            if meters:
                d=sum(meters)/1000
                t=safe_div(d,relative)
                if train and any(v.u in ('m','ft') for v in distances):
                    emit('passing',t*3600,4.25)
                self.emit_unit('relative time',t,'hour',3.8)
                for speed in kmh[:2]:
                    emit('meet distance',speed*t,2.65)
                if hours and opposite:
                    late=hours[0]
                    rest=safe_div(d-late*kmh[0],kmh[0]+kmh[1])
                    self.emit_unit('late time',rest,'hour',3.5)
                    emit('late distance',abs(kmh[0]*(rest+late)-kmh[1]*rest),3.9)
                    emit('late distance',kmh[0]*(rest+late),2.6)
                    emit('late distance',kmh[1]*rest,2.6)
        if len(kmh)==1 and meters:
            v=kmh[0]
            for d in {sum(meters),max(meters),min(meters)}:
                t=safe_div(d/1000,v)
                if train and d<5000:
                    emit('pass seconds',3600*t,4 if d==sum(meters) else 2.4)
                self.emit_unit('duration',t,'hour',3)
                emit('duration',60*t,2 if match('minute',q) else .8)
        if train and len(meters)==1 and len(hours)==2 and min(hours)>0 and 'platform' in q:
            emit('platform length',meters[0]*(max(hours)/min(hours)-1),4.3)
        if len(kmh)==1 and hours:
            d=kmh[0]*hours[0]*1000
            if train:
                emit('length',d,3.5)
                if meters:
                    emit('length',abs(d-meters[0]),3.8)
            if self.out in DIST:
                self.emit_unit('distance',d,'m',2.6)
            else:
                emit('distance',d/1000,3)
        if meters and hours and match('speed|velocity|rate|train|average|walk|travel|drive|distance|running|run |ride|return|boat',q):
            for d in {sum(meters),max(meters),min(meters)}:
                for h in {sum(hours),min(hours),max(hours)}:
                    speed=safe_div(d/1000,h)
                    self.emit_unit('velocity',speed,'kmph',3.5)
                    emit('velocity',speed/3.6,2.3)
                    if train and match('each|same|equal',q):
                        emit('equal speeds',speed,3.9)
            if len(hours)>=2 and match('doubles?|twice|half',q):
                self.emit_unit('time shift',safe_div(meters[0]/1000,2*sum(hours[:2])),'kmph',4)
            if len(hours)>=2 and match('stream|boat|upstream|downstream|water',q):
                a,b=[safe_div(meters[0]/1000,h) for h in hours[:2]]
                self.emit_unit('boat',abs(a-b)/2,'kmph',3.5)
                self.emit_unit('boat',(a+b)/2,'kmph',3.5)
        if len(times)==1 and self.out in TIME:
            self.emit_unit('convert time',times[0].x,times[0].u,3.5)
        if len(distances)==1 and self.out in DIST and len(self.data)==1:
            self.emit_unit('convert length',distances[0].x,distances[0].u,4)
        if len(hours)>1 and 'day' in q and ('percent' in q or '%' in q):
            emit('day share',100*sum(hours)/24,4)

    def rates_and_means(self):
        q=self.q; emit=self.emit
        times=[v.x*TIME[v.u] for v in self.data if v.u in TIME]
        n=self.plain or self.n
        if match(r'\b(?:work|finish|task|complete|hours?|days?|pipes?|taps?|leak|tank|cistern|fill|drain|together|alone|individually)\b',q) and len(times)>=2 and all(times):
            out=self.out if self.out in TIME else next(v.u for v in self.data if v.u in TIME)
            t=[v/TIME[out] for v in times]
            combined=safe_div(1,sum(1/v for v in t))
            emit('work',combined,3.6 if match('together|both|all|simultaneously|combined',q) else 2.1)
            x,y=t[:2]
            emit('remove worker',abs(safe_div(x*y,x-y)),3.7 if match('alone|empty|leak|drain|outlet',q) else 2.1)
            if len(t)==3:
                emit('work',combined*2,3 if match(' and .* and .* and ',q) else 2)
                for a,b,c in itertools.permutations(t):
                    emit('net work',safe_div(1,1/a+1/b-1/c),2.9 if match('empty|drain|leak',q) else 1.75)
                    emit('remaining work',a*(1-c/b),2.45)
                    emit('remaining work',a*(1-c*(1/a+1/b)),2.6)
        if match(r'\b(?:men|women|workers?|soldiers?|persons?|pumps?|machines?|laborers?|labourers?|provisions?|food)\b',q):
            if len(n)==3:
                a,b,c=n
                emit('worker days',safe_div(a*b,c),3.5)
                emit('worker days',safe_div(a*c,b),2.75)
                emit('worker days',safe_div(b*c,a),2.4)
            if len(n)>=4 and n[3]:
                a,b,c,d=n[:4]
                emit('food',a-safe_div(a*(b-c),d),3.8)
                emit('food',safe_div(a*(b-c),d),3.2)
                emit('food',safe_div(a*(b-c),a+d),2.6)
        if match(r'\b(?:average|mean|median|arithmetic|mixture|ratio|mix|alligation|weighted|age)\b',q):
            if n:
                if 'median' in q:
                    emit('median',statistics.median(n),3.9)
                emit('average',sum(n)/len(n),3.0)
                if len(n)>2:
                    emit('average',sum(n[1:])/(len(n)-1),1.7)
                if len(n)==2:
                    a,b=n
                    emit('total average',a*b,2.35)
                    if b:
                        emit('ratio',a/b,3.7 if self.out=='ratio' else 1.8)
                if len(n)>=3:
                    a,b,c=n[:3]
                    for size,old,new in itertools.permutations((a,b,c)):
                        emit('new person',(size+1)*new-size*old,3 if match('join|add|includ|new|another',q) else 1.55)
                        emit('remove person',size*old-(size-1)*new,3 if match('left|leave|without|exclud|remov',q) else 1.5)
                        emit('shift',abs(new-old)*size,2.0)
                        emit('inverse shift',abs(safe_div(new-old,size)),2.0)
                        emit('average added',safe_div(size*old+new,size+1),2.)
                        emit('average removed',safe_div(size*old-new,size-1),2.)
                    if self.out=='ratio' or 'ratio' in q:
                        for avg,x,y in ((a,b,c),(c,a,b),(b,a,c)):
                            if min(x,y)<avg<max(x,y):
                                emit('alligation',safe_div(avg-y,x-avg),4.)
                    if len(n)>=4:
                        a,b,c,d=n[:4]
                        emit('weighted average',safe_div(a*b+c*d,a+c),3.6)
                        emit('weighted average',safe_div(a*b+c*d,b+d),2.8)
                        emit('weighted average',safe_div(a*c+b*d,a+b),2.9)
                        if n[0] and len(n)>=4:
                            emit('missing',n[0]*n[1]-sum(n[2:]),2.5)
                            emit('missing',n[0]*n[-1]-sum(n[1:-1]),2.6)
        if self.out=='ratio' and len(n)>=2:
            emit('ratio',safe_div(n[0],n[1]),2.7)
            emit('ratio',safe_div(n[1],n[0]),1.3)
            if len(n)>=4:
                emit('ratio',safe_div(n[0]*n[1],n[2]*n[3]),3.2)
                emit('ratio',safe_div(n[0]*n[2],n[1]*n[3]),3.)
        ratios=match(r'(\d+)\s*:\s*(\d+)(?:\s*:\s*(\d+))?',q)
        if ratios:
            terms=[int(x) for x in ratios.groups() if x]
            extra=[v.x for v in self.data if v.start<ratios.start() or v.start>=ratios.end()]
            for x in extra[:4]:
                total=sum(terms)
                diff=max(terms)-min(terms)
                for i,t in enumerate(terms):
                    for denom in (total,diff):
                        if denom:
                            emit('ratio parts',x*t/denom,3.35 if denom==total else 2.5)
                            emit('ratio sum',x*total/denom,2.1)
                    emit('ratio total',safe_div(x*total,t),2.6)
                    emit('ratio product',safe_div(x*terms[-1-i],t),2.5)

    def shape(self):
        q=self.q; emit=self.emit
        n=[x for x in self.plain if x>0]
        if not n or not match('area|square|volume|length|perimet|surface|height|width|radius|diameter|circumference|circle|triangle|rectangle|polygon|diagonal|cylinder|sphere|cone|angle|distance|cube|trapez|side',q):
            return
        target=q[-90:]
        area=bool(match('area|surface',target))
        vol='volume' in target
        perimeter=bool(match('perimet|circumference',target))
        a=n[0]
        if 'square' in q:
            emit('square',a*a,3.9 if area else 2)
            emit('square',4*a,3.5 if perimeter else 1.7)
            emit('square',a/4,2.7)
            emit('square',math.sqrt(a),3.1)
            emit('square',math.sqrt(a)*4,3 if perimeter else 1.7)
            emit('square',a*math.sqrt(2),3 if 'diagonal' in q else 1.5)
            emit('square',a*a/2,2.65)
            emit('square',a*a/16,3.3 if 'perimet' in q else 1.7)
        if 'cube' in q:
            emit('cube',a**3,3.8 if vol else 2.2)
            emit('cube',6*a*a,3.6 if area else 2.2)
            emit('cube',a**(1/3),2.8)
            emit('cube',a*math.sqrt(3),3.25)
        if match('circle|circular|diameter|radius|sphere|cylinder|cone|circumference|wheel',q):
            for pi in (math.pi,22/7,3.14):
                req=match(r'(?:radius|diameter) (?:of |is |of the [a-z]+ is )?(\d+(?:\.\d+)?)',q)
                r=float(req[1]) if req else a
                if 'diameter' in q:
                    r/=2
                emit('circle',pi*r*r,3.5 if area else 2.3,tolerance=.01)
                emit('circle',2*pi*r,3.5 if perimeter else 2.3,tolerance=.01)
                emit('circle',math.sqrt(a/pi),2.45,tolerance=.01)
                emit('circle',a/(2*pi),2.7,tolerance=.01)
                emit('circle',a*a/(4*pi),2.5,tolerance=.01)
                emit('circle',2*math.sqrt(pi*a),2.5,tolerance=.01)
                if 'sphere' in q:
                    emit('sphere',4*pi*r*r,3.7,tolerance=.01)
                    emit('sphere',4*pi*r**3/3,3.7,tolerance=.01)
                    emit('sphere',2*pi*r**3/3,3.5,tolerance=.01)
                if len(n)>=2 and match('cylinder|cone',q):
                    h=n[1]
                    emit('solid',pi*r*r*h/(3 if 'cone' in q else 1),4.2,tolerance=.01)
                    emit('solid',2*pi*r*(r+h),3.7,tolerance=.01)
                    emit('solid',2*pi*r*h,3.5,tolerance=.01)
                    emit('solid',h/(pi*r*r),2.8,tolerance=.01)
        if len(n)>=2:
            a,b=n[:2]
            if match('rectangle|rectangular|length|width|breadth|field|perimeter|area|diagonal',q):
                emit('rectangle',a*b,3.5 if area else 2.25)
                emit('rectangle',2*(a+b),3.8 if perimeter else 2.25)
                emit('rectangle',max(a,b)/min(a,b),2.5)
                emit('rectangle',max(a,b)/2-min(a,b),2.6)
                emit('rectangle',math.hypot(a,b),3.7 if 'diagonal' in q else 1.7)
                if len(n)>=3:
                    c=n[2]
                    emit('volume',a*b*c,3.8 if vol else 1.45)
                    emit('surface',2*(a*b+b*c+a*c),3.9)
                    emit('path',abs((a-2*c)*(b-2*c)-a*b),3.1)
                    emit('path',abs((a+2*c)*(b+2*c)-a*b),3.1)
                    emit('area',a*b/c,2.4)
            if match('triangle|right.angle|hypotenuse|angle|diagonal|distance|pythag',q):
                emit('triangle',a*b/2,3.5)
                emit('pythagoras',math.hypot(a,b),3.8)
                emit('pythagoras',math.sqrt(abs(a*a-b*b)),3.6)
                emit('angle',180-a-b,3.3)
                emit('triangle',2*max(a,b)/min(a,b),2.9)
                if len(n)==3:
                    s=sum(n)/2
                    if s>=max(n):
                        emit('heron',math.sqrt(math.prod(s-x for x in n)*s),4.1)
                    emit('triangle perimeter',2*s,3.3)
        if match('rectangle|breadth|width|length',q) and 'perimet' in q:
            fac=next((v.x for v in self.data if v.raw in ('double','twice','triple','thrice')),None)
            if fac:
                side=max(n)/(2*(1+fac))
                emit('rect ratio',side*side*fac,4.2 if area else 2.8)
                emit('rect ratio',side,3.5)
                emit('rect ratio',side*fac,3.5)
        if match(r'equal distances?|equal intervals?|equally spaced|at each end|both ends',q) and len(n)>=2:
            emit('gaps',safe_div(n[1],n[0]-1),4)
            emit('gaps',safe_div(n[0],n[1]-1),3.4)
            emit('gaps',max(n)/min(n)+1,3.5)
        if match(r'polygon|interior angle',q):
            emit('polygon',180*(a-2),3.5)
            emit('polygon',180*(a-2)/a,3.5)
            emit('polygon',safe_div(360,180-a),3.4)
            emit('polygon',a*(a-3)/2,3.5)

    def combinatorics(self):
        q=self.q; emit=self.emit
        prob=match('probabilit|chance|likelihood|random|odds|likel[iy]',q)
        ways=match('how many ways|ways|combinations?|selections?|arrang|permut|distinct|committees?|can be formed|can be made',q)
        if not (prob or ways):
            return
        n=[int(v.x) for v in self.data if v.u!='percent' and integer(v.x) and 0<v.x<=800]
        if not n:
            return
        if prob:
            self.check('probability bounds',lambda x:0<=x<=(100 if self.out=='percent' else 1),1.4)
            for v in self.data:
                if 0<v.x<1:
                    p=v.x
                    emit('complement',1-p,2.4)
                    for k in n[:5]:
                        if k<=20:
                            emit('independent',1-(1-p)**k,3.6 if 'at least' in q else 2.45)
                            emit('independent',p**k,2.5)
                            emit('independent',p*(1-p)**(k-1),2.6)
                            emit('independent',k*p*(1-p)**(k-1),2.6)
            if 'dice' in q or 'die ' in q:
                for t in n:
                    if 2<=t<=12:
                        emit('dice',sum(i+j==t for i in range(1,7) for j in range(1,7))/36,3.8)
            if 'coin' in q or 'toss' in q:
                for tot in n[:4]:
                    if tot<=40:
                        for k in (n+[1,0])[:8]:
                            if k<=tot:
                                emit('coin',math.comb(tot,k)/2**tot,3.6 if k in n[1:] else 2.3)
                    if tot<=40:
                        emit('coin',1-2**(-tot),3.6 if 'at least' in q else 2.2)
            palette='red|black|white|blue|green|yellow|orange|pink|purple|brown|girls?|boys?|men|women|good|defective|bad|males?|females?'
            colors=[]
            for v in self.data:
                m=match(r'^\s*('+palette+r')\b',q[v.end:])
                if m and 0<v.x<=500 and integer(v.x):
                    colors.append((int(v.x),m[1].rstrip('s')))
            if len(colors)>=2:
                total=sum(x for x,_ in colors)
                count=2 if match('both|two|pair',q) else 1
                m=match(r'(\d+)\s*(?:balls?|marbles?|are|students?|persons?|picks?|objects?|people|items?)\s*(?:are|be|picked|drawn|chosen|taken|selected|random)',q)
                if m:
                    count=int(m[1])
                if 1<=count<=min(total,12):
                    final=q[max(q.rfind('? ',0,-2),q.rfind('. ',0,-2),len(q)//2):]
                    for x,color in colors:
                        w=4 if color in final else 2
                        p=math.comb(x,count)/math.comb(total,count)
                        iff=(x/total)**count if 'with replacement' in q and 'without replacement' not in q else p
                        emit('draw',iff,w)
                        emit('draw',1-math.comb(total-x,count)/math.comb(total,count),4.1 if 'at least' in final and color in final else 1.7)
                        emit('draw',x/total,2.1)
                    if count==2:
                        same=sum(x*(x-1) for x,_ in colors)/(total*(total-1))
                        emit('draw same',same,4.1 if 'same' in final else 2.)
                        emit('draw different',1-same,4.1 if 'different' in final else 1.9)
                        for (a,first),(b,second) in itertools.combinations(colors,2):
                            emit('one of each',2*a*b/(total*(total-1)),4 if first in final and second in final else 2.1)
            if 2<=len(n)<=6:
                for total in [sum(n),sum(n[:-1]),max(n)]:
                    for x in n:
                        if x<=total and total>0:
                            emit('fraction',x/total,1.3)
                            if total>1:
                                emit('fraction',x*(x-1)/(total*(total-1)),1.4)
                                emit('fraction',2*x*(total-x)/(total*(total-1)),1.3)
                    if total>0:
                        for x,y in itertools.combinations(n,2):
                            emit('fraction',x*y/total**2,1.1)
        if ways:
            for a,b in itertools.permutations(n[:6],2):
                if a>=b and a<=160 and b<=15:
                    emit('choose',math.comb(a,b),3.9 if match('select|choose|combination|committee|groups?',q) else 2.35)
                    emit('permute',math.perm(a,b),3.8 if match('arrange|order|permut|digits|number',q) else 2.15)
                if b<=12:
                    emit('choices',a**b,2.6)
                    emit('choices',(a-1)**b,2.2)
            for k in n[:6]:
                if k<=20:
                    emit('factorial',math.factorial(k),3.2 if match('arrange|seated',q) else 1.2)
                    emit('circular',math.factorial(k-1),3.7 if match('circular|circle|round table',q) else 1.2)
            for word in re.findall(r'\b(?:word|letters? of)\s+["\']?([a-z]{4,16})\b',q):
                if word not in ('using','these','following','different','given','which','letters'):
                    emit('anagram',math.factorial(len(word))/math.prod(math.factorial(c) for c in Counter(word).values()),4.1)

    def exact_constraints(self):
        q=self.q; emit=self.emit
        n=[int(x) for x in self.plain if integer(x) and 0<x<10**13]
        if n and match(r'\bh\.?\s*c\.?\s*f|\bl\.?\s*c\.?\s*m|\bgcd\b|common (?:divisor|factor|multiple)|divisible|divides|measure exactly|largest.*divisor|greatest.*number|least.*number',q):
            strong_gcd=match(r'\bh\.?\s*c\.?\s*f|\bgcd|greatest common|highest common|largest.*divisor|measure exactly',q)
            strong_lcm=match(r'\bl\.?\s*c\.?\s*m|least common|common multiple|smallest.*divisible',q)
            emit('divisors',math.gcd(*n),4.2 if strong_gcd else 1.55)
            if len(n)<12:
                l=math.lcm(*n)
                if l<10**29:
                    emit('multiples',l,4.2 if strong_lcm else 1.45)
            if 'measure' in q:
                entries=[v for v in self.data if v.u in DIST]
                if entries:
                    base=min(DIST[v.u] for v in entries)
                    sums=[]
                    last=0
                    for v in entries:
                        val=round(v.x*DIST[v.u]/base)
                        if sums and DIST[v.u]<last:
                            sums[-1]+=val
                        else:
                            sums.append(val)
                        last=DIST[v.u]
                    emit('exact lengths',math.gcd(*sums),4.5)
            if len(n)>=2:
                self.check('divisible',lambda v: v>0 and all(v%d==0 for d in n),3.7 if strong_lcm else 1.3)
                self.check('divides',lambda v: v>0 and all(d%v==0 for d in n),3.7 if strong_gcd else 1.3)
        m=match(r'remainder.*?(\d+)\s*(?:\^|\*\*|raised to the power(?: of)?)\s*(\d+).*?(?:by|modulo|mod)\s*(\d+)',q)
        if m and int(m[3]):
            emit('remainder',pow(int(m[1]),int(m[2]),int(m[3])),5)
        if match('remainder|when divided|divisible by',q) and n:
            if len(n)>=2:
                emit('modulo',n[0]%n[1],3.5 if 'remainder' in q else 1.5)
            rem=match(r'remainder\s*(?:of |is )?(\d+)',q)
            ds=match(r'divided by\s*([\d ,]+(?:and\s+\d+)?)',q)
            if rem and ds:
                divs=[int(x) for x in re.findall(r'\d+',ds[1]) if int(x)]
                if divs:
                    self.check('remainder',lambda v:all(v%d==int(rem[1]) for d in divs),4.8)
            by=match(r'divisible by\s*(\d+)',q)
            if by and int(by[1]):
                self.check('divisibility',lambda v:(v%int(by[1])==0)!=('not divisible' in q),4.)
        if match(r'which.*(?:prime number|is prime|not prime)',q):
            def isprime(x):
                if not integer(x) or x<2 or x>10**9:
                    return False
                return all(int(x)%d for d in range(2,math.isqrt(int(x))+1))
            self.check('prime',lambda v:isprime(v)!=('not' in q),4.4)
        if match('next|missing|sequence|series|pattern|progression',q) and 3<=len(self.plain)<=14:
            a=self.plain
            for seq in [a,a[::2] if len(a)%2==0 else a[1::2]]:
                if len(seq)<3:continue
                diffs=seq[:]; carry=0
                for k in range(1,min(5,len(seq)-1)):
                    carry+=diffs[-1]
                    diffs=[y-x for x,y in zip(diffs,diffs[1:])]
                    if max(diffs)-min(diffs)<1e-8:
                        emit('differences',carry+diffs[-1],4.2 if seq==a else 3.0)
                        break
                if all(seq):
                    ratios=[y/x for x,y in zip(seq,seq[1:])]
                    if max(ratios)-min(ratios)<1e-7:
                        emit('geometric',seq[-1]*ratios[-1],4.2)
                if all(seq[i]==seq[i-1]+seq[i-2] for i in range(2,len(seq))):
                    emit('fibonacci',sum(seq[-2:]),4)
        if match(r'odd one|different from the rest|does not fit|odd number out',q):
            for k in range(2,13):
                for test in (lambda x:x%k==0,lambda x:x%k!=0):
                    if sum(test(self.values[i]) for i in self.ok)==1:
                        self.check('outlier',test,3/math.sqrt(k))
        if match(r'(?:positive integers?|numbers?) (?:between|less than|from|greater than)|how many.*divisible by',q) and n and max(n)<=100000:
            lo,hi=(n[0],n[1]) if len(n)>=2 and match(r'between|from',q) else (1,max(n))
            if 'less than' in q:
                hi-=1
            divs=[int(x) for x in re.findall(r'(?:multiple of|divisible by)\s*(\d+)',q) if int(x)]
            if divs:
                if 'even number' in q:
                    divs[0]*=2
                k=math.lcm(*divs)
                emit('count multiples',hi//k-(lo-1)//k,4.)
            ds=match(r'begin(?:s)? or end(?:s)? with (\d)',q)
            if ds:
                emit('count digits',sum(str(x).startswith(ds[1]) or str(x).endswith(ds[1]) for x in range(lo,hi+1)),4.5)
        if match(r'\b(?:consecutive|successive)\b',q) and n:
            k=next((int(v.x) for v in self.data if match(r'^\s*consecutive',q[v.end:]) and 1<v.x<100),None)
            if k:
                center=max(n)/k if 'sum' in q else max(n)
                spacing=2 if 'even' in q or 'odd' in q else 1
                emit('consecutive',center,2.5)
                emit('consecutive',center+spacing*(k-1)/2,3.8 if 'largest' in q else 2.1)
                emit('consecutive',center-spacing*(k-1)/2,3.8 if 'smallest' in q else 2.1)

    def structured(self):
        q=self.q; n=self.plain; emit=self.emit
        if match(r'clock|hands? of (?:a |the )?watch',q):
            clock=match(r'(\d{1,2})\s*:\s*(\d\d)',q)
            if clock:
                h,m=map(int,clock.groups())
                degrees=abs((30*(h%12)-5.5*m)%360)
                emit('clock angle',min(degrees,360-degrees),4.7)
            if 'how many times' in q:
                scale=2 if 'day' in q or '24 hour' in q else 1
                occur=11 if match('coincide|overlap|opposite|together',q) else 22
                emit('clock rate',scale*occur,3.6)
        if 'divid' in q and 'quotient' in q and 'remainder' in q and len(n)==3:
            d,k,r=n
            if 'difference' in q and k!=1:
                small=(d-r)/(k-1)
                emit('quotient constraint',small+d,4.3 if 'larg' in q else 3.)
                emit('quotient constraint',small,3.8 if 'small' in q else 2.)
        if match(r'\b(?:probability|at random|chance|randomly)\b',q):
            pool=[int(v.x) for v in self.data if integer(v.x) and 0<v.x<=300]
            sets=re.findall(r'\{([\d,\s+-]+)\}',q)
            if len(sets)==2:
                a,b=([int(z) for z in re.findall(r'-?\d+',s)] for s in sets)
                if a and b and len(a)*len(b)<=10000 and ('even' in q or 'odd' in q):
                    op=operator.add if '+' in q or 'sum' in q else operator.mul
                    emit('sets',sum(op(x,y)%2==int('odd' in q) for x in a for y in b)/(len(a)*len(b)),4.6)
            if len(pool)>=3:
                a,b,k=pool[:3]
                t=pool[3] if len(pool)>3 else k
                for total,group in ((a+b,a),(a+b,b),(a,b)):
                    if 0<k<=min(total,20) and group<=total and t<=k:
                        den=math.comb(total,k)
                        def ways(x):
                            return math.comb(group,x)*math.comb(total-group,k-x)
                        if 'at least' in q:
                            value=sum(ways(x) for x in range(t,k+1))/den
                        elif 'at most' in q:
                            value=sum(ways(x) for x in range(t+1))/den
                        else:
                            value=ways(t)/den
                        emit('hypergeometric',value,3.4 if match('at least|exactly|at most|all|both',q) else 1.6)
            if match(r'\bdeck\b|52 cards',q):
                count=next((k for k in pool if 1<=k<=5),1)
                group=13 if match('spade|diamond|heart|club',q) else 26 if match('black|red',q) else 4
                emit('deck',math.comb(group,count)/math.comb(52,count),3.6)
                if count==2:
                    emit('deck',group**2/math.comb(52,count),3.1)
                    emit('deck',group**2/(52*51),2.5)
        if match(r'consecutive|successive|sequence|series',q) and len(n)>=2 and match(r'reciprocal',q):
            current=n[0]
            for _ in range(12):
                if not current:break
                current=n[1]+1/current
                emit('reciprocal',current,2)
        if match(r'letters?|digits?',q) and match('form|arrange|choose|possible|many|password|permut',q) and n:
            k=n[0]
            if integer(k) and 0<k<=10:
                k=int(k);size=10 if 'digit' in q else 26
                distinct=match('distinct|different|without replacement|no repetition',q)
                emit('digit count',math.perm(size,k),3.8 if distinct else 2.5)
                emit('digit count',size**k,2.2 if distinct else 3.45)
                emit('digit count',(size-1)*math.perm(size-1,k-1),3.5 if distinct else 1.6)
        if match('equivalent to|equal to|evaluate|simplify|value of',q):
            expr=re.split('equivalent to|equal to|evaluate|simplify|value of',q)[-1].strip(' ?')
            value=arithmetic(expr)
            if value is not None:
                emit('explicit expression',value,4.8)
        if len(self.rates)>=3 and n and match('gain|sale|sold|profit',q):
            a,b,c=self.rates[:3]
            denominator=(1+a)-(1-b)*(1+c)
            if abs(denominator)>1e-8:
                emit('alternate price',abs(n[0]/denominator),3.5)
        if match(r'\b(?:time|speed|travel|meet|railway|train)\b',q):
            clocks=re.findall(r'\b(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\.?',q)
            times=[int(h)%12+int(mm or 0)/60+12*(ap=='p') for h,mm,ap in clocks]
            speeds=[v.x*SPEED[v.u] for v in self.data if v.u in SPEED]
            dist=[v.x*DIST[v.u]/1000 for v in self.data if v.u in DIST]
            if len(times)==2 and len(speeds)==2 and dist and sum(speeds):
                when=(dist[0]+sum(t*v for t,v in zip(times,speeds)))/sum(speeds)
                if when>=max(times):
                    emit('clock time',when,4.5)
                    emit('clock time',when%12,4.4)

    def search(self):
        """Limited-depth arithmetic search. Deduplicate equivalent witnesses by family."""
        q=self.q; emit=self.emit
        raw=[p.x for p in self.data if not p.raw.isalpha() and p.u!='percent']
        n=raw if len(raw)>=2 else self.n
        if not n or len(n)>10:
            return
        n=[x for x in n if abs(x)<1e12]
        if not n:
            return
        total=bool(match(r'total|sum|combined|altogether|together|add(?:ed)?|plus|how much in all',q))
        diff=bool(match(r'more|less|remaining|difference|left|remainder|exceed|change|distance|increase|decrease',q))
        ratio=bool(match(r'\bper\b|ratio|each|speed|average|divid|quotient|proportio|rate|per hour',q))
        product=bool(match(r'product|times|multipl|each|area|volume|total cost',q))
        if total:
            emit('sum',sum(n),2.4)
        if 'average' in q or 'mean' in q:
            emit('mean',sum(n)/len(n),2.4)
        if product and len(n)<6:
            emit('product',math.prod(n),2.15)
        if len(n)==1:
            a=n[0]
            for op,value in [('square',a*a),('square root',math.sqrt(abs(a))),('cube',a**3),('cube root',abs(a)**(1/3)),('reciprocal',safe_div(1,a)),('half',a/2),('double',a*2)]:
                emit('simple',value,3.8 if op in q else .42)
            if a>=1 and integer(a):
                emit('simple',a*(a+1)/2,2.6 if 'sum' in q else .48)
                emit('simple',a*(a-1)/2,2.5 if match('pair|handshake|match',q) else .45)
            return
        w=1 if len(n)==2 else .65 if len(n)==3 else .39
        for a,b in itertools.combinations(n,2):
            emit('a+b',a+b,w*(1.75 if total else .88))
            emit('a-b',abs(a-b),w*(1.68 if diff else .82))
            emit('a/b',safe_div(a,b),w*(1.72 if ratio else .95))
            emit('a/b',safe_div(b,a),w*(1.6 if ratio else .84))
            emit('a*b',a*b,w*(1.7 if product else .88))
            emit('half-sum',(a+b)/2,w*.55)
            emit('half-diff',abs(a-b)/2,w*.47)
            emit('harmonic',safe_div(a*b,a+b),w*.75)
            emit('harmonic',abs(safe_div(a*b,a-b)),w*.73)
            emit('share',safe_div(a*100,b),w*(1.5 if self.out=='percent' else .57))
            emit('share',safe_div(b*100,a),w*(1.5 if self.out=='percent' else .57))
            if a and b:
                emit('percent-change',abs(a-b)*100/abs(a),w*.72)
                emit('percent-change',abs(a-b)*100/abs(b),w*.72)
            if (a>0 and b>0) and match(r'ratio|sum|profit|average|age|difference',q):
                for part in (a,b):
                    emit('parts',safe_div(part*100,a+b),w*.65)
        if len(n)>=3 and len(n)<=6:
            weight=1.0 if len(n)==3 else .52 if len(n)==4 else .34
            for a,b,c in set(itertools.permutations(n,3)):
                emit('three-sum',a+b+c,weight*(1.3 if total else .65))
                emit('three-diff',abs(a+b-c),weight*(1.05 if diff else .58))
                emit('three-product',a*b*c,weight*(1.2 if product else .63))
                emit('three-ratio',safe_div(a*b,c),weight*(1.55 if ratio else 1.02))
                emit('three-quotient',safe_div(a,b*c),weight*.60)
                emit('three-linear',a*b+c,weight*.65)
                emit('three-linear',abs(a*b-c),weight*.59)
                emit('adjusted',abs(a-b)*c,weight*.61)
                emit('adjusted',(a+b)*c,weight*.61)
                for den in (a+b,abs(a-b)):
                    emit('fraction-of',safe_div(a*c,den),weight*.78)
                    emit('compound-fraction',safe_div(c,den),weight*.55)
                    emit('compound-fraction',safe_div(den,c),weight*.54)
        if len(n)==4:
            for a,b,c,d in set(itertools.permutations(n,4)):
                emit('products',abs(a*b-c*d),.55)
                emit('products',a*b+c*d,.62)
                emit('products',safe_div(a*b,c*d),.74)
                emit('products',safe_div(a*b*c,d),.67)
                emit('sum-ratio',safe_div(a+b,c+d),.61)
                emit('difference-ratio',safe_div(a-b,c-d),.48)


def rank(question: str, options: list[str]) -> list[float] | None:
    """Resolve numeric alternatives only. Scores follow the original option order."""
    if not question or len(question)>2400 or not 2<=len(options)<=12 or any(len(s)>160 for s in options):
        return None
    try:
        q=normalize(question)
        if not (re.search(r'\d',q) or re.search(r'\b(?:'+WORDNUM+r')\b',q)):
            return None
        parsed=[option(s) for s in options]
        finite=[x for x,u in parsed if x is not None and feasible(x)]
        if len(finite)<max(2,math.ceil(.6*len(options))) or len(set(finite))<2:
            return None
        if not match(r'[+\-*/=^%]|how (?:many|much|far|long|fast)|find|average|number|probability|speed|ratio|percent|calculate|sum|price|what (?:is|will)|interest|distance|rate|value|cost|time|area|volume|length|increase|decrease|least|greatest|total|profit|loss|perimeter|multiple|work|divis|fraction|median|consecutive|train|integer|age|divide|product|remainder|sequence|next|which of the following|years?|hours?|days?|minutes?|kg|km|square|amount',q):
            return None
        ballot=Ballot(q,options,parsed)
        if len(ballot.data)>24:
            return None
        for step in (ballot.alone,ballot.financial,ballot.motion,ballot.rates_and_means,
                     ballot.shape,ballot.combinatorics,ballot.exact_constraints,ballot.structured,ballot.search):
            try:
                step()
            except (ValueError,ArithmeticError,OverflowError,TypeError,IndexError):
                continue
        return ballot.votes()
    except (ValueError,RecursionError,ArithmeticError,OverflowError,TypeError,IndexError):
        return None
