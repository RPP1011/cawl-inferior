"""A small, inspectable situation model. The parser emits facts. The interpreter knows no prose or task names."""
from __future__ import annotations
from dataclasses import dataclass,asdict
import re,collections,functools,itertools
from collections import defaultdict,deque

def key(s):
    s=re.sub(r'^(?:(?:the|a|an|some|their|his|her|my|our|this|that)\s+)+','',s.lower().strip(' \t\r\n.,!?;:。！？；，"“”'))
    return re.sub(r'\s+',' ',s).strip()
def singular(s):
    s=key(s)
    return {'mice':'mouse','wolves':'wolf','geese':'goose','children':'child','sheep':'sheep','fish':'fish'}.get(s,s[:-1] if s.endswith('s') and not s.endswith(('is','us','ss')) else s)
def union(*rows):return tuple(sorted(set(itertools.chain.from_iterable(rows))))
@dataclass(frozen=True)
class Frame:
    line:int
    op:str
    args:tuple
    origins:tuple
    def render(self):
        return f'{self.op}(' + ', '.join(self.args)+')'
@dataclass(frozen=True)
class Answer:
    value:str
    proof:tuple
    how:str
    reliability:str='high'

DIR={'north':(0,1),'east':(1,0),'south':(0,-1),'west':(-1,0),'left':(-1,0),'right':(1,0),'above':(0,1),'below':(0,-1),'under':(0,-1),'over':(0,1)}
STEP={(0,1):'n',(0,-1):'s',(1,0):'e',(-1,0):'w'}
DIM={
  'size':('bigger larger wider greater biggest largest widest','smaller tinier smallest tiniest'),
  'height':('higher taller tallest highest','shorter lower shortest lowest'),
  'age':('older oldest elder eldest','younger youngest'),
  'time':('later after last latest slower slowest','earlier before first earliest faster fastest'),
  'price':('pricier costlier more_expensive priciest most_expensive','cheaper less_expensive cheapest least_expensive'),
  'mass':('heavier heaviest','lighter lightest'),
  'score':('more greater most higher highest better best','less fewer fewest least worse worst lower lowest'),
  'order':('behind following','ahead_of preceding'),
}
AX={}
for axis,groups in DIM.items():
    for sign,group in zip((1,-1),groups):
        for word in group.split():AX.setdefault(word.replace('_',' '),(axis,sign))
