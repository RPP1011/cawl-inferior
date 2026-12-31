"""Text-only entry point for the live demonstration. Use reader.py to replay the third blind run."""
import re,sys,json,reader,semantic,constraints,case_roles
def interpret(text,detail=True):
    if not isinstance(text,str) or not text.strip() or len(text)>14000:return
    primary=reader.interpret(text,detail)
    if primary and primary.get('engine')=='learn' and primary.get('missing'):
        aligned=case_roles.read(text,'strict')
        if aligned:return aligned
        if not primary.get('applied'):return
    if not primary and re.match(r'(?i)\s*(?:before|之前)\s*[:：]',text):return case_roles.read(text,'strict')
    if primary and primary['kind'] in ('when','count','list','quantity','route','destination','why','attribute','present','larger','neighbour','affect','fear','transfer') and primary.get('engine')=='scene':return primary
    if not primary or primary.get('engine') in ('binding','scene','roles'):
        v=constraints.read(text)
        if v and (v['method']!='nested' or not primary or primary.get('confidence')!='high' or not primary.get('answer') or ' ' in str(primary['answer'])):return v
    return primary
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
