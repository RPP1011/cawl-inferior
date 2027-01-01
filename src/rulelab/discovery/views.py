"""Typed sequence views for the example planner. Spelling and evaluator travel together."""
from dataclasses import dataclass
from itertools import product
import math
import operator
import re

from rulelab.discovery.support import digits, limited, prime
from rulelab.flow.expression import Expr, OPS_FLOW
from rulelab.relational.algebra import FLAG, TEXT, seq
from rulelab.composition import apply, arguments, item, primitive, signature


@dataclass(frozen=True)
class View:
    steps: tuple
    root: Expr
    inputs: tuple
    support: float = 0
    ordered: bool = False
    tracks_input: bool = False

    @property
    def code(self):
        return self.root.python('abcd')

    def evaluate(self,*args):
        return self.root.evaluate(args)

    def where(self,label,test,predicate,score):
        row = item(self.root)
        if label in OPS_FLOW:
            check = apply(row,label)
        else:
            pattern = re.sub(r'\b([xab])\b',lambda m:'@'+str('xab'.index(m[1])),test)
            check = primitive(label,(row,*arguments(self.inputs)),pattern,predicate,FLAG)
        return View((*self.steps,label),apply(self.root,check,'keep'),self.inputs,
                    self.support+score,tracks_input=self.tracks_input)


def source(s,steps,code=None,fn=None,support=0,**options):
    inputs = signature(s.values)
    args = arguments(inputs)
    if code is None:
        root = args[0]
    elif code=='words':
        root = apply(args[0],'words')
    else:
        pattern = re.sub(r'\b([ab])\b',lambda m:'@'+str('ab'.index(m[1])),code)
        root = primitive(steps[0],args,pattern,fn,seq())
    return View(steps,root,inputs,support,**options)


def numeric_sources(s):
    """Each source yields a flat numeric sequence."""
    if s.n==1 and s.supports(0,list,tuple):
        if all(type(x) in (int,float) for (a,) in s.values for x in a):
            yield source(s,('input',),tracks_input=True)
            if s.score('index|indices|position'):
                for symbol,fn in (('<',operator.lt),('>',operator.gt),('==',operator.eq)):
                    yield source(s,('indices',f'current {symbol} previous'),
                               f'[i for i in range(1, len(a)) if a[i] {symbol} a[i-1]]',
                               lambda a,f=fn:[i for i in range(1,len(a)) if f(a[i],a[i-1])],
                               s.score('previous|preced|adjacent'))
    if s.n==1 and s.supports(0,int):
        if s.score('digit'):
            yield source(s,('digits',),'list(map(int, str(abs(a))))',digits,s.score('digit'))
        if s.score('factorial|!') and all(0<=a<=64 for (a,) in s.values):
            yield source(s,('integers from 1','factorial'),
                       '[math.factorial(i) for i in range(1, a+1)]',
                       lambda a:[math.factorial(i) for i in range(1,a+1)],s.score('factorial'))
    if s.n==2 and s.supports(0,int) and s.supports(1,int):
        def inclusive(a,b):
            limited(abs(a-b),2048)
            return range(a,b+1)
        yield source(s,('inclusive interval',),'range(a, b+1)',inclusive)
        yield source(s,('unordered interval',),'range(min(a, b), max(a, b)+1)',
                   lambda a,b:inclusive(min(a,b),max(a,b)))
        if s.score('digit'):
            yield source(s,('decimal digits','between bounds'),
                       '[i for i in range(10) if min(a,b) <= i <= max(a,b)]',
                       lambda a,b:[i for i in range(10) if min(a,b)<=i<=max(a,b)],s.score('digit'))


def filters(s):
    for label in ('negative','positive','even','odd'):
        if s.score(label):
            yield label,None,None,s.score(label)
    if s.score('digit') and s.supports(0,list,tuple) and all(
            type(x) is int for args in s.values for x in args[0]):
        for label,parity in (('even',0),('odd',1)):
            if not s.score(label):
                continue
            for quantifier in (all,any):
                for negate in (False,True):
                    prefix = 'not ' if negate else ''
                    test = f'{prefix}{quantifier.__name__}(int(d)%2 == {parity} for d in str(abs(x)))'
                    def accept(x,*_,p=parity,q=quantifier,neg=negate):
                        return q(d%2==p for d in digits(x)) != neg
                    yield prefix+quantifier.__name__+' digits '+label,test,accept,s.score(label)


