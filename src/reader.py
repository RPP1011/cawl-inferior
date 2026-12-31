"""Unified symbolic reader. Solvers receive only one story and its question."""
import re,sys,json
import language,bind,understand,semantic,lexical_next,quantity_next,discourse
REFER=r'\b(?:other|remaining|leftover|rest|it|them|that one|one of|own|whatever|both|emptied|containing|unpacked|poured|received|borrowed|gave back|took out|sent|kept|handed back|passed it|delivered|containing|packed|put|left in|placed|brought|inside|swapped|exchanged|zipped|coat|tucked|stowed|with the|held|pocket|was taken|traded|was given|handed to|took home|took the)\b|(?:另|剩下|其余|[、和].{1,10}给)'
def interpret(text,detail=True):
    if not isinstance(text,str) or not text.strip() or len(text)>14000:return
    text=text.strip()
    if re.match(r'(?i)(before|之前)\s*[:：]',text):return lexical_next.read(text)
    quantity=bool(re.search(understand.COUNT,text,re.I))
    if quantity:
        if v:=quantity_next.read(text):return dict(v,engine='quantity')
    primary=language.read(text,detail)
    zh=re.search('[一-鿿]',text)
    related=re.search(REFER,text,re.I)
    if primary and primary['kind'] in ('when','count','list','route','destination','why','attribute','present','larger','neighbour','affect','fear'):return dict(primary,engine='scene')
    if len(text)<1800:
        if not zh and re.search(r'\b(?:who|what|which|among|whose)\b',text,re.I):
            if v:=discourse.order_answer(text):return v
        if related and (not zh or re.search('另|剩下|其余|[、和].{1,10}给',text)):
            if v:=bind.read(text):return v
        if not zh and (not primary or primary['missing'] or re.search(r"[,]|’s|'s| (?:while|who|and (?:gave|passed|took|handed)) ",text,re.I)):
            if v:=discourse.event_answer(text):return v
            if not primary:
                if v:=bind.read(text):return v
    if primary:return dict(primary,engine='scene')
def standalone(text):return interpret(text) or semantic.previous(text)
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
