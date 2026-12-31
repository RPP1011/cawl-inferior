"""Compile local selection operators from aligned examples, then apply them inside new sentences."""
from __future__ import annotations
from functools import lru_cache
import itertools,re
from .rewrite import project,mark
SAMPLES=[
 ("not blue but orange","orange"),("not pear but cherry","cherry"),
 ("red rather than blue","red"),("tin rather than coin","tin"),
 ("orange instead of red","orange"),("cap instead of pin","cap"),
 ("blue but not green","blue"),("cup but not lid","cup"),
 ("red and not green","red"),("pin and not ball","pin"),
 ("not yellow just blue","blue"),("not key just glove","glove"),
 ("red as opposed to yellow","red"),("cap as opposed to coin","cap"),
 ("orange in place of blue","orange"),("cup in place of tin","cup"),
 ("not green instead orange","orange"),("not book instead pin","pin"),
 ("green not blue","green"),("pear not peach","pear"),
 ("蓝色 而非 黄色","蓝色"),("地图 而非 钥匙","地图"),
 ("不是 黄色 而是 红色","红色"),("不是 雨伞 而是 地图","地图"),
 ("苹果 代替 香蕉","苹果"),("周六 代替 周日","周六")]
def patterns(samples):
    """When two input phrases differ in two positions, test which selection is invariant."""
    grouped={}
    for u,v in samples:
        x=u.casefold().split();y=v.casefold().split()
        if len(y)!=1 or y[0] not in x or len(x)>18:continue
        grouped.setdefault(len(x),[]).append((x,y))
    pool={}
    for group in grouped.values():
        for (x,y),(z,t) in itertools.combinations(group,2):
            slots=[i for i in range(len(x)) if x[i]!=z[i]]
            if len(slots)!=2 or len(x)<=2:continue
            name=tuple(slots.index(i) if i in slots else w for i,w in enumerate(x))
            if not any(isinstance(w,str) for w in name[name.index(0):name.index(1)]):continue
            aligned=[(a,b) for a,b in group if all(isinstance(w,int) or w==a[i] for i,w in enumerate(name))]
            possible={(0,),(1,)}
            for a,b in aligned:
                possible&=set(project([(a[i],) for i in slots],tuple(b)))
            if len(possible)==1:
                pool[name]=(next(iter(possible)),len(aligned))
    return [(name,*val) for name,val in sorted(pool.items(),key=lambda p:(-p[1][1],-len(p[0]),str(p[0])))]
def exact(text,rules):
    words=text.split()
    for name,op,n in rules:
        if len(words)==len(name) and all(isinstance(t,int) or words[i].lower()==t for i,t in enumerate(name)):
            return dict(answer=words[name.index(op[0])],rule=name,expression=mark(op),support=n)
def compile_rules(samples):
    for name,op,n in patterns(samples):
        if any(isinstance(k,str) and re.search('[一-鿿]',k) for k in name):
            continue
        parts=[r'((?:(?:the|an?|her|his|their|my) )?[\w-]+)' if isinstance(t,int) else re.escape(t) for t in name]
        yield re.compile(r'(?<![\w-])'+r'\s*,?\s+'.join(parts)+r'(?![\w-])',re.I),op,n,name
@lru_cache(None)
def builtins():return list(compile_rules(SAMPLES))
def simplify(text,samples=None):
    traces=[]
    for rule,op,n,name in (builtins() if samples is None else compile_rules(samples)):
        def take(m):
            # In running prose, bare negation modifies verbs and prepositions.
            # Require explicit punctuation for the two-noun 'A, not B' construction.
            if name==(0,'not',1) and ',' not in m[0]:return m[0]
            function_words={'is','was','were','are','do','did','does','not','in','at','on','to','will','has','had','should','would','can','could'}
            if any(x.casefold() in function_words for x in m.groups()):return m[0]
            answer=m[op[0]+1]
            traces.append(dict(phrase=m[0],kept=answer,operator=mark(op),examples=n))
            return answer
        text=rule.sub(take,text)
    return text,traces
