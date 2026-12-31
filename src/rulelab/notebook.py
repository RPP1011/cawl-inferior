"""Persistent-in-session, human-teachable rewrite rules. No generated code is executed."""
from __future__ import annotations
from .rewrite import Grammar,mark
from .clarify import probe
from .elicitation import questions
from . import roles,unified,projection
import json,re
class Notebook:
    def __init__(self):
        self.examples=[];self.g=None;self._stream=None;self._asked=0;self.program=unified.engine.known_roles()
    def teach(self,items,extend=False):
        if not isinstance(items,list) or not items or len(items)>160:raise ValueError('请提供1到160组示范。')
        examples=list(self.examples) if extend else []
        for row in items:
            if not isinstance(row,(list,tuple)) or len(row)!=2 or not all(isinstance(x,str) and 1<=len(x.split())<=40 and len(x)<480 for x in row):raise ValueError('每条示范用两个字符串表示输入和结果。')
            u,v=(tuple(x.split()) for x in row)
            if any(a==u and b!=v for a,b in examples):raise ValueError('同一条指令有两种结果。请先确定它的含义。')
            if (u,v) not in examples:examples.append((u,v))
        if len(examples)>180:raise ValueError('示范超过180组。')
        g=Grammar(examples)
        errors=[dict(input=' '.join(x),expected=' '.join(y),predicted=' '.join(g.predict(x) or ())) for x,y in examples if g.predict(x)!=y]
        if not errors:self.g=g;self.examples=examples
        return dict(accepted=not errors,examples=len(examples),grammar=g.report(),conflicts=errors[:3])
    def predict(self,x):
        if not isinstance(x,str) or len(x)>1200:raise ValueError('请输入一条简短的指令。')
        if not self.g:raise ValueError('先输入示范。')
        trace=[];v=self.g.predict(x.split(),trace=trace);ok=v is not None
        clarification=probe(self.g,x.split(),self.examples) if ok else None
        if clarification:
            return dict(answer=None,source='grammar',known=False,trace=[],clarify=clarification)
        return dict(answer=' '.join(v) if ok else None,source='grammar',known=ok,trace=trace)
    def interview(self,d):
        if 'pool' in d:
            rows=d['pool']
            if not isinstance(rows,list) or not 1<=len(rows)<=512 or not all(isinstance(q,str) and 1<=len(q.split())<=5 and len(q)<=128 for q in rows):
                raise ValueError('请提供1至512条短指令，每条最多5个词。')
            self._stream=questions([tuple(x.split()) for x in rows])
            self._asked=0
            reply=None
        else:
            if self._stream is None:raise ValueError('先传入候选指令 pool。')
            s=d.get('reply')
            if not isinstance(s,str) or len(s)>479 or not 1<=len(s.split())<=40:
                raise ValueError('每条示范结果需要1至40个词。')
            reply=tuple(s.split())
            self._asked+=1
        try:
            q=self._stream.send(reply)
        except StopIteration as end:
            self._stream=None
            _,log=end.value
            learned=self.teach([[e['prompt'],e['reply']] for e in log])
            return dict(done=True,received=self._asked,**learned)
        return dict(done=False,received=self._asked,ask=' '.join(q))
    def submit(self,d):
        if not isinstance(d,dict):raise ValueError('Expected a request object')
        if d.get('reset'):self.__init__()
        if 'pool' in d or 'reply' in d:return self.interview(d)
        if 'teach' in d:
            self._stream=None
            out=self.teach(d['teach'],d.get('extend',False))
            if 'run' in d and out['accepted']:out.update(self.predict(d['run']))
            return out
        if 'run' in d:return self.predict(d['run'])
        if 'explain' in d:
            q=d['explain']
            if not isinstance(q,str) or len(q)>1800:raise ValueError('每次最多输入1800个字符。')
            return unified.solve(q) or dict(answer=None)
        if 'select' in d:
            if not isinstance(d['select'],str) or len(d['select'])>160:return dict(answer=None)
            ex=d.get('phrases',projection.SAMPLES)
            if not isinstance(ex,list) or len(ex)>32 or not all(isinstance(r,(list,tuple)) and len(r)==2 and all(isinstance(s,str) and len(s)<=100 for s in r) for r in ex):raise ValueError('请用输入、答案两列示范。')
            return projection.exact(d['select'],projection.patterns(ex)) or dict(answer=None)
        if 'stories' in d:
            if not isinstance(d['stories'],list) or not 1<=len(d['stories'])<=128:raise ValueError('请给出两人各分得一件物品的示范。')
            pairs=[]
            for text,y in d['stories']:
                if not isinstance(text,str) or not isinstance(y,str) or len(text)>900:raise ValueError('请缩短示范。')
                z=roles.identify(text)
                if not z or y.lower() not in z['names']:raise ValueError('有一条示范无法定位两件物品和两位接收人。')
                pairs.append((z,y.lower()))
            opts=roles.learn(pairs);final,log=roles.interventions(opts,pairs)
            if len(final)==1:self.program=final[0]
            return dict(accepted=len(final)==1,programs=final[:5],before=len(opts),after=len(final),interventions=log)
        if 'assignment' in d:
            if not isinstance(d['assignment'],str) or len(d['assignment'])>1200:raise ValueError('请给出一个简短的分配故事。')
            return roles.respond(d['assignment'],self.program) or dict(answer=None)
        if d.get('reset'):return dict(reset=True)
        raise ValueError('可使用 pool、reply、teach、run、explain、select、stories 或 assignment。')
SAMPLE=[['蓝','B'],['红','R'],['白','W'],['红 两次','R R'],['蓝 两次','B B'],['蓝 接着 红','B R'],['红 接着 蓝','R B'],['蓝 之前 红','R B'],['红 之前 蓝','B R'],['红 之前 蓝 两次','B B R']]
STORY='Liam had a violin and a drum. Mia and Noel received one each. Mia did not get the drum. The audience applauded. Mia and Noel swapped their belongings. Who finally has the drum?'
if __name__=='__main__':
    import sys
    app=Notebook()
    for ln in sys.stdin:
        try:out=app.submit(json.loads(ln))
        except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,AttributeError) as e:out=dict(error=str(e))
        print(json.dumps(out,ensure_ascii=False),flush=True)
