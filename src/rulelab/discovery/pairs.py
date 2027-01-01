"""Views of aligned values or key/count pairs, with typed map and reduce operations."""
import operator
import statistics

from rulelab.flow.expression import Expr, Flow
from rulelab.relational.algebra import NUMBER, TEXT, Type, element, seq
from rulelab.relational.domains import Grouping
from rulelab.composition import apply, arguments, item, pipeline, primitive, signature
from rulelab.discovery.terms import Proposal


def pairs(s,args):
    if s.n==2:
        yield 'align',Expr('align',args),s.score('each|element|correspond|pair|position')
    if s.n!=1:
        return
    yield 'neighbors',Grouping('windows',2).bind(args),s.score('neighbor|consecutive|adjacent')
    t = element(args[0].type)
    mirror = primitive('reflect',args,'list(zip(@0[:len(@0)//2], reversed(@0)))',
                       lambda a:list(zip(a[:len(a)//2],reversed(a))),seq(Type('record',(t,t))))
    yield 'reflect',mirror,s.score('palindrom|mirror|backward|symmetr')
    for offset,start in ((0,0),(0,1),(1,1)):
        positions = primitive('position',args,f'list(enumerate(@0[{offset}:], {start}))',
            lambda a,k=offset,i=start:list(enumerate(a[k:],i)),seq(Type('record',(NUMBER,t))))
        yield 'position',positions,s.score('position|index|coefficient|weight|indice')


def maps(s,row):
    x,y = apply(row,'first'),apply(row,'second')
    if x.type.accepts(y.type):
        same = Expr('==',(x,y))
        yield Expr('not',(same,)),s.score('different|change|mismatch|distance')
        yield same,s.score('equal|match|same')
    if x.type==y.type==NUMBER:
        yield Expr('*',(x,y)),s.score(r'product|multipl|weight|derivative|\*')
        yield Expr('+',(x,y)),s.score('add|sum|plus')
        yield Expr('-',(y,x)),s.score('difference|subtract|change')
        yield apply(Expr('-',(x,y)),'abs'),s.score('absolute|gap|distance')
    if all(type(v) in (str,int) and v in (0,1,'0','1')
           for args in s.values for xs in args for v in xs):
        for token,op,cue in (('^',operator.xor,'xor|exclusive'),('&',operator.and_,'and'),
                             ('|',operator.or_,'or')):
            if s.score(rf'\b(?:{cue})\b'):
                yield primitive(token,(x,y),f'int(@0) {token} int(@1)',
                                lambda a,b,f=op:f(int(a),int(b)),NUMBER),1


def alignments(s):
    if s.n>2 or not all(s.supports(i,list,tuple,str) for i in range(s.n)):
        return
    inputs = signature(s.values)
    consumers = {list:('',),str:('join',),int:('sum',),bool:('all','any')}
    for label,rows,support in pairs(s,arguments(inputs)):
        for value,credit in maps(s,item(rows)):
            if not credit and (not support or len(s.cases)<2):
                continue
            for op in consumers.get(type(s.target[0]),()):
                if op=='join':
                    value = primitive('str',(value,),'str(@0)',str,TEXT)
                try:
                    root = pipeline(rows,transform=value,finish=op)
                except ValueError:
                    continue
                flow = Flow(root,inputs,(label,value.describe(),op or 'collect'))
                yield Proposal(flow,credit+support)


def scales(s):
    """Broadcast a shift and a scale selected from summaries of the same series."""
    if not (s.n == 1 and s.supports(0, list, tuple) and s.score('scale|linear|normali|standardiz')
            and all(type(y) is list for y in s.target)
            and all(type(x) in (int, float) for (a,) in s.values for x in a)):
        return
    inputs = signature(s.values)
    a, = arguments(inputs)
    low,high = apply(a,'low'),apply(a,'high')
    centers = (Expr('literal',value=0),low,high,apply(a,'mean'))
    scales = (Expr('-',(high,low)),high,apply(a,'sum'),
              primitive('population deviation',(a,),'statistics.pstdev(@0)',statistics.pstdev,NUMBER))
    def transform(values,center,scale):
        return [(x-center)/scale for x in values]
    for center in centers:
        for scale in scales:
            root = primitive('normalize',(a,center,scale),
                'center = @1\nscale = @2\nreturn [(x-center)/scale for x in @0]',
                transform,seq(NUMBER),statements=True)
            path = ('subtract '+center.python('a'),'divide by '+scale.python('a'))
            yield Proposal(Flow(root,inputs,path),1)


def count_filters(s):
    for cue, op in [('most|highest|maximum|greatest', max), ('least|lowest|minimum', min)]:
        if s.score(cue):
            yield (f'limit = {op.__name__}(counts.values(), default=0)\n', 'n == limit',
                   lambda counts, pick=op: equal_count(pick(counts.values(), default=0)), s.score(cue))
    for symbol, op, cue in [
            ('>=', operator.ge, 'at least|greater than or equal|no less|>='),
            ('>', operator.gt, 'greater than(?! or equal)|more than|exceeds'),
            ('==', operator.eq, 'exactly|equal to|=='),
            ('<', operator.lt, 'less than(?! or equal)|fewer than|below'),
            ('<=', operator.le, 'at most|less than or equal|no more|<=')]:
        credit = s.score(cue)
        if symbol == '==' and s.score('or equal'):
            credit = 0
        if credit or len(s.cases) >= 3:
            yield '', 'n '+symbol+' x', lambda counts, f=op: lambda k, v: f(v, k), credit


def equal_count(limit):
    return lambda k, v: v == limit


def groups(s):
    if not (s.n==1 and s.supports(0, list, tuple, str)
            and s.score('frequen|occurr|count|repeat|repetition|histogram')):
        return
    inputs = signature(s.values)
    a, = arguments(inputs)
    sources = [a]
    if s.supports(0,str):
        sources.append(apply(a,'words'))
    outputs = []
    if all(type(y) is dict for y in s.target):
        outputs.append(('selected', lambda z: z))
    if all(type(y) is list for y in s.target):
        outputs.append(('list(selected)', list))
    if all(type(y) in (int, float, str, type(None)) for y in s.target):
        for op, cue in [(max, 'greatest|maximum|largest|highest'), (min, 'smallest|minimum|lowest')]:
            if s.score(cue):
                default = -1 if s.score(r'(?<!\d)-1\b') else None
                outputs.append((f'{op.__name__}(selected, default={default!r})',
                                lambda z, f=op, d=default: f(z, default=d)))
    for source in sources:
        counts = apply(source,'groups')
        for setup, test, condition, credit in count_filters(s):
            for expr, finish in outputs:
                def run(counts,where=condition,end=finish):
                    accept = where(counts)
                    return end({k:v for k,v in counts.items() if accept(k,v)})
                body = (f'counts = @0\n{setup}'
                        f'selected = {{x:n for x,n in counts.items() if {test}}}\nreturn {expr}')
                root = primitive('select counts '+test,(counts,),body,run,statements=True)
                path = ('count '+source.python('a'),test,expr)
                yield Proposal(Flow(root,inputs,path),1+credit)


def candidates(s):
    yield from alignments(s)
    yield from groups(s)
    yield from scales(s)
