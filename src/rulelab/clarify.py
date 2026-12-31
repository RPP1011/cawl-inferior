"""Construct a distinct witness for an unresolved binary order decision."""
from itertools import permutations
from .rewrite import Grammar
def probe(grammar,tokens,observed):
    if not 3<=len(tokens)<=5:return
    pieces=grammar.pieces(tokens)
    moves=list(grammar.actions(pieces))
    if len(moves)!=2:return
    i,j=moves
    if i[1]==j[1] or grammar.priority[i[1]]!=grammar.priority[j[1]]:return
    left,right=(grammar.reduce(pieces,a) for a in moves)
    if left is None or right is None or left==right:return
    slots=list(dict.fromkeys(t for t in tokens if t in grammar.lex))
    if not 1<=len(slots)<=2:return
    vocab=sorted(grammar.lex,key=lambda t:(t in slots,len(grammar.lex[t]),t))[:12]
    seen={x for x,y in observed}
    for values in permutations(vocab,len(slots)):
        mapping=dict(zip(slots,values))
        candidate=tuple(mapping.get(t,t) for t in tokens)
        if candidate in seen or candidate==tuple(tokens):continue
        s=grammar.pieces(candidate)
        acts=list(grammar.actions(s))
        if [m[1] for m in acts]!=[m[1] for m in moves]:continue
        outs=[grammar.reduce(s,a) for a in acts]
        if any(not v or len(v)>40 for v in outs) or outs[0]==outs[1]:continue
        # Each possible reply must yield a different, consistent answer on the original request.
        choices=[]
        for target,answer in zip(outs,[left,right]):
            if len(observed)>=180:break
            g=Grammar(list(observed)+[(candidate,target)])
            if g.predict(tokens)!=answer or g.predict(candidate)!=target:break
            if not all(g.predict(x)==y for x,y in observed):break
            choices.append(' '.join(target))
        if len(choices)==2:return dict(prompt=' '.join(candidate),choices=choices)
