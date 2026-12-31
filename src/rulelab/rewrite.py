"""An unweighted grammar learner. Literals, operator words, outputs and priority all come from examples."""
from collections import defaultdict,Counter
import itertools,json
def project(args,output):
    # Find all programs emitting the demonstrated string by reusing whole argument values.
    todo=[(0,())]
    while todo:
        pos,expr=todo.pop()
        if pos==len(output):
            if expr:yield expr
        elif len(expr)<12:
            for i,arg in enumerate(args):
                if arg and output[pos:pos+len(arg)]==arg:
                    todo.append((pos+len(arg),expr+(i,)))
def apply(expr,args):return tuple(x for i in expr for x in args[i])
def mark(expr):return ' '.join('$'+str(i+1) for i in expr)
JOIN='∅'
class Grammar:
    def __init__(self,examples,identity=()):
        rows=list(dict.fromkeys((tuple(x),tuple(y)) for x,y in examples))
        if not rows:raise ValueError('Need observations.')
        occurrences=defaultdict(list)
        for x,y in rows:
            for a in set(x):occurrences[a].append(set(y))
        self.lex={v:(v,) for v in identity}
        for v,ev in occurrences.items():
            both=set.intersection(*ev)
            if len(both)==1 and len(ev)>1 and v not in self.lex:self.lex[v]=tuple(both)
        for x,y in rows:
            if len(x)==1:self.lex[x[0]]=y
        # Identify markers that can accompany a known argument without changing its denotation.
        self.programs={};self.support={};self.priority={}
        ballots=defaultdict(list)
        for x,y in rows:
            vals=[self.lex[t] for t in x if t in self.lex]
            if not 1<=len(vals)<=2 or len(x)>7:continue
            # The literal parts before, between and after the argument spans form a construction.
            name=[];i=0
            for t in x:
                if t in self.lex:name.append(i);i+=1
                else:name.append(t)
            if len(name)==1:continue
            ballots[tuple(name)].append((vals,y))
        for name,examples in ballots.items():
            if len(name)<2:continue
            alternatives=None
            for a,y in examples:
                ps=set(project(a,y))
                alternatives=ps if alternatives is None else alternatives & ps
                if not alternatives:break
            if not alternatives:continue
            expr=min(alternatives,key=lambda z:(len(z),z))
            self.programs[name]=expr;self.support[name]=len(examples)
        # A word absent from all productive operators can denote the empty sequence.
        def simple(name):return name==(0,1) or sum(isinstance(x,str) for x in name)==1
        atoms=set(self.lex)
        productive=set()
        for name,z in self.programs.items():
            if simple(name) and (z!=(0,) or 1 in name):
                productive.update(t for t in name if isinstance(t,str))
        residue=set(occurrences)-atoms-productive
        self.silent=set()
        for token in residue:
            if any(x[0]==token for x,y in rows) and not any(x[-1]==token for x,y in rows):
                if all(not(0 in name and len(name)==2 and token in name) or z==(0,) for name,z in self.programs.items()):
                    self.silent.add(token)
        basic={name:z for name,z in self.programs.items() if simple(name) and all(s not in self.silent for s in name)}
        # Multiword operators survive only if their observations cannot be composed from short ones.
        self.programs=basic
        self.rank(rows)
        for name,examples in sorted(ballots.items(),key=lambda t:len(t[0])):
            if name in basic or len(examples)<2 or len(name)<3:continue
            if any(x in self.silent for x in name):continue
            if all(isinstance(x,int) or any(x in op for op in basic) for x in name):continue
            candidates=None
            for a,y in examples:
                p=set(project(a,y));candidates=p if candidates is None else candidates&p
                if not candidates:break
            if candidates:
                self.programs[name]=min(candidates,key=lambda a:(len(a),a));self.support[name]=len(examples)
        self.rank(rows)
    def pieces(self,x,variables=()):
        return [self.lex[t] if t in self.lex else (t,) if t in variables else () if t in self.silent else t for t in x]
    def actions(self,s):
        for n,z in self.programs.items():
            k=len(n)
            if k>len(s):continue
            for i in range(len(s)-k+1):
                a=[]
                for j,slot in enumerate(n):
                    e=s[i+j]
                    if isinstance(slot,int):
                        if not isinstance(e,tuple):break
                        a.append(e)
                    elif slot!=e:break
                else:
                    yield i,n,apply(z,a)
    def reduce(self,s,first=None,trace=None):
        while len(s)>1:
            matches=list(self.actions(s))
            if not matches:return
            i,n,a=first or max(matches,key=lambda t:(self.priority.get(t[1],0),len(t[1]),-t[0]))
            if trace is not None:trace.append(dict(pattern=n,program=self.programs[n],emits=a))
            first=None;s=s[:i]+[a]+s[i+len(n):]
            if len(a)>8192:return
        if s and isinstance(s[0],tuple):return s[0]
    def rank(self,rows):
        # Learn relative precedence from examples where competing reductions predict different outputs.
        votes=defaultdict(Counter)
        for x,y in rows:
            if len(x)>5:continue
            s=self.pieces(x)
            acts=list(self.actions(s))
            if len(acts)!=2 or acts[0][1]==acts[1][1]:continue
            a,b=acts
            p,q=self.reduce(s,a),self.reduce(s,b)
            if (p==y)==(q==y):continue
            if q==y:a,b=b,a
            votes[a[1]][b[1]]+=1
        self.priority={op:0 for op in self.programs}
        self.wins={}
        for a in self.programs:
            for b in self.programs:
                if votes[a][b]>votes[b][a]:
                    self.wins[a,b]=votes[a][b]-votes[b][a]
        for _ in self.programs:
            for a,b in self.wins:self.priority[a]=max(self.priority[a],self.priority[b]+1)
    def predict(self,x,variables=(),trace=None):
        if not 1<=len(x)<=120:return
        return self.reduce(self.pieces(x,variables),trace=trace)
    def report(self):
        return dict(lex=self.lex,silent=sorted(self.silent),operators=[dict(pattern=n,expression=mark(e),examples=self.support[n],priority=self.priority[n]) for n,e in self.programs.items()])
