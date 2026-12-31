"""Construct a small transformation from examples. No data files or fitted parameters."""
from __future__ import annotations
import re,json,functools,datetime,math,collections,heapq,itertools
from functools import lru_cache
WORD=[r'\S+',r'\w+',r'[^\W\d_]+',r'\d+',r'[A-Za-z][a-z]*',r'[A-Z]+',r'[a-z]+',r'[a-zA-Z0-9]+',r'[^\w\s]+']
@lru_cache(maxsize=3072)
def anchors(s):
    # Every boundary has a symbolic description. Cost prefers short, reusable descriptions.
    out={('L',0): (0,0),('R',0):(len(s),0)}
    for j in range(1,min(len(s),24)+1):
        out['L',j]=(j,1.4+.026*j);out['R',j]=(len(s)-j,1.4+.026*j)
    sep=sorted(set(re.findall(r'[^\w]|_',s)))[:16]
    for patt in WORD+[re.escape(ch) for ch in sep]:
        ms=list(re.finditer(patt,s))
        for j,m in enumerate(ms):
            for n in (j,j-len(ms)):
                if n>6 or n< -7:continue
                for b,v in enumerate(m.span()):
                    out[patt,n,b]=(v,(.55 if patt not in WORD else .71)+.12*(n if n>=0 else -n-1))
    return out
def acts(s):
    yield 'same',s,0
    yield 'lower',s.lower(),.55
    yield 'upper',s.upper(),.55
    yield 'title',s.title(),.7
    yield 'strip',s.strip(),.2
    yield 'capitalize',s.capitalize(),.67
def transform(s,act):
    if act=='same':return s
    if act=='upper':return s.upper()
    if act=='lower':return s.lower()
    if act=='title':return s.title()
    if act=='strip':return s.strip()
    if act=='capitalize':return s.capitalize()
    if isinstance(act,tuple):
        k=act[0]
        if k=='replace':return s.replace(act[1],act[2])
        if k=='join':return act[2].join(re.findall(act[1],s))
        if k=='initials':return act[1].join(x[0] for x in re.findall(r'[^\W\d_]+',s)).upper()
        if k=='parse':return str(int(s)).zfill(act[1])
        if k=='date':return datetime.datetime.strptime(s,act[1]).strftime(act[2])
        if k=='scale':return f'{float(s)*act[1]+act[2]:g}'
    raise ValueError(act)
def one(expr,row):
    if expr[0]=='const':return expr[1]
    _,col,lo,hi,act=expr
    s=row[col] if row[col] is not None else ''
    a=anchors(s)[lo][0];b=anchors(s)[hi][0]
    if a>b:raise ValueError
    return transform(s[a:b],act)
def apply(program,row):
    try:return ''.join(one(expr,row) for expr in program)
    except (KeyError,ValueError,IndexError,AttributeError,ArithmeticError,TypeError):return None
def extra(s):
    for sep in sorted(set(re.findall(r'[^\w]|_',s)))[:12]:
        for out in ('',' ','-','_', '.', '/',', '):
            if out!=sep:yield ('replace',sep,out),1.0
    for sep in ('',' ','-','.',', ','_'):
        yield ('initials',sep),1.22
        for typ in WORD[:4]:yield ('join',typ,sep),1.15
    if s.isdigit() and len(s)<15:
        for i in [0,2,3,4,5,6,8]:yield ('parse',i),.86
    if re.fullmatch(r'\s*[-+]?[\d.]+\s*',s) and len(s)<17:
        for factor in (2,.5,10,.1,100,.01,1000,.001):yield ('scale',factor,0),1.6
        for shift in (1,-1):yield ('scale',1,shift),1.63
    if re.fullmatch(r'\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}',s):
        sep=re.search('[-/.]',s)[0]
        for fmt in (('%Y','%m','%d'),('%m','%d','%Y'),('%d','%m','%Y')):
            for out in ['%Y-%m-%d','%m/%d/%Y','%d/%m/%Y','%Y%m%d','%A','%a','%B','%b','%B %d, %Y','%d %B %Y','%m/%d/%y','%Y','%m','%d']:
                yield ('date',sep.join(fmt),out),1.2
def atomic(rows,ys):
    count=len(rows)
    # Collapse synonymous boundary descriptions on examples, retain alternatives for later disagreement.
    for j,col in enumerate(zip(*rows)):
        col=[s or '' for s in col]
        locs=[anchors(s) for s in col]
        allkeys=set.intersection(*(set(l) for l in locs))
        points=collections.defaultdict(list)
        for k in sorted(allkeys,key=str):
            positions=tuple(l[k][0] for l in locs)
            points[positions].append((locs[0][k][1],k))
        for x in points:points[x].sort(key=lambda r:(r[0],str(r[1])))
        for a,aa in points.items():
            for b,bb in points.items():
                if a[0]>=b[0] or b[0]-a[0]>len(ys[0]) or any(l>r for l,r in zip(a,b)):continue
                vals=tuple(s[l:r] for s,l,r in zip(col,a,b))
                if any(len(v)>len(y)+2 for v,y in zip(vals,ys)):continue
                prev=set()
                for act,x,cost in acts(vals[0]):
                    if not x or x not in ys[0]:continue
                    out=tuple(transform(s,act) for s in vals)
                    if out in prev or any(v not in y for v,y in zip(out,ys)):continue
                    prev.add(out)
                    pairs=sorted(itertools.product(aa[:3],bb[:3]),key=lambda pair:pair[0][0]+pair[1][0])
                    for (lc,lo),(rc,hi) in pairs[:5]:
                        joint=0
                        if len(lo)==3 and len(hi)==3 and lo[:2]==hi[:2]:joint=-.65
                        yield out,1+cost+lc+rc+joint,('extract',j,lo,hi,act)
        for act,cost in extra(col[0]):
            try:out=tuple(transform(s,act) for s in col)
            except (ValueError,OverflowError,IndexError):continue
            if out[0] and all(v in y for v,y in zip(out,ys)):
                yield out,1+cost,('extract',j,('L',0),('R',0),act)
