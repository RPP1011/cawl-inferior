"""Route by language form only. The locked first evaluation remains in engine.py."""
from . import engine,grounding,amount
import re,comprehend,storymath
def needs_rational_units(text,a):
    # The simple relation engine sees digit spans. Check its inventory against
    # rational, word-form and unit-aware mentions before committing to it.
    try:
        s=storymath.normalize(text)
        ms=storymath.mentions(s)
    except (ArithmeticError,ValueError,OverflowError):return True
    if any(m.part or m.percent or m.factor for m in ms):return True
    if tuple(m.value.v for m in ms)!=a['v']:return True
    units={m.unit for m in ms}
    if len(units & set(storymath._TIME))>1:return True
    if re.search(r'\b(?:quadruple[ds]?|times as|times more|times faster|conver(?:t|sion)|per cent|percent|ratio)\b',s):return True
    return False
def solve(text,detail=True):
    if not isinstance(text,str) or not text.strip() or len(text)>14000:return
    if re.search(r'(?i)\b(?:is|was|are|were) (?:not|no longer) (?:at|in|on)\b',text) and not re.search(r'(?i)\b(?:but|instead|rather)\b',text):
        out=comprehend.interpret(text,detail)
        if out and out.get('kind')=='present':return out
    if len(text)<1400 and not re.search(r'[一-鿿]',text):
        a=amount.analyze(text)
        if a and needs_rational_units(text,a):
            old=comprehend.standalone(text)
            if old and old.get('answer') is not None and old.get('kind') in ('arithmetic','amount','inventory','price','rate','comparison','quantity'):
                return old
        if a and (v:=grounding.arithmetic(a)):return v
        if not a and re.search(r'\b(?:who|where|which|whose|what)\b',text,re.I):
            if v:=grounding.track(text):return v
    return engine.solve(text,detail)
def compare(story,question,remove=()):
    if not isinstance(story,list) or not all(isinstance(s,str) for s in story):raise ValueError("Expected a list of statements")
    if not isinstance(question,str) or any(type(i)!=int or not 1<=i<=len(story) for i in remove):raise ValueError("Check question and 1-based indices")
    def run(ex):return solve('\n'.join([v for i,v in enumerate(story,1) if i not in ex]+[question])) or dict(answer=None)
    a=run([]);b=run(remove)
    return dict(original=a,changed=b,different=a['answer']!=b['answer'])