# No story-specific entity names. Gender-neutral co-reference uses the last salient subject.
SENSE={'tired':'bedroom','sleepy':'bedroom','hungry':'kitchen','thirsty':'kitchen','bored':'garden','cold':'fireplace'}
class World:
    def __init__(self,follow=True):
        self.parent={};self.inventory=defaultdict(set);self.trail=defaultdict(list)
        self.block={};self.either={};self.handoffs=[];self.moves=[];self.follow=follow
        self.spatial=defaultdict(list);self.ranks=defaultdict(lambda:defaultdict(list))
        self.props=defaultdict(dict);self.typ={};self.fear={};self.need={};self.events=[];self.agents=set()
    def root(self,x):
        # Resolve transitive containment and keep the original support of each edge.
        p=();visited=set()
        while x in self.parent:
            if x in visited:return None,()
            visited.add(x)
            x,t,why=self.parent[x];p=union(p,why)
            if t=='place':return x,p
        return None,p
    def set_edge(self,x,at,what,p):
        if x==at:return
        if x in self.parent:
            self.inventory[self.parent[x][0]].discard(x)
        self.parent[x]=(at,what,p)
        if what!='place':self.inventory[at].add(x)
        self.either.pop(x,None)
        self.block.pop((x,at),None)
        scan=[x];seen=set()
        while scan:
            obj=scan.pop()
            if obj in seen:continue
            seen.add(obj)
            if self.follow:scan.extend(self.inventory[obj])
            loc,why=self.root(obj);t=self.trail[obj]
            if loc is not None and (not t or t[-1][0]!=loc):t.append((loc,why))
    def owner(self,x,immediate=False):
        why=();seen=set()
        while x in self.parent and x not in seen:
            seen.add(x)
            at,t,p=self.parent[x];why=union(why,p)
            if t=='place':break
            if t=='hold' or immediate:return at,why
            x=at
        return None,why
    def apply(self,f):
        self.events.append(f);op=f.op;p=f.origins;a=f.args;x=a[0];y=a[1] if len(a)>1 else ''
        if op=='at':
            self.set_edge(x,y,'place',p);self.moves.append((x,y,p))
        elif op=='not_at':
            self.block[x,y]=p
            if self.root(x)[0]==y:self.parent.pop(x,None)
            if x in self.either and y in self.either[x][0]:
                old,why=self.either[x];rem=old-{y}
                if len(rem)==1:self.set_edge(x,next(iter(rem)),'place',union(p,why))
        elif op=='either':
            self.either[x]=(set(a[1:]),p);self.parent.pop(x,None)
        elif op=='take':
            self.agents.add(x)
            self.set_edge(y,x,'hold',p)
        elif op=='inside':
            self.set_edge(x,y,'inside',p)
        elif op=='put':
            z=a[2];self.set_edge(y,z,'inside' if z in self.parent or z in self.inventory or re.search(r'bag|box|pocket|pack|case|basket|drawer|包|箱|盒|袋',z) else 'place',p)
        elif op=='drop':
            loc,why=self.root(x)
            self.inventory[x].discard(y);self.parent.pop(y,None)
            if loc:self.set_edge(y,loc,'place',union(p,why))
        elif op=='give':
            z=a[2];self.agents.update((x,z));self.handoffs.append((x,y,z,p));self.set_edge(y,z,'hold',p)
        elif op=='dir':
            dx,dy=DIR[a[2]]
            self.spatial[y].append((x,(dx,dy),p));self.spatial[x].append((y,(-dx,-dy),p))
        elif op=='gt':
            graph=self.ranks[a[2]];graph[x].append((y,p));graph[y]
        elif op=='isa':self.typ[x]=(y,p)
        elif op=='afraid':self.fear[x]=(y,p)
        elif op=='need':self.need[x]=(y,p)
        elif op=='prop':self.props[x][a[2]]=(y,p)
    def walk(self,x,y):
        todo=deque([(x,(),(0,0),())]);seen={x}
        while todo:
            v,path,(a,b),p=todo.popleft()
            if v==y:return path,(a,b),p
            for nxt,(dx,dy),pr in self.spatial.get(v,()):
                if nxt in seen:continue
                seen.add(nxt)
                todo.append((nxt,path+(STEP[dx,dy],),(a+dx,b+dy),union(p,pr)))
    @staticmethod
    def prove(graph,x,y):
        todo=deque([(x,())]);seen={x}
        while todo:
            v,p=todo.popleft()
            if v==y:return p
            for nxt,why in graph.get(v,()):
                if nxt in seen:continue
                seen.add(nxt);todo.append((nxt,union(p,why)))
    def resolve(self,op,*args):
        x,y,z=(args+('','',''))[:3]
        def reply(v,p,how,rel='high'):
            if v is not None:return Answer(str(v),tuple(p),how,rel)
        if op=='where':
            loc,p=self.root(x)
            if loc is not None:return reply(loc,p,'沿着物品、持有人和地点的关系，查到最后的位置。')
            if x in self.either:return reply('maybe',self.either[x][1],'原文给了几个可能地点。','medium')
            if x in self.parent:
                loc,p=self.owner(x,True);return reply(loc,p,'只能确定直接的持有人或容器。','medium')
        elif op=='when':
            track=self.trail[x]
            for i in range(len(track)-1,-1,-1):
                if track[i][0]!=y:continue
                j=i+(1 if z=='after' else -1)
                if 0<=j<len(track):return reply(track[j][0],union(track[i][1],track[j][1]),'按发生先后追踪位置，回查相邻的一次变化。')
        elif op=='present':
            if x in self.either:
                opts,p=self.either[x]
                return reply('maybe' if y in opts else 'no',p,'保留所有可能地点，区分确定、可能与排除。')
            if (x,y) in self.block:return reply('no',self.block[x,y],'这个位置已被排除。')
            loc,p=self.root(x)
            if loc:return reply('yes' if loc==y else 'no',p,'对照最后确定的位置。')
        elif op in ('owner','container'):
            who,p=self.owner(x,op=='container');return reply(who,p,'沿包含关系查找当前持有人或容器。')
        elif op=='has':
            who,p=self.owner(y)
            if who:return reply('yes' if who==x else 'no',p,'检查现在的归属。')
        elif op in ('count','list'):
            objects=sorted(self.inventory[x])
            p=union(*(f.origins for f in self.events if f.op in ('take','give','drop','put') and x in f.args))
            return reply(str(len(objects)) if op=='count' else ','.join(objects) or 'nothing',p,'逐次应用拿起、转交、放下，清点当前持有的物品。')
        elif op=='transfer':
            for s,obj,dest,p in reversed(self.handoffs):
                if all(not k or val==k for k,val in zip(args[:3],(s,obj,dest))):
                    return reply((s,obj,dest)[int(args[3])],p,'查找符合条件的最近一次交接。')
        elif op in ('affect','route'):
            result=self.walk(x,y)
            if result:
                path,(dx,dy),p=result
                if op=='route':return reply(','.join(path),p,'沿房间连接关系找最短路线。')
                u,v=DIR[z];return reply('yes' if u*dx+v*dy>0 else 'no',p,'叠加相对位移，再判断要求的方向。')
        elif op=='neighbour':
            result=[(t,p) for t,d,p in self.spatial[x] if d==DIR[y]]
            if len(result)==1:return reply(*result[0],'按指定方向读取相邻位置。')
        elif op in ('larger','winner','rank'):
            axis,polarity=x,int(y);graph=self.ranks.get(axis,{})
            if not graph:return
            if op=='larger':
                u,v=(z,args[3]) if polarity==1 else (args[3],z)
                a,b=self.prove(graph,u,v),self.prove(graph,v,u)
                if (a is None)!=(b is None):return reply('yes' if a else 'no',a or b,'用关系的方向和传递性作比较。')
            else:
                group=list(args[2:]) or list(graph);valid=[]
                for el in group:
                    if el not in graph:continue
                    facts=[self.prove(graph,*((el,k) if polarity>0 else (k,el))) for k in group if k!=el]
                    if facts and all(facts):valid.append((el,union(*facts)))
                if len(valid)==1:return reply(*valid[0],'只选能与其余每一项比较且全部符合要求的对象。')
        elif op=='fear':
            category,p=self.typ.get(x,(x,()))
            v,why=self.fear.get(category,(None,()))
            return reply(v,union(p,why),'把同类共有的关系应用到个体。')
        elif op=='attribute':
            if y in self.props[x]:return reply(*self.props[x][y],'读取明确属性。')
            if x not in self.typ:return
            cat,p=self.typ[x];options=defaultdict(list)
            for e,(group,v) in self.typ.items():
                if cat==group and y in self.props[e]:
                    val,t=self.props[e][y];options[val].append(union(p,v,t))
            if options and sum(len(v)==max(map(len,options.values())) for v in options.values())==1:
                val=max(options,key=lambda k:len(options[k]));return reply(val,union(*options[val]),'从同类已知个体归纳属性，随新证据可修正。','medium')
        elif op in ('why','destination') and x in self.need:
            need,p=self.need[x]
            return reply(SENSE.get(need) if op=='destination' else need,p,'按已陈述的需求查找可能的目的地或动机。','medium')
    def snapshot(self):
        return dict(location={k:self.root(k)[0] for k in self.parent if self.root(k)[0]},holder={k:self.owner(k)[0] for k in self.parent if self.owner(k)[0]},inside={k:v for k,(v,t,_) in self.parent.items() if t=='inside'},possible={k:sorted(a) for k,(a,p) in self.either.items()})
