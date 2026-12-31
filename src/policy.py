"""Incremental, example-based routing. A later exception needn't erase an earlier rule."""
import math,re,itertools,collections,statistics,datetime
from fractions import Fraction
from teach import learn,apply,infer,parse
def shape(row):
    sig=set()
    for j,s in enumerate(row):
        s=s or ''
        toks=re.findall(r'[^\W\d_]+|[0-9]+|[^a-zA-Z0-9\s]| +',s)
        pattern=''.join('D' if t[0].isdigit() else 'L' if t[0].isalpha() else t for t in toks)
        sig.add((j,'columns',len(toks)));sig.add((j,'skeleton',pattern))
        sig.update((j,'has',c) for c in pattern)
        sig.update((j,'count',c,pattern.count(c)) for c in set(pattern))
        sig.update((j,'at',i,c) for i,c in enumerate(pattern))
        sig.update((j,'width',i,len(t)) for i,t in enumerate(toks) if t[0].isdigit())
        sig.update((j,'edge',k,pattern[k:k+2] if k>=0 else pattern[k:]) for k in [0,-2])
    return sig
def similarity(a,b):return len(a&b)/max(len(a|b),1)
def number(s):
    if s is None or len(s)>32 or not re.fullmatch(r'[-+]?\d+(?:\.\d+)?',s.strip()):raise ValueError
    return Fraction(s.strip())
def numeric_laws(examples):
    if len(examples)<2:return
    for j in range(len(examples[0][0])):
        try:
            pairs=[(number(x[j]),number(y)) for x,y in examples]
            x1,y1=pairs[0]
            x2,y2=next((x,y) for x,y in pairs[1:] if x!=x1)
            m=(y2-y1)/(x2-x1);b=y1-m*x1
            if m==0 or m.denominator>100 or b.denominator>100:continue
            if all(y==m*x+b for x,y in pairs) and (m in (1,-1) or b==0 or len(pairs)>=3):
                yield j,m,b
        except (ValueError,StopIteration,IndexError):pass
class Portfolio:
    def __init__(self,examples,compose=True):
        self.compose=compose
        self.invented=None
        self.examples=[(x,'null' if y is None else y) for x,y in examples]
        n=len(examples)
        if n>12 or not n:raise ValueError('Use 1–12 examples.')
        self.primary=learn(self.examples)
        self.number=list(numeric_laws(self.examples))
        self.sigs=[shape(x) for x,y in self.examples]
        self.subsets=[]
        self.changed=len(set(y for x,y in self.examples))>=2
        for i in range(n) if n>=3 else []:
            sub=self.examples[:i]+self.examples[i+1:]
            p=learn(sub);good=bool(p and infer(p,self.examples[i][0])[0]==self.examples[i][1])
            self.subsets.append((i,p,good))
        self.checked=len(self.subsets)>0 and all(z for _,_,z in self.subsets)
        if not self.primary:
            self.local=[learn([(x,y)]) for x,y in self.examples]
    def predict(self,row):
        original,agrees=infer(self.primary,row)
        if self.compose and (not agrees or original is None):
            from closure import discover,execute
            if self.invented is None:self.invented=discover(self.examples)
            for price,rule in self.invented:
                value=execute(rule,row)
                if value is not None and (original is None or price<self.primary[0][0]):
                    return value,False,False,False,rule[0]
        if original is not None:
            selective=agrees and self.changed
            strict=selective and bool(self.subsets) and self.subsets[-1][-1]
            validation=strict and self.checked and all(infer(p,row)==(original,True) for i,p,_ in self.subsets)
            return original,selective,strict,validation,'shared'
        for j,m,b in self.number:
            try:
                v=number(row[j])*m+b
                return f'{float(v):.12g}',False,False,False,'affine'
            except (ValueError,IndexError,OverflowError):pass
        if not hasattr(self,'local'):return None,False,False,False,'unknown'
        sig=shape(row);similar=[similarity(sig,a) for a in self.sigs];votes=collections.defaultdict(float)
        for omit,p,valid in self.subsets:
            y,consensus=infer(p,row)
            if y is None:continue
            group=[s for i,s in enumerate(similar) if i!=omit]
            w=(1.25+max(group)+min(group)-similar[omit])*(1.2 if consensus else 1)
            votes[y]+=max(.1,w)
        for i,p in enumerate(self.local):
            y,consensus=infer(p,row)
            if y is None:continue
            v=similar[i]**3*(1.25 if consensus else 1)
            if all(op[0]=='const' for op in p[0][1]):v*=.43
            votes[y]+=v
        return (max(votes,key=votes.get) if votes else None),False,False,False,'local'
    def suggest(self,rows):
        """Select an informative question for a human when automatic filling is unsafe."""
        def key(row):
            y,admit,strict,guard,_=self.predict(row)
            candidates=[apply(p,row) for _,p in self.primary]
            candidates.extend(infer(p,row)[0] for i,p,_ in self.subsets if p)
            size=len(candidates)
            diversity=1-sum((count/size)**2 for count in collections.Counter(candidates).values()) if size else 0
            novelty=1-max(similarity(shape(row),s) for s in self.sigs)
            return (not guard,not admit,diversity,novelty)
        return max(range(len(rows)),key=lambda i:key(rows[i]))
def response(text):
    ex,pending=parse(text)
    if not ex or not pending:return
    return Portfolio(ex).predict(pending[0])
