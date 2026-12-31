"""Infer a reusable operator from aligned pieces of the examples.
All search is local to one new task. There is no task registry or saved fit.
"""
from __future__ import annotations
from fractions import Fraction as F
from itertools import combinations,product
import operator,math,collections,re
from teach import learn,infer,apply,anchors
def split(s,op):
    if op=='az':return re.findall(r'[^\W\d_]+',s)
    if op=='09':return re.findall(r'\d+',s)
    if op=='mix':return re.findall(r'[^\W\d_]+|\d+',s)
    if op=='char':return list(s)
    if op=='words':return s.split()
    return [x.strip() for x in s.split(op)]
def fields(s):
    return sorted(set(re.findall(r'[^\w\s]+\s*|\s+|_+',s)),key=lambda k:(len(k),k))[:10]
def orders(parts,mode):
    if mode=='copy':return parts
    if mode=='reverse':return parts[::-1]
    if mode=='unique':return list(dict.fromkeys(parts))
    if mode=='sorted':return sorted(parts,key=str.casefold)
    if mode=='dedup':return sorted(set(parts),key=str.casefold)
    if mode=='asc':return sorted(parts,key=F)
    if mode=='desc':return sorted(parts,key=F,reverse=True)
    if mode=='skip':return parts[1:]
    if mode=='drop':return parts[:-1]
def mapped_examples(ex):
    # Infer where to split the output. Use its cardinality to constrain input selection.
    xs,ys=zip(*ex)
    if not all(ys) or len(set(ys))<2:return
    outputs=[]
    for delim in fields(ys[0])+['']:
        ys2=[y.split(delim) if delim else list(y) for y in ys]
        if max(map(len,ys2))<=14 and min(map(len,ys2))>=1 and max(map(len,ys2))>=2 and all(all(l) for l in ys2):
            outputs.append((delim,ys2))
    budget=35
    for j,c in enumerate(zip(*xs)):
        if not all(c):continue
        seen=set()
        for typ in [k.strip() for k in fields(c[0]) if k.strip()]+['words','az','09','mix','char']:
            tokens=[split(s,typ) for s in c]
            if max(map(len,tokens))>18 or not all(tokens) or max(map(len,tokens))<2:continue
            for mode in ['copy','reverse','sorted','unique','dedup','asc','desc','skip','drop']:
                try:arr=[orders(t,mode) for t in tokens]
                except (ValueError,ZeroDivisionError):continue
                key=tuple(tuple(u) for u in arr)
                if key in seen:continue
                seen.add(key)
                for delim,values in outputs:
                    if list(map(len,values))!=list(map(len,arr)):continue
                    facts={}
                    for s,y in zip(sum(arr,[]),sum(values,[])):
                        if s in facts and facts[s]!=y:break
                        facts[s]=y
                    else:
                        if len(facts)<2 or len(set(facts.values()))<2:continue
                        if budget<=0:return
                        budget-=1
                        demos=[([a],b) for a,b in facts.items()]
                        for cost,p in learn(demos[:12])[:2]:
                            if not all(apply(p,x)==y for x,y in demos):continue
                            yield (cost+1.5+.6*(mode!='copy')+.5*(typ=='char'),('map',j,typ,mode,delim,p))
def read(s,kind):
    if len(s)>96:raise ValueError
    if kind=='whole':return F(s.strip().strip('%$€£¥').strip().replace(',',''))
    if kind=='len':return F(len(s))
    if kind=='count':return F(len(s.split()))
    arr=re.findall(r'\d+(?:\.\d+)?',s)
    return F(arr[kind])
def combine(op,a,b):
    if op=='+':return a+b
    if op=='-':return a-b
    if op=='*':return a*b
    if op=='/':return a/b
    if op=='absdiff':return abs(a-b)
    if op=='min':return min(a,b)
    if op=='max':return max(a,b)
def compute(tree,row):
    if tree[0]=='read':return read(row[tree[1]] or '',tree[2])
    if tree[0]=='const':return F(tree[1])
    return combine(tree[0],compute(tree[1],row),compute(tree[2],row))
