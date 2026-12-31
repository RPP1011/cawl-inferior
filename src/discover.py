"""Infer a transfer rule from complete observations, then ask an informative question.
The literal verb is opaque. The action identifies a topical item and the two participants.
The factual assumptions (closed inventory, known types, one owner each) are explicit.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import defaultdict
from itertools import product,combinations
import re,json
@dataclass(frozen=True)
class Rule:
    scope:str
    reciprocal:bool
    def run(self,items,kinds,target):
        # The person who has the indicated item is the source, regardless of word order.
        src=items[target];dst=1-src;new=items.copy()
        for k,owner in items.items():
            if owner==src:
                if self.scope=='all' or k==target or (self.scope=='class' and kinds[k]==kinds[target]):new[k]=dst
            elif self.reciprocal:new[k]=src
        return new
    @property
    def label(self):
        return '交出'+dict(one='指定物品',**{'class':'同类物品'},all='全部物品')[self.scope]+('，同时收回对方的全部物品' if self.reciprocal else '，对方保留原物')
RULES=tuple(Rule(a,b) for a,b in product(('one','class','all'),(False,True)))
def partition(pool,items,kinds,target):
    groups=defaultdict(list)
    for h in pool:
        out=h.run(items,kinds,target)
        groups[tuple(sorted(out.items()))].append(h)
    return groups
def retain(pool,before,kinds,target,observed):
    if not target in before or not set(observed)<=before.keys():raise ValueError('Check target and observations.')
    if not before.keys()<=kinds.keys() or not all(x in (0,1) for x in list(before.values())+list(observed.values())):raise ValueError('Check item types and owners.')
    return tuple(h for h in pool if observed.items()<=h.run(before,kinds,target).items())
def probe(pool):
    if len(pool)<2:return
    # Exhaustively compare possible inventories. Minimize the largest ambiguity set,
    # then expected ambiguity under equal priors, then the cost in items.
    catalog={'红笔':'笔','蓝笔':'笔','书':'书','杯子':'杯子'}
    best=None
    for n in range(4):
        for subset in combinations(list(catalog)[1:],n):
            for owners in product((0,1),repeat=n):
                before={'红笔':0,**dict(zip(subset,owners))}
                groups=partition(pool,before,catalog,'红笔')
                sizes=[len(v) for v in groups.values()]
                cost=(max(sizes),sum(k*k for k in sizes),len(before))
                if best is None or cost<best[0]:best=(cost,before,groups)
    return best[1],catalog,'红笔',best[2]
def fmt(data,names):
    return '　'.join(a+'拿着'+'、'.join(k for k,v in data.items() if v==i) if i in data.values() else a+'空手' for i,a in enumerate(names))
def demo(observed=None,word='涞'):
    if not isinstance(word,str) or not re.fullmatch(r'[\w-]{1,16}',word):raise ValueError('请给动作起一个简短的名字。')
    pool=retain(RULES,{'铅笔':0},{'铅笔':'笔'},'铅笔',{'铅笔':1})
    before,kinds,target,groups=probe(pool)
    people=['小陶','小安']
    choices=[dict(result=fmt(dict(k),people),after=dict(k)) for k in groups]
    out=dict(word=word,initial=len(pool),probe=fmt(before,people),target=target,choices=choices,
             action='小陶把红笔'+word+'给小安。',trial='小齐有绿茶、红茶和一本杂志。小米有一把伞。小齐把绿茶'+word+'给小米。')
    if observed is not None:
        if not isinstance(observed,dict) or set(observed)!=set(before):raise ValueError('请描述全部物品。')
        pool=retain(pool,before,kinds,target,observed)
    test={'绿茶':0,'红茶':0,'杂志':0,'伞':1}
    types={'绿茶':'茶','红茶':'茶','杂志':'书','伞':'伞'}
    outcomes=partition(pool,test,types,'绿茶')
    out.update(remaining=len(pool),rules=[h.label for h in pool],predictions=[fmt(dict(k),['小齐','小米']) for k in outcomes])
    if len(outcomes)==1:out.update(answer=out['predictions'][0])
    return out
if __name__=='__main__':print(json.dumps(demo(),ensure_ascii=False,indent=1))