def version_space(examples,beam=12):
    if not examples or any(len(row)>12 or any(len(s or '')>256 for s in row) or len(y or '')>128 for row,y in examples):return []
    rows,ys=zip(*examples);ys=tuple('null' if v is None else v for v in ys)
    # A literal segment can supply punctuation or an invariant label.
    arc=collections.defaultdict(list)
    for out,cost,expr in atomic(rows,ys):arc[out].append((cost,expr))
    starters=collections.defaultdict(list)
    for out,choices in arc.items():
        choices.sort(key=lambda e:(e[0],str(e[1])))
        starters[out[0][0]].append((out,choices[:5]))
    L=tuple(map(len,ys))
    visits=[0]
    @lru_cache(None)
    def path(i):
        if i==L:return [(0,())]
        if i[0]>=L[0] or visits[0]>2000:return []
        visits[0]+=1
        ch=ys[0][i[0]];candidates=[]
        if all(y.startswith(ch,k) for y,k in zip(ys,i)):
            for sc,rest in path(tuple(k+1 for k in i)):
                add=.56 if ch.isalnum() else .1
                if rest and rest[0][0]=='const':
                    candidates.append((sc+add,(('const',ch+rest[0][1]),)+rest[1:]))
                else:candidates.append((sc+add+1.18,(('const',ch),)+rest))
        for out,choices in starters.get(ch,[]):
            if not all(y.startswith(v,k) for y,v,k in zip(ys,out,i)):continue
            tail=path(tuple(k+len(v) for v,k in zip(out,i)))
            for add,expr in choices:
                for sc,rest in tail:
                    candidates.append((sc+add,(expr,)+rest))
        return heapq.nsmallest(beam,candidates,key=lambda c:c[0])
    best=path((0,)*len(rows))
    if not best:return []
    return [(round(c,4),p) for c,p in best if c<=best[0][0]+1.2]
def learn(ex):
    return version_space(ex)
def infer(programs,row):
    if not programs:return None,False
    out=[apply(p,row) for c,p in programs]
    return out[0],out[0] is not None and all(v==out[0] for v in out)
def choose(programs,pool):
    if not pool:raise ValueError
    def disagreement(row):
        votes=collections.Counter(apply(p,row) for _,p in programs)
        return len(programs)**2-sum(v*v for v in votes.values())
    return max(range(len(pool)),key=lambda i:disagreement(pool[i]))
def parse(t):
    # Input can be plain cells, tab-separated columns, or JSON arrays.
    examples=[];queries=[]
    for line in t.split('\n'):
        if not re.search(r'->|=>|→',line):continue
        s,y=re.split('->|=>|→',line,maxsplit=1)
        s=s.strip();empty_example=(y==' ');y=y[1:] if y.startswith(' ') else y
        try:row=json.loads(s) if s.startswith('[') else s.split('\t')
        except ValueError:return [],[]
        if not isinstance(row,list) or not all(isinstance(x,str) or x is None for x in row):return [],[]
        if (not y and not empty_example) or y.strip() in ('?','？'):queries.append(row)
        else:examples.append((row,y))
    return examples,queries
class Learner:
    def __init__(self):
        self.examples=[];self.programs=[];self.check=False
    def update(self,ex):
        self.examples=list(ex)
        self.portfolio=None
        self.programs=learn(self.examples)
        self.check=False
        if len(ex)>1 and len(set(y for x,y in ex))>=2:
            v,ok=infer(learn(ex[:-1]),ex[-1][0]);self.check=v==ex[-1][1]
    def predict(self,row):
        y,stable=infer(self.programs,row)
        if (y is None or not stable) and self.examples:
            if self.portfolio is None:
                from policy import Portfolio
                self.portfolio=Portfolio(self.examples)
            y=self.portfolio.predict(row)[0]
        eligible=stable and len(self.examples)>=2 and len(set(y for x,y in self.examples))>1
        return y,bool(eligible),bool(eligible and self.check)
    def turn(self,t):
        ex,rows=parse(t)
        if not ex and not rows:return
        if ex:
            if re.search('纠正|补充|还有|also|add example|correction',t,re.I) and self.examples:
                replace={tuple(x) for x,y in ex}
                ex=[(x,y) for x,y in self.examples if tuple(x) not in replace]+ex
            if len(ex)>12:return
            self.update(ex)
        if not self.examples:return
        if not rows:return '已记下这组转换。新行末尾加 → 即可继续。'
        if re.search('哪一行|which row',t,re.I):
            from policy import Portfolio
            return json.dumps(rows[Portfolio(self.examples).suggest(rows)],ensure_ascii=False)
        return '\n'.join(y if y is not None else 'I could not infer a consistent rule.' for y,_,_ in map(self.predict,rows))
