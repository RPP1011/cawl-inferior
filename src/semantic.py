"""Read a user's text before consulting any proposed answer."""
import re,sys,json
import language,quantity_frame,storymath
def solve(text,detail=True):
    if not isinstance(text,str) or not text or len(text)>14000:return
    if re.search(r'\d|\b(?:how much|how many|cost|price|paid|money)\b|多少钱|多少[个元本支张]|几[个支本张]',text,re.I):
        qty=quantity_frame.read(text)
        if qty:return dict(qty,engine='quantity')
    world=language.read(text,detail)
    if world:return dict(world,engine='scene')
def previous(text):
    v=storymath.solve(text)
    if v:return dict(answer=v.split(' = ')[-1],engine='old',kind='arithmetic',steps=[v],confidence='low')
def standalone(text):
    return solve(text) or previous(text)
if __name__=='__main__':
    for line in sys.stdin:
        print(json.dumps(standalone(line.strip()),ensure_ascii=False),flush=True)
