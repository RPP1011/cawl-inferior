"""JSONL entry point for standalone CPU inference. No evaluation files or model imports."""
import sys,json
from .memory import get,Memory,families,blocked
from .words import words
from .extension import solve,topic
from .reader import answer,old
from .relations import infer,equivalent
from .neighborhood import apply
from .similarity import similarity
from rulelab import unified
MODES={k:Memory(k) for k in ('full','bare','wiki','scenes','assoc')}
def require(test):
    if not test:raise ValueError('请检查输入格式和长度。')
def text(s,n=1600):
    require(isinstance(s,str) and 0<len(s.strip())<=n);return s.strip()
def dispatch(d):
    require(isinstance(d,dict))
    mode=d.get('mode','full')
    require(isinstance(mode,str) and mode in MODES)
    m=MODES[mode]
    if 'words' in d:
        terms=d['words'];require(isinstance(terms,list) and len(terms)==2)
        x,y=(text(t,80).lower() for t in terms)
        require(words(x)==[x] and words(y)==[y])
        h=m.explain(x,y);u,v=h['caption_forms']
        h.update(topic=topic(x,y) if m.wiki else 0,slots=[get('slots').get(a) for a in [x,y]],
                 groups=[families().get(a) for a in [x,y]],blocked=bool(u and tuple(sorted([u,v])) in blocked()))
        return h
    if 'premise' in d:
        r=infer(text(d['premise']),text(d['hypothesis']),m)
        return dict(r,label=['entailment','neutral','contradiction'][r['pred']])
    if 'left' in d:
        a,b=text(d['left']),text(d['right'])
        return dict(equivalent=equivalent(a,b,m),lexical=similarity(a,b,m,False),experimental=similarity(a,b,m,True))
    s=text(d.get('question',d.get('scene')))
    o=d.get('choices')
    require(isinstance(o,list) and 2<=len(o)<=12)
    o=[text(t,450) for t in o]
    require(len(set(t.casefold() for t in o))==len(o))
    memo={}
    if 'groups' in d:
        gs=d['groups']
        require(isinstance(gs,list) and 1<=len(gs)<=32 and len(words(s))<=100)
        for group in gs:
            require(isinstance(group,list) and 2<=len(group)<=8)
            for v in group:text(v,380)
        memo=apply(gs,s)
        s=memo['rewrite']
    if 'question' in d:
        r=answer(s,o,m,old(s)) if d.get('version')=='first' else solve(s,o,m)
    else:
        v=m.rank_scene(s,o);sc=[p for p,_ in v]
        i=sc.index(max(sc))
        r=dict(pred=i,answer=o[i],reason='scene',scores=sc,evidence=v[i][1])
    return dict(r,**memo,tied=[o[i] for i,v in enumerate(r['scores']) if v==max(r['scores'])])
def response(d):
    try:return dispatch(d)
    except FileNotFoundError:
        return dict(error="Build the optional semantic tables first. See docs/resources.md.")
    except (KeyError,IndexError,ValueError,TypeError,ArithmeticError,RecursionError) as e:
        return dict(error=str(e))
def main():
    for line in sys.stdin:
        try:r=response(json.loads(line))
        except (ValueError,RecursionError):r=dict(error='请输入一行 JSON。')
        print(json.dumps(r,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