def fmt(v,form):
    left,right,dec,width,commas=form
    rounded=f"{float(v):,.{dec}f}" if commas else f"{float(v):.{dec}f}"
    return left+rounded.zfill(width)+right
def arith(ex):
    if len(ex)<2:return
    rows,ys=zip(*ex)
    out=[re.fullmatch(r'([^0-9]*?)(-?[0-9][\d,]*(?:\.\d+)?)([^0-9]*)',y) for y in ys]
    if not all(out):return
    if len(set((m[1],m[3]) for m in out))!=1:return
    m=out[0];digits=[v[2] for v in out]
    if any(len(v)>20 for v in digits):return
    dec=len(m[2].partition('.')[2]);width=len(m[2]) if any(a.startswith('0') for a in digits) and len(set(map(len,digits)))==1 else 0
    form=m[1],m[3],dec,width,any(',' in v for v in digits)
    ans=tuple(F(v.replace(',','')) for v in digits)
    if len(set(ans))<2:return
    atoms={}
    for kind in ['whole',0,-1,1,2,'count','len']:
        for j in range(min(len(rows[0]),6)):
            try:s=tuple(read(r[j] or '',kind) for r in rows)
            except (IndexError,ValueError,ArithmeticError):continue
            if max(map(abs,s))>10**13 or len(set(s))<=1:continue
            atoms.setdefault(s,(1+.35*(kind!='whole')+.7*(kind in ('len','count')),('read',j,kind)))
    if not atoms:return
    k=len(rows); values=dict(atoms)
    constants={(F(c),)*k:(1.3,('const',c)) for c in [1,2,10,100,60,1000]}
    def step(start,ops):
        for x,(cost,a) in start.items():
            for y,(price,b) in {**atoms,**constants}.items():
                for op in ops:
                    if y in constants and op in ('min','max','absdiff'):continue
                    try:v=tuple(combine(op,l,r) for l,r in zip(x,y))
                    except (ZeroDivisionError,ValueError):continue
                    if len(set(v))<2 or max(map(abs,v))>10**16:continue
                    w=cost+price+.6+.4*(len(op)>1)
                    if v not in values or values[v][0]>w:values[v]=w,(op,a,b)
    if ans not in atoms:step(atoms,['+','-','*','/','absdiff','min','max'])
    if ans not in values and k>=3:
        # Backward search from the output. Solve for the missing intermediate at each edge.
        for y,(cost,b) in {**atoms,**constants}.items():
            for op,inv in [('+','-'),('-','+'),('*','/'),('/','*')]:
                try:v=tuple(combine(inv,t,a) for t,a in zip(ans,y))
                except ArithmeticError:continue
                if v in values:
                    price,a=values[v]
                    w=price+cost+.65
                    if ans not in values or values[ans][0]>w:values[ans]=w,(op,a,b)
    for val,(cost,tree) in values.items():
        if val!=ans and not (dec and all(abs(a-b)<F(1,2*10**dec) for a,b in zip(val,ans))):continue
        if all(fmt(x,form)==y for x,y in zip(val,ys)):yield cost,('number',tree,form)
def execute(rule,x):
    try:
        if rule[0]=='number':return fmt(compute(rule[1],x),rule[2])
        _,j,typ,order,delim,program=rule
        parts=orders(split(x[j],typ),order)
        if not parts:return
        return delim.join(apply(program,[p]) for p in parts)
    except (KeyError,IndexError,ValueError,ArithmeticError,AttributeError,TypeError):return
def discover(ex):
    if len(ex)<2 or len(set(y for x,y in ex))<2:return []
    if any(any(len(i or '')>256 for i in x) or len(y)>128 for x,y in ex):return []
    stream=list(arith(ex))+list(mapped_examples(ex))
    return sorted([(cost,r) for cost,r in stream if all(execute(r,x)==y for x,y in ex)],key=lambda z:z[0])[:12]
