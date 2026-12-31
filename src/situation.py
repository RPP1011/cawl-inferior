"""Replay the same timeline under a query boundary. Reference lookup is local to that prefix."""
from scene import World,Frame,Answer,union

def execute(rows,ask,until=None,*,advanced=True):
    w=World();missing=[];bindings=[]
    for t,op,*args in rows:
        if until is not None:
            if not advanced:return
            if t>until:continue
        why=(t,)
        for i,x in enumerate(args):
            if isinstance(x,str) and x.startswith('@'):
                if not advanced:return
                attr,value=x[1:].split('=',1)
                matches=[k for k,fields in w.props.items() if fields.get(attr,(None,))[0]==value]
                bindings.append(dict(line=t,description=x,possible=matches))
                if len(matches)!=1:return
                args[i]=matches[0];why=union(why,w.props[args[i]][attr][1])
        if op=='return':
            if not advanced:return
            dest,obj=args
            owner,p=w.owner(obj)
            if not owner:return
            op='give';args=[owner,obj,dest];why=union(why,p)
        w.apply(Frame(t,op,tuple(args),why))
    if ask[0]=='list' and len(w.inventory.get(ask[1],()))!=1:return
    a=w.resolve(*ask)
    if not a:return
    return dict(answer=a.value,kind=ask[0],engine='timeline',confidence=a.reliability,query=ask,until=until,support=a.proof,state=w.snapshot(),choices=bindings,
                steps=[e.render() for e in w.events if e.line in a.proof]+[a.how],facts=[vars(e) for e in w.events])
