"""Use plain text only. All solvers and fallback arithmetic are symbolic."""
from __future__ import annotations
import re,json,sys
import language,quantity_next,lexical_next,discourse,semantic
COUNT=r'\d|\b(?:how much|how many|cost|price|paid|money|spent|total|number|charge|amount|remaining|dollars|euros|coins|sum|altogether|each|per)\b|多少钱|多少[个元本支张]|几[个支本张]'
def interpret(text,detail=True):
    if not isinstance(text,str) or not text.strip() or len(text)>14000:return
    text=text.strip()
    if re.match(r'(?i)(before|之前)\s*[:：]',text):return lexical_next.read(text)
    if re.search(COUNT,text,re.I):
        if out:=quantity_next.read(text):return dict(out,engine='quantity')
    if not re.search('[一-鿿]',text):
        if len(text)<1500 and re.search(r'\b(?:who|which|what|whose|among)\b',text,re.I):
            if v:=discourse.order_answer(text):return v
        if len(text)<1800 and re.search(r'\b(?:who|what|which|where)\b',text,re.I):
            if v:=discourse.event_answer(text):return v
    if v:=language.read(text,detail):return dict(v,engine='scene')
def standalone(text):
    return interpret(text) or semantic.previous(text)
def compare(story,question,remove=()):
    if not isinstance(story,list) or not all(isinstance(s,str) for s in story):raise ValueError("Expected a list of statements")
    if not isinstance(question,str) or any(type(i)!=int or not 1<=i<=len(story) for i in remove):raise ValueError("Check question and 1-based indices")
    def run(ex):
        s='\n'.join([v for i,v in enumerate(story,1) if i not in ex]+[question])
        return standalone(s) or dict(answer=None)
    a=run([]);b=run(remove)
    return dict(original=a,changed=b,different=a['answer']!=b['answer'])
if __name__=='__main__':
    for s in sys.stdin:
        print(json.dumps(standalone(s.strip().replace('\\n','\n')),ensure_ascii=False),flush=True)