def coordinates(s):
    """Project matches in ragged tables onto either major axis, with independent directions."""
    if not (s.n==2 and s.supports(0,list,tuple) and s.score('row|column|coordinat|position|indice')):
        return
    if not all(type(row) in (list,tuple) for a,_ in s.values for row in a):
        return
    if not all(type(y) is list and all(type(t) is tuple and len(t)==2 for t in y) for y in s.target):
        return
    scan = '[(i, j) for i, row in enumerate(a) for j, x in enumerate(row) if x == b]'
    for first,dx,dy in product((0,1),(1,-1),(1,-1)):
        key = tuple(('-' if d<0 else '') + f'p[{axis}]' for d,axis in ((dx,first),(dy,1-first)))
        def project(a,b,k=first,sx=dx,sy=dy):
            cells = [(i,j) for i,row in enumerate(a) for j,x in enumerate(row) if x==b]
            return sorted(cells,key=lambda p:(sx*p[k],sy*p[1-k]))
        order = ', '.join(key)
        yield source(s,('matching coordinates','order by '+order),
                   f'sorted({scan}, key=lambda p: ({order}))',project,ordered=True)


def progressions(s):
    """Fit one constant difference and bind the start and length to input roles."""
    if s.n>2 or not all(type(x) is int for args in s.values for x in args):
        return
    if not all(type(y) is list and all(type(x) is int for x in y) for y in s.target):
        return
    differences = {v-u for y in s.target for u,v in zip(y,y[1:])}
    if len(differences)!=1 or sum(max(0,len(y)-1) for y in s.target)<2:
        return
    step = differences.pop()
    if abs(step)>1024:
        return
    roles = 'ab'[:s.n]
    for start,count in product(roles,repeat=2):
        if set((start,count))!=set(roles):
            continue
        def generate(*args,i=roles.index(start),j=roles.index(count)):
            return [args[i]+step*t for t in range(limited(args[j]))]
        yield source(s,(f'start {start}',f'step {step}',f'length {count}'),
                   f'[{start} + ({step})*i for i in range({count})]',generate,ordered=True)


def views(s):
    yield from coordinates(s)
    yield from progressions(s)
    for root in numeric_sources(s):
        if root.code!='a':
            yield root
        for label,expr,fn,score in filters(s):
            yield root.where(label,expr,fn,score)
    if s.supports(0,str) and s.score('word|split|token'):
        words = source(s,('split',),'words')
        if s.n==1 and s.score('prime'):
            yield words.where('prime length',
                'len(x)>=2 and all(len(x)%d for d in range(2, math.isqrt(len(x))+1))',
                lambda x,*_:prime(len(x)),s.score('prime'))
        if s.n==2 and s.supports(1,int):
            for label,expr,fn in (
                    ('consonant','c.isalpha() and c.lower() not in "aeiou"',
                     lambda c:c.isalpha() and c.lower() not in 'aeiou'),
                    ('vowel','c.lower() in "aeiou"',lambda c:c.lower() in 'aeiou'),
                    ('digit','c.isdigit()',str.isdigit),
                    ('uppercase','c.isupper()',str.isupper)):
                if s.score(label):
                    yield words.where(label+' count equals argument',f'sum({expr} for c in x) == b',
                                      lambda x,a,b,f=fn:sum(f(c) for c in x)==b,s.score(label))


def terminals(s,view):
    """Compose finish operations with a view, inferring an empty fallback only
    from consistent observations of an empty view and a conventional sentinel.
    """
    if all(type(y) is list for y in s.target):
        yield 'list',apply(view.root,'collect'),0
        if view.ordered:
            return
        for label,cue in (('ascending','ascending|increasing|sort'),
                          ('descending','descending|decreasing')):
            if s.score(cue):
                yield label,apply(view.root,label),s.score(cue)
    if all(type(y) is str for y in s.target):
        yield 'join',primitive('space join',(view.root,),'" ".join(@0)'," ".join,TEXT),s.score('word|space')
    if not all(y is None or type(y) in (int,float) for y in s.target):
        return
    try:
        empty = [y for args,y in s.cases if not view.evaluate(*args)]
    except (ValueError,TypeError,ArithmeticError):
        return
    for op,cue,name in (
            ('maximum','largest|biggest|maximum|greatest|highest','high'),
            ('minimum','smallest|minimum|lowest|least|min','low'),
            ('sum','sum|total','sum'), ('count','count|number of|how many','size'),
            ('product','product|multipli|multiply|[*!]','product')):
        score = s.score(cue)
        if not score:
            continue
        try:
            result = apply(view.root,name)
        except ValueError:
            continue
        if empty and empty[0] in (None,-1,0,1) and all(y==empty[0] for y in empty):
            default = empty[0]
            operation = OPS_FLOW[name]
            code = operation.spelling.replace('@','values')
            result = primitive('nonempty '+name,(view.root,),
                f'(lambda values: {code} if values else {default!r})(@0)',
                lambda xs,f=operation.apply,d=default:f(xs) if xs else d)
            op += f' or {default}'
        yield op,result,score
