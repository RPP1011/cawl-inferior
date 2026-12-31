"""Single offline text interface. No task name, id, expected answer or options enter solve()."""
import re,json
from pathlib import Path
from functools import lru_cache
from . import roles,projection,amount,relations
import comprehend,language,semantic
from scene import Frame,World,key,union
@lru_cache(None)
def known_roles():
    return json.loads(Path(__file__).with_name('role_adapted.json').read_text())['program']
def inspect_pair(text,examples=None):
    s,trace=projection.simplify(text,examples)
    if not trace and 'other' not in s and 'remaining' not in s:return
    # Rewrite a generic cloze as a question and restore omitted role information in coordinated clauses.
    q=re.sub(r'(?i)(?:the )?([\w-]+) is (?:now |currently )?(?:with|held by|in the hands of)\s*[?.]*$',
             r'Who has the \1?',s)
    q=re.sub(r'(?i)\b(?:originally|at first|first|next|later|subsequently|then),? +','',q)
    q=re.sub(r'(?i)\b(?:held|owned|carried) (an? |the )',r'had \1',q)
    q=re.sub(r'(?i)\b(?:remaining|second|other|last) (?:object|thing|item|one)\b','other item',q)
    q=re.sub(r"(?i)([\w-]+) (?:gave|handed) (.+?) to ([\w-]+) and (the other item) to ([\w-]+)",r'\1 gave \2 to \3. \1 gave \4 to \5',q)
    q=re.sub(r"(?i)([\w-]+) (?:gave|handed) ([\w-]+) (the [\w-]+) and ([\w-]+) (the other item)",r'\1 gave \2 \3. \1 gave \4 \5',q)
    if re.search(r'(?i)\b(?:originally|at first)\b',s):
        lines=language.clauses(q)
        if len(lines)>1:lines[:-1]=sorted(lines[:-1],key=lambda l:0 if ' had ' in l else 1);q='. '.join(lines)+'?'
    z=comprehend.interpret(q)
    if z and z.get('answer') and (trace or q!=s):return dict(z,rewrites=trace,reduced=q)
def solve(text,detail=True):
    if not isinstance(text,str) or len(text)>14000 or not text.strip():return
    if len(text)<1600 and not re.search(r'[一-鿿]',text):
        if re.search(r'\b(?:one|apiece|each|between)\b',text,re.I):
            paired=roles.respond(text,known_roles())
            if paired:return paired
        if re.search(r'\b(?:than|not|rather|instead|opposed|in place|remaining|other)\b',text,re.I):
            if pair:=inspect_pair(text):return pair
        a=amount.analyze(text)
        if a:
            v=comprehend.interpret(text,detail)
            if v and v.get('engine')=='quantity' and v.get('confidence')=='high':
                if v.get('kind') in ('inventory','price','comparison') and not 'q_delta' in a['features']:return v
                if v.get('kind')=='rate' and any(f.get('op')=='count' for f in v.get('facts',[])) and not a['features']&{'q_delta','q_final','q_startpos'}:return v
            if res:=relations.solve(a,detail):return res
    return comprehend.interpret(text,detail) or semantic.previous(text)
