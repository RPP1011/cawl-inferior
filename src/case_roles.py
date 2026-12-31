"""If a taught construction no longer matches, align its semantic arguments to scene entities.
When the previous owner is unknown, relative role order is an explicit assumption, not proof.
"""
from __future__ import annotations
import itertools,re
from lexical_next import dissect,learn,tokenize,build,instantiate
from scene import World,Frame,union,key
from language import clauses,parse,query

def read(text,policy='context'):
    parts=dissect(text)
    if not parts:return
    demos,story,q=parts
    templates=[learn(*example) for example in demos]
    if not templates or not all(r and r[1]=='give' for r in templates):return
    lines=clauses(story)
    if len(lines)>60:return
    terms=set();humans=set();objects=set();frames={}
    for i,raw in enumerate(lines,1):
        facts,miss=parse([raw])
        for f in facts:
            if f.op not in ('at','inside','take','give'):continue
            frames.setdefault(i,[]).append(Frame(i,f.op,f.args,(i,)))
            a,b=f.args[:2]
            if f.op in ('at','inside'):terms.add(a);terms.add(b)
            if f.op=='inside' or f.op=='at' and re.search(r'\b(?:in|inside)\b',raw,re.I):objects.add(b)
            if f.op in ('take','give'):
                terms.update(f.args);humans.add(a);objects.add(b)
                if f.op=='give':humans.add(f.args[-1])
    w=World();notes=[]
    for i,raw in enumerate(lines,1):
        tok=tokenize(raw)
        candidates=[]
        for t in templates:
            pattern,op,roles=t
            direct=instantiate(build(t),raw,w,i)
            if direct:candidates.append((direct,'exact'));continue
            anchors=[x for x in pattern if not x.startswith('@') and len(x)>2]
            if not anchors or anchors[0] not in tok:continue
            recognised=[(j,x) for j,x in enumerate(tok) if x in terms]
            if len(recognised)!=3 or len({x for _,x in recognised})!=3:continue
            order=[x[1:] for x in pattern if x.startswith('@')]
            seq=[x for _,x in recognised]
            pos=dict(zip(order,seq))
            pairs=[]
            for a,b,c in itertools.permutations(seq):
                if b not in objects or a in objects or c in objects or b in humans:continue
                pairs.append((a,b,c))
            if not pairs:continue
            b=pairs[0][1];src,p=w.owner(b)
            if policy!='order' and src:
                pairs=[v for v in pairs if v[0]==src];method='owner'
            elif policy=='strict':continue
            else:
                pairs=[v for v in pairs if (seq.index(v[0])<seq.index(v[2]))==(order.index('source')<order.index('goal'))];method='order';p=()
            if len(pairs)==1:
                candidates.append((Frame(i,'give',pairs[0],union((i,),p)),method))
        if len(candidates)>1:return
        if candidates:
            f,method=candidates[0]
            for child,(parent,mode,why) in list(w.parent.items()):
                if parent==f.args[1] and mode=='place':w.set_edge(child,parent,'inside',why)
            w.apply(f);notes.append(dict(line=i,resolution=method))
        else:
            for f in frames.get(i,[]):w.apply(f)
    ask=query(q)
    if not ask or not notes or not any(z['resolution']!='exact' for z in notes):return
    result=w.resolve(*ask)
    if not result:return
    return dict(answer=result.value,engine='inferred_roles',kind=ask[0],state=w.snapshot(),support=result.proof,alignment=notes,
                steps=[e.render() for e in w.events]+[result.how],facts=[vars(e) for e in w.events],
                confidence='low' if any(z['resolution']=='order' for z in notes) else 'medium')
