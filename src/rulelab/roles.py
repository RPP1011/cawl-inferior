"""Induce operations on a two-party matching from observed final answers.

Inductive biases: one thing each, changes compose as permutations, unrelated actors cannot move
a participant's property unless explicitly connected. No stimulus vocabulary or answers imported.
"""
from __future__ import annotations
import itertools,re,json
from collections import Counter,defaultdict
from pathlib import Path
from dataclasses import dataclass
def tokens(x):return tuple(re.findall(r"[a-z]+(?:'[a-z]+)?|[0-9]+|[\u4e00-\u9fff]+",x.lower()))
def clauses(x):return [tokens(s) for s in re.split(r'[.!?;\n。？！]',x) if tokens(s)]
def participants(text):
    for s in re.split(r'[.!?;\n]',text):
        if match:=re.search(r'\b([A-Z]\w+) and ([A-Z]\w+) (.*)',s):
            if re.search(r'\b(each|one|apiece|split|between|got|received|picked|claimed|collected|chose|took|respectively)\b',match[3],re.I):
                return tuple(x.lower() for x in match.groups()[:2])
def identify(text,people=()):
    names=tuple(n.lower() for n in people) if people else participants(text)
    if not names or len(names)!=2 or names[0]==names[1]:return
    seq=clauses(text)
    if len(seq)<3:return
    # Locate two referents by coordinated noun phrases and link the repeated noun in the query.
    which=seq.pop();original=set(names)
    def nounpair(c):
        for i,w in enumerate(c):
            if w=='and' and i and i+1<len(c):
                a=c[i-1];b=next((x for x in c[i+1:] if x not in ('a','an','the','one','his','her','some')),None)
                if b and a!=b and not {a,b}&original:yield a,b
    sets=[x for c in seq for x in nounpair(c) if len(set(x)&set(which))==1]
    if len(sets)!=1:return
    items=sets[0];question=next(x for x in which if x in items)
    assignments=[]
    for i,c in enumerate(seq):
        a=set(c)&original;o=set(c)&set(items)
        if len(a)==len(o)==1:assignments.append((i,next(iter(a)),next(iter(o))))
    if len(assignments)!=1:return
    i,actor,item=assignments[0]
    return dict(seq=seq,asked=question,names=names,things=items,pivot=i,person=actor,item=item)
SCOPES=('global','near','adjacent','after','named','pronoun','bound')
def scope(z,k):
    seq=z['seq'];i=z['pivot'];names=set(z['names'])
    if k=='global':return range(len(seq))
    if k=='near':return [i]
    if k=='adjacent':return range(i+1,min(i+2,len(seq)))
    if k=='after':return range(i+1,len(seq))
    if k=='named':return [j for j in range(i+1,len(seq)) if names<=set(seq[j])]
    if k=='pronoun':return [j for j in range(i+1,len(seq)) if 'they' in seq[j]]
    if k=='bound':
        return [j for j in range(i+1,len(seq)) if names<=set(seq[j]) or ('they' in seq[j] and not names&set(seq[j]))]
def features(z):
    mask=set(z['names']+z['things']);out=set()
    if z['item']!=z['asked']:out.add(('identity','different'))
    for kind in SCOPES:
        for i in scope(z,kind):
            for word in set(z['seq'][i])-mask:
                # Two applications of the same reversal cancel.
                f=(kind,word)
                if f in out:out.remove(f)
                else:out.add(f)
    return out
def learn(pairs,limit=4):
    # A column is the set of observations where a predicate is true.
    masks=defaultdict(int);target=0
    for i,(z,answer) in enumerate(pairs):
        if z['person']!=answer.lower():target|=1<<i
        for f in features(z):masks[f]|=1<<i
    grouped=defaultdict(list)
    for term,m in masks.items():grouped[m].append(term)
    if not target:return [()]
    if len(grouped)>80:raise ValueError('Too many unrelated descriptions. Separate the examples by action.')
    for size in range(1,limit+1):
        solutions=[]
        for cols in itertools.combinations(grouped,size):
            bits=0
            for mask in cols:bits^=mask
            if bits==target:
                for p in itertools.product(*(grouped[m] for m in cols)):
                    solutions.append(tuple(sorted(p)))
                    if len(solutions)>6000:raise ValueError('Incomplete evidence, supply more diverse examples.')
        if solutions:return sorted(solutions,key=lambda p:[(0 if f=='identity' else SCOPES.index(f)+1,w) for f,w in p])
    return []
def apply(program,z,unique=False):
    active=features(z);fired=[f for f in program if tuple(f) in active]
    a=z['names'];other=next(x for x in a if x!=z['person'])
    flip=(bool(fired) if unique else len(fired)%2==1)
    return (other if flip else z['person']),fired
def proposals(z):
    # Reuse only source sentences, alter extraneous participants and intervening distance.
    i=z['pivot'];s=z['seq'];people=z['names']
    for j in range(i+1,len(s)):
        if 'they' in s[j]:
            detached=tuple(t for word in s[j] for t in (('foreign_a','and','foreign_b') if word=='they' else (word,)))
            explicit=tuple(t for word in s[j] for t in ((people[0],'and',people[1]) if word=='they' else (word,)))
            yield 'delay',dict(z,seq=s[:i+1]+[('pause',)]+s[i+1:])
            yield 'resolve_names',dict(z,seq=s[:j]+[explicit]+s[j+1:])
            yield 'different_actors',dict(z,seq=s+[detached])
    # Replay an event by an uninvolved participant before this scene starts.
    sep=tuple(('outsider' if word==z['person'] else word) for word in s[i])
    yield 'other_event',dict(z,seq=[sep]+s,pivot=i+1)
def interventions(solutions,pairs):
    # Select the transformation which divides the current explanations most evenly.
    probes=[];seen=set();log=[]
    for z,y in pairs:
        for kind,d in proposals(z):
            featureset=features(d)
            pattern=tuple(sum(x in featureset for x in prog)%2 for prog in solutions)
            if pattern not in seen and len(set(pattern))>1:
                probes.append((kind,pattern,int(z['person']!=y.lower())));seen.add(pattern)
    remain=list(range(len(solutions)))
    while len(remain)>1:
        def split(row):
            n=sum(row[1][i] for i in remain)
            return min(n,len(remain)-n)
        if not probes:break
        pick=max(probes,key=split)
        if split(pick)==0:break
        before=len(remain);remain=[i for i in remain if pick[1][i]==pick[2]]
        log.append(dict(change=pick[0],before=before,left=len(remain)))
    return [solutions[i] for i in remain],log
def respond(text,program=None,people=None):
    if program is None:
        program=json.loads((Path(__file__).parent/'role_rules.json').read_text())['chosen']
    z=identify(text,people or ())
    if not z:return
    ans,fired=apply(program,z)
    return dict(answer=ans,engine='roles_induced',kind='assignment',query=z['asked'],items=z['things'],participants=z['names'],
                premise='两个人各得一件物品',active=fired,steps=['在分配句中找到 '+z['person']+'、'+z['item'],'查询 '+z['asked'],'改变判断的条件 '+'、'.join(t[1] for t in fired)] )
