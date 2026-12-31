from induce import *
def incompatible(a,b,slots):
    p,t,x,y=slots[a];q,u,j,k=slots[b]
    # A noun alternating with 'person' as an actor is not interchangeable with an object.
    if min(x+y,j+k)<9:return False
    if max(t,u)>.255 and min(t,u)<.235 and max(p,q)>.405 and min(p,q)<.26:return True
    return abs(p-q)>.63
def build():
    slots=json.loads((store/'slots.json').read_text());links=json.loads((store/'links.json').read_text())
    groups={w:frozenset([w]) for w in links}
    rejected=set()
    for a,d in links.items():
        for b,v in d.items():
            if a<b and v[1]>.19 and incompatible(a,b,slots):rejected.add((a,b))
    def ok(u,v):return tuple(sorted([u,v])) not in rejected
    edges=sorted([(r[1],a,b) for a,d in links.items() for b,r in d.items() if a<b and r[1]>.485 and ok(a,b)],reverse=True)
    for s,a,b in edges:
        A=groups[a];B=groups[b]
        if A==B or len(A|B)>7:continue
        if not all(ok(u,v) and (same(u,v) or links[u].get(v,[0,0])[1]>.4) for u in A for v in B):continue
        for w in A|B:groups[w]=A|B
    clusters=sorted({tuple(sorted(g)) for g in groups.values() if len(g)>1},key=lambda l:(-len(l),l))
    dump('families',clusters);dump('blocked',sorted(rejected))
    print([g for g in clusters if set(g)&set('bike person chef airplane cyclist couch skateboard dog'.split())])
if __name__=='__main__':build()
