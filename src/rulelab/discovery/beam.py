"""Explore typed prefixes, caching their observations and credit."""
from __future__ import annotations
import itertools
import math
import operator
import re
import statistics
from dataclasses import dataclass
from rulelab.construction import admit, derivation, promising
from rulelab.flow.expression import Expr, Flow
from rulelab.relational.algebra import FLAG, TEXT, common, shape
from rulelab.composition import apply, arguments, compose, item, literal, pipeline, primitive, signature
from rulelab.verification import equal
from rulelab.discovery.support import limited, checked_product, prime, digits, rx


# The beam caches observations, credit and provenance for a typed prefix.
@dataclass
class Witness:
    code: str
    fn: object
    observed: tuple
    reward: float
    used: frozenset
    depth: int
    parent: object = None
    cue: str = ''
    root: Expr | None = None

    @classmethod
    def typed(cls,root,*evidence):
        return cls(root.python('abcd'),lambda *args:root.evaluate(args),*evidence,root=root)

    @property
    def priority(self):
        return self.reward - .72 * self.depth - .012 * len(self.code)


class Beam:
    """Enumerate typed compositions and project product targets into smaller goals.

    A sequence view can come from arguments, digits, text, rows, windows or
    prefixes. All views use the same filters, projections and reductions.
    A finite beam merges candidates with the same observations. A new program
    still has to reproduce each example via its own composed evaluator.
    """
    def __init__(self, owner):
        self.s = owner
        self.cases = tuple(owner.values)
        self.inputs = signature(self.cases)
        self.args = arguments(self.inputs)
        self.goal = tuple(owner.target)
        self.other = {}
        self.limit = 9500
        self.arity = owner.n
        self.score = owner.score
        self.best_verified = None
        self.stats = owner.construction
        self.regions = {}
        self.pivot = {}
        self.recipes = {}
        self.counts = None
        self.parts = {}
        # Invert a tuple or fixed-length list. Every coordinate becomes a new
        # synthesis goal, all sharing the same search through intermediates.
        t = type(self.goal[0])
        if (t in (tuple, list) and 2 <= len(self.goal[0]) <= 4
            and all(type(x) is t and len(x) == len(self.goal[0]) for x in self.goal)
            and (t is tuple or self.score(r'pair|both|respectively|two|first.+second|together'))):
            self.parts = {i: tuple(x[i] for x in self.goal) for i in range(len(self.goal[0]))}
        # Invert a two-way verbal result into a Boolean goal. Only use
        # explicit choices mentioned in the instruction, never arbitrary
        # constants from an expected output.
        self.verbal = ()
        if all(type(v) is str and v and len(v)<=16 and v.lower() in self.s.text for v in self.goal):
            choices = tuple(dict.fromkeys(self.goal))
            if len(choices) == 2 and len(self.goal)>=3:
                self.verbal = choices
        self.types = {type(y) for y in self.goal}
        if self.verbal:
            self.types.add(bool)
        self.types.update(type(x) for v in self.parts.values() for x in v)
        if self.types & {float, int}:
            self.types |= {float, int}
        self.simple = not self.parts and not self.verbal
        self.operands = tuple(re.compile(r'\b'+x+r'\b') for x in 'abcd'[1:self.arity])
        self.tails = tuple(args[1:] for args in self.cases)

    @staticmethod
    def safe(v):
        if isinstance(v, (list,tuple,str,dict)):
            return len(v) <= 2048
        if type(v) is int:
            return v.bit_length() <= 2048
        if type(v) is float:
            return math.isfinite(v)
        return v is None or type(v) is bool

    def make(self, parent, code, fn, cue='', cost=0., label='', weight=2.3, *, terminal=False, step=None):
        if self.limit <= 0:
            return
        self.limit -= 1
        stats = self.stats
        stats.attempted += 1
        label = label or cue or code
        if label in parent.used:
            stats.repeated += 1
            return
        expr = code.replace('@',parent.code)
        if len(expr)>370:
            return
        closed = terminal and self.simple
        if closed and self.operands and any(not op.search(expr) for op in self.operands):
            stats.missing_operand += 1
            return
        # A text span can supply support once per path. Cache its locations
        # within this request, never across different instructions.
        hits = self.regions.get(cue)
        if hits is None:
            hits = self.regions[cue] = (frozenset(('at',j) for m in rx(cue).finditer(self.s.text)
                for j in range(m.start(),m.end()) if self.s.text[j].isalnum()) if cue else frozenset())
        credit = self.score(cue)*min(1.8,weight) if hits and parent.used.isdisjoint(hits) else 0
        prior = parent.reward + credit - max(0.,cost)
        if parent.used and credit:
            prior -= .15 * parent.depth
        if closed and ((len(self.cases)==1 and prior<1) or
                       (self.best_verified and prior-.72*(parent.depth+1)-.012*len(expr)
                        <= self.best_verified.priority)):
            stats.dominated += 1
            return
        try:
            if closed:
                # Start each operator at its most recent counterexample. The
                # remaining evaluations are resumed only after this one fits.
                i = self.pivot.get(code,0)
                first = fn(parent.observed[i],*self.tails[i])
                if type(first) not in self.types:
                    stats.type_conflict += 1
                    return
                if not self.safe(first) or not equal(first,self.goal[i]):
                    stats.mismatch += 1
                    return
                if len(self.cases)>1:
                    stats.resumed += 1
                    values = [None]*len(self.cases)
                    values[i] = first
                    for j,o in enumerate(parent.observed):
                        if i==j:
                            continue
                        v = fn(o,*self.tails[j])
                        if not self.safe(v) or not equal(v,self.goal[j]):
                            self.pivot[code] = j
                            stats.mismatch += 1
                            return
                        values[j] = v
                    outputs = tuple(values)
                else:
                    outputs = (first,)
            else:
                outputs = tuple(fn(o,*tail) for o,tail in zip(parent.observed,self.tails))
                if any(not self.safe(o) for o in outputs):
                    return
        except (ArithmeticError, KeyError, TypeError, ValueError, IndexError, AttributeError,
                RecursionError, StopIteration, statistics.StatisticsError):
            return
        # An extra stage that changes none of the displayed values cannot
        # earn credit just because it echoes a word in the statement.
        if parent.depth and outputs==parent.observed and repr(outputs)==repr(parent.observed):
            stats.equivalent += 1
            return
        if step is None:
            # Domain-specific leaves use the prefix and trailing arguments.
            # Their output type comes from the observations just evaluated.
            pattern = code.replace('@','@0')
            root = primitive(code,(parent.root,*self.args[1:]),pattern,fn,common(map(shape,outputs)))
        else:
            root = step.substitute(0,parent.root)
        w = Witness.typed(root,outputs,prior,parent.used | {label} | hits,parent.depth+1,parent,cue)
        self.consider(w)
        return w

    def extend(self,parent,step,cue,cost=0.,*,terminal=False):
        # Early rejection reads the cached prefix. Only a survivor needs a
        # fully substituted tree. The normal verifier reruns that tree.
        def evaluate(*args):
            return step.evaluate(args)
        return self.make(parent,step.python('@bcd'),evaluate,cue,cost,terminal=terminal,step=step)

    def consider(self,w):
        if type(w.observed[0]) not in self.types:
            return
        if self.verbal and type(w.observed[0]) is bool:
            for first,last in (self.verbal,self.verbal[::-1]):
                obs=tuple(first if x else last for x in w.observed)
                if equal(obs,self.goal):
                    values = tuple(primitive('choice',(),repr(v),lambda x=v:x,TEXT) for v in (first,last))
                    root = Expr('if',(w.root,*values))
                    self.record(Witness.typed(root,obs,w.reward,w.used,w.depth+1,w))
        if equal(w.observed,self.goal):
            self.record(w)
        for j,subgoal in self.parts.items():
            old = self.other.get(j)
            if (old is None or old.priority < w.priority) and equal(w.observed,subgoal):
                self.other[j] = w

    def record(self,w):
        if self.best_verified and w.priority <= self.best_verified.priority:
            return
        if len(self.cases)<2 and w.reward<1:
            return
        if self.arity>1 and not all(re.search(r'\b'+x+r'\b',w.code) for x in 'abcd'[1:self.arity]):
            return
        # The beam prunes prefixes. Only the shared verifier accepts a program.
        if not self.s.propose(Flow(w.root,self.inputs),weight=w.reward-.72*w.depth+.4):
            return
        self.best_verified = w
        if self.s.review:
            self.s.paths['return '+w.code] = derivation(w,self.s.text)

    def seeds(self):
        root = Witness.typed(self.args[0],tuple(x[0] for x in self.cases),0.,frozenset(),0)
        if self.arity > 2:
            if all(all(type(x) in (int,float) for x in v) for v in self.cases):
                args = ', '.join('abcd'[:self.arity])
                yield self.make(root,'['+args+']', lambda a,*xs:[a,*xs])
            return
        if self.s.supports(0,list,tuple,str):
            yield root
            if self.arity==2:
                if self.s.supports(1,list,tuple,str):
                    yield self.make(root,'list(zip(@, b))',lambda a,b:list(zip(a,b)),r'pair|zip|correspond')
                    if all(type(x[0]) is type(x[1]) for x in self.cases):
                        yield self.make(root,'(@ + b)',operator.add,r'combine|concatenat|together|merge')
                        if self.score('join|concatenat|either|both|order|combin'):
                            yield self.make(root,'(b + @)',lambda a,b:b+a,r'combine|concatenat|together|merge')
                if self.s.supports(1,int) and self.score('consecutive|size|block|window|groups?|chunk|length'):
                    def windows(u,k):
                        if not 1<=k<=128 or len(u)>256:
                            raise ValueError
                        return [u[i:i+k] for i in range(len(u)-k+1)]
                    yield self.make(root,'[@[i:i+b] for i in range(len(@)-b+1)]',windows,
                                    r'consecutive|size|block|window|groups?|chunk|length')
            if self.s.supports(0,str):
                yield self.make(root,'@.split()',lambda u,*_:u.split(),r'word|token|white.?space|split')
                yield self.make(root,'@.splitlines()',lambda u,*_:u.splitlines(),r'lines?')
                for sep in [',','-','_',';',':','/','.']:
                    if any(sep in arg[0] for arg in self.cases):
                        yield self.make(root,f'@.split({sep!r})',lambda u,*_,d=sep:u.split(d),r'words?|split|separat|fields?')
                if self.arity==2 and self.s.supports(1,str):
                    yield self.make(root,'@.split(b)',str.split,r'words?|split|separat|fields?')
                if self.score('letter|word|alpha|digit|number|integer|token|punctuation'):
                    for pattern in [r'[A-Za-z]+',r'\d+',r'[+-]?\d+',r'\w+']:
                        yield self.make(root,f're.findall({pattern!r}, @)',
                                        lambda u,*_,p=pattern:re.findall(p,u),r'words?|numbers?|digits?|integers?|tokens?')
            if self.score(r'pair|neighbor|consecutive|adjacent|distance|successive|difference|next'):
                yield self.make(root,'list(zip(@, @[1:]))',lambda a,*_:list(zip(a,a[1:])),
                                r'neighbor|consecutive|adjacent|successive|difference|next')
            if self.score(r'pairs? of (?:elements|numbers)|closest|farthest|any two|two elements') and all(len(v)<55 for v in root.observed):
                yield self.make(root,'list(itertools.combinations(@, 2))',
                                lambda a,*_:list(itertools.combinations(a,2)),r'pairs? of (?:elements|numbers)|closest|farthest|any two|two elements')
            if self.score(r'prefix|suffix|running|cumulative|so far|up to|previous|accumul'):
                yield self.make(root,'list(itertools.accumulate(@))',
                                lambda a,*_:list(itertools.accumulate(a)),r'running|cumulative|so far|accumul')
                if all(len(v)<128 for v in root.observed):
                    yield self.make(root,'[@[:i+1] for i in range(len(@))]',
                                    lambda u,*_:[u[:i+1] for i in range(len(u))],r'prefix|up to|so far')
                    yield self.make(root,'[@[i:] for i in range(len(@))]',
                                    lambda u,*_:[u[i:] for i in range(len(u))],r'suffix')
        if self.s.supports(0,int):
            yield self.make(root,'list(map(int, str(abs(@))))',lambda x,*_:digits(x),r'digit|decimal')
            yield self.make(root,'bin(abs(@))[2:]',lambda x,*_:bin(abs(x))[2:],r'bit|binary|base.?2')
            yield self.make(root,'str(abs(@))',lambda x,*_:str(abs(x)),r'digit|decimal')
            for start in [0,1]:
                for delta in [0,1]:
                    cue = r'inclusive|including|through|up to' if delta else r'less than|below|exclusive'
                    yield self.make(root,f'list(range({start}, @{" + 1" if delta else ""}))',
                                    lambda a,*_,s=start,d=delta:list(range(s,limited(a,256)+d)),cue)
            if self.arity==2 and self.s.supports(1,int):
                def interval(a,b):
                    limited(abs(b-a),256)
                    return list(range(min(a,b),max(a,b)+1))
                yield self.make(root,'list(range(min(@, b), max(@, b)+1))',interval,r'between|inclusive|range|interval')
        if self.s.supports(0,dict):
            for f in ['items','keys','values']:
                yield self.make(root,f'list(@.{f}())',lambda a,*_,field=f:list(getattr(a,field)()),f)

    def atomics(self,domain):
        """Features may be used in a map, a filter, a tie-break or a sort key."""
        if domain <= {float,int}:
            if domain=={int} and self.score(r'factor|divisor|prime'):
                def divisor_count(x):
                    return sum(x % n==0 for n in range(1,limited(x,4096)+1))
                yield 'sum(x%d==0 for d in range(1,x+1))',divisor_count,r'divisor|factor'
            yield 'abs(x)',abs,r'absolute|magnitude'
            yield 'x*x',lambda x:x*x,r'squar'
            yield 'x**3',lambda x:x**3,r'cub'
            yield 'math.floor(x)',math.floor,r'floor|round down'
            yield 'math.ceil(x)',math.ceil,r'ceil|round up'
            yield 'round(x)',round,r'round'
            yield 'str(x)',str,r'string|convert|text'
            yield '-x',operator.neg,r'negate|opposite sign|negation'
            if domain=={int}:
                yield 'sum(map(int, str(abs(x))))',lambda x:sum(digits(x)),r'digit.*sum|sum.*digit'
                yield 'len(str(abs(x)))',lambda x:len(str(abs(x))),r'digit|length'
                yield 'abs(x) % 10',lambda x:abs(x)%10,r'unit|last digit'
                yield 'int(str(abs(x))[0])',lambda x:int(str(abs(x))[0]),r'first digit|leading digit'
                yield 'bin(x).count("1")',lambda x:bin(x).count('1'),r'bits?\b|binary|number of ones'
                yield 'x % 2',lambda x:x%2,r'parity|odd|even'
        if domain <= {str,list,tuple}:
            yield 'len(x)',len,r'length|size|longest|shortest|number of(?!\s+(?:unique|distinct|different))'
            yield 'len(set(x))',lambda x:len(set(x)),r'unique|distinct|different'
            yield 'x[0]',operator.itemgetter(0),r'first|initial|start'
            yield 'x[-1]',operator.itemgetter(-1),r'last|final|end'
            yield 'x[::-1]',lambda x:x[::-1],r'reverse|backward'
            if domain=={str}:
                yield 'x.lower()',str.lower,r'lower|ignor(?:e|ing) case|case.insensitive'
                yield 'x.upper()',str.upper,r'upper|capital'
                yield 'x.strip()',str.strip,r'trim|space|strip'
                yield 'x.swapcase()',str.swapcase,r'swap|invert|toggle'
                yield 'ord(x)',ord,r'ascii|code|ordinal'
                yield 'int(x)',int,r'integer|digit|numbers?'
                yield 'x.split()',str.split,r'word|token'
                yield 'x.title()',str.title,r'title|capital'
                yield 'x.capitalize()',str.capitalize,r'capital|first letter'
                yield 'len(x.split())',lambda x:len(x.split()),r'word count|number of words'
                yield 'sum(y.isupper() for y in x)',lambda x:sum(y.isupper() for y in x),r'capital|uppercase'
                yield 'sum(y.isdigit() for y in x)',lambda x:sum(y.isdigit() for y in x),r'digit'
                yield 'sum(z in "aeiou" for z in x.lower())',lambda x:sum(z in 'aeiou' for z in x.lower()),r'vowel'
                yield '"".join(sorted(x))',lambda x:''.join(sorted(x)),r'sort|alphabet|anagram'
            if domain <= {list,tuple}:
                yield 'min(x)',min,r'min|smallest|least'
                yield 'max(x)',max,r'max|largest|highest'
                yield 'sum(x)',sum,r'sum|total|add'
                yield 'math.prod(x)',checked_product,r'product|multipl'
                yield 'statistics.mean(x)',statistics.mean,r'average|mean'
                yield 'sorted(x)',sorted,r'sort|order'
                yield 'x[1]-x[0]',lambda x:x[1]-x[0],r'difference|subtract|change'
                yield 'abs(x[0]-x[1])',lambda x:abs(x[0]-x[1]),r'distance|difference|gap|closest|farthest'

    def predicates(self,domain):
        if domain <= {int,float}:
            for what,op,cue in [
                    ('>',operator.gt,r'positive|larger|above|greater|more than'),
                    ('<',operator.lt,r'negative|smaller|below|less than'),
                    ('==',operator.eq,r'equal|exactly|zero'),
                    ('!=',operator.ne,r'except|non.?zero|exclude'),
                    ('>=',operator.ge,r'at least|no less|non.?negative'),
                    ('<=',operator.le,r'at most|no more|non.?positive')]:
                yield 'x '+what+' 0',lambda x,*_,f=op:f(x,0),cue
                if self.arity==2 and self.s.supports(1,int,float):
                    yield 'x '+what+' b',op,cue
                if self.score(cue):
                    for k in sorted({int(x) for x in re.findall(r'\b\d{1,2}\b',self.s.text) if int(x)})[:4]:
                        yield 'x '+what+' '+str(k), lambda x,*_,f=op,c=k:f(x,c),cue
            if domain == {int}:
                yield 'x%2 == 0',lambda x,*_:x%2==0,r'even|divisible by two'
                yield 'x%2 != 0',lambda x,*_:x%2!=0,r'odd'
                yield 'x>=2 and all(x%d for d in range(2, math.isqrt(x)+1))',lambda x,*_:prime(x),r'prime'
                yield 'x>=0 and math.isqrt(x)**2==x',lambda x,*_:x>=0 and math.isqrt(x)**2==x,r'perfect square'
                if self.arity==2 and self.s.supports(1,int):
                    yield 'x%b == 0',lambda x,b:x%b==0,r'divisible|multiple'
        if domain=={str}:
            yield 'x.isdigit()',lambda x,*_:x.isdigit(),r'number|digit'
            yield 'x.isalpha()',lambda x,*_:x.isalpha(),r'letter|alphabet'
            yield 'x.isupper()',lambda x,*_:x.isupper(),r'uppercase|upper.case|capital'
            yield 'x.islower()',lambda x,*_:x.islower(),r'lowercase|lower.case'
            yield 'x.lower() in "aeiou"',lambda x,*_:x.lower() in 'aeiou',r'vowel'
            yield 'x.lower() not in "aeiou"',lambda x,*_:x.lower() not in 'aeiou',r'consonant|without.*vowel'
            if self.arity==2 and self.s.supports(1,str):
                yield 'x.startswith(b)',lambda x,b:x.startswith(b),r'prefix|starts?'
                yield 'x.endswith(b)',lambda x,b:x.endswith(b),r'suffix|ends?'
                yield 'b in x',lambda x,b:b in x,r'contain|substring'
        if domain <= {str,tuple,list}:
            yield 'x==x[::-1]',lambda x,*_:x==x[::-1],r'palindrom'
            yield 'len(x)%2==0',lambda x,*_:len(x)%2==0,r'even'
            yield 'len(x)%2==1',lambda x,*_:len(x)%2==1,r'odd'
            if self.arity==2 and self.s.supports(1,int):
                yield 'len(x)>=b',lambda x,b:len(x)>=b,r'at least|length|size'
        if len(domain)>1:
            for t in [int,str,float]:
                yield f'type(x) is {t.__name__}',lambda x,*_,kind=t:type(x) is kind,t.__name__
        if self.arity==2:
            if self.s.supports(1,str,list,tuple):
                yield 'x in b',lambda x,b:x in b,r'in both|shared|common|intersection'
                yield 'x not in b',lambda x,b:x not in b,r'not in|except|remove|exclude|difference'
            yield 'x == b',lambda x,b:x==b,r'equal|match|occur'
            yield 'x != b',lambda x,b:x!=b,r'except|different|remove'

    def construct(self,w,build,cue,*,terminal=False):
        source = Expr('argument',declared=w.root.type,value=0)
        try:
            step = build(source)
        except ValueError:
            return
        return self.extend(w,step,cue,terminal=terminal)

    def finish(self,w,domain):
        """Try operations whose output types unify with a goal."""
        def finish(build,cue):
            return self.construct(w,build,cue,terminal=True)
        def reduce(op,cue):
            return finish(lambda source:apply(source,op),cue)
        def emit(spelling,func,cue='',weight=2.3):
            return self.make(w,spelling,lambda v,*_:func(v),cue,weight=weight,terminal=True)
        if self.types & {float,int}:
            reduce('size',r'length|number of|count|how many|size')
            finish(lambda a:compose(a,('unique','size')),r'distinct|different|unique')
            if domain <= {int,float,bool}:
                reduce('sum',r'sum|add|total')
                reduce('product',r'product|multiply')
                reduce('mean',r'average|mean')
                reduce('median',r'median|middle')
                finish(lambda a:Expr('-',(apply(a,'high'),apply(a,'low'))),r'range|difference|distance')
        if bool in self.types:
            finish(lambda a:Expr('==',(a,apply(a,'reverse'))),r'palindrom|symmetr')
            finish(lambda a:Expr('==',(compose(a,('unique','size')),literal(1))),r'equal|same')
            reduce('distinct',r'distinct|different|unique')
        if int in self.types and self.score(r'index|position|indices|indexes'):
            for f,cue in [(max,r'max|greatest|biggest|highest|largest|most'), (min,r'min|smallest|lowest|least')]:
                if self.score(cue):
                    emit('@.index('+f.__name__+'(@)) if @ else -1',
                         lambda a,pick=f:a.index(pick(a)) if a else -1,cue)
        if self.types & domain:
            reduce('first',r'first|start|initial')
            reduce('last',r'last|end|final')
            emit('min(@, default=None)',lambda a:min(a,default=None),r'min|least|smallest|lowest')
            emit('max(@, default=None)',lambda a:max(a,default=None),r'max|greatest|largest|highest')
            emit('statistics.mode(@)',statistics.mode,r'frequent|common|mode')
            for i,cue in [(1,r'second|next'),(-2,r'second|penultimate')]:
                if self.score(cue):
                    for default in [None,-1]:
                        emit(f'@[{i}] if len(@)>1 else {default}',
                             lambda x,j=i,d=default:x[j] if len(x)>1 else d,cue)
        if tuple in self.types:
            emit('tuple(@)',tuple,r'tuple|pair')
        if str in self.types and domain <= {str,int}:
            convert = domain != {str}
            for sep in ('',' ',',',', ','-','_'):
                if sep and not any(isinstance(y,str) and sep in y for y in self.goal):
                    continue
                finish(lambda a:Expr('join_by',(apply(a,'stringify','map') if convert else a,literal(sep))),
                       r'join|concatenat|separat|space|words?')
            if self.arity==2 and self.s.supports(1,str):
                finish(lambda a:Expr('join_by',(apply(a,'stringify','map'),self.args[1])),r'separat|join|delimiter')
        if dict in self.types:
            reduce('groups',r'frequen|histogram|occur|count')
            emit('dict(@)',dict,r'key|pair|dictionary')

    @staticmethod
    def structural():
        # Order and structural changes can be followed by arbitrary transforms.
        for code,f,cue in [
            ('ascending',None,r'sort|ascending|increasing|order|alphabet'),
            ('descending',None,r'decreas|descending|largest first'),
            ('unique',None,r'distinct|unique|duplicate|different'),
            ('reverse',None,r'reverse|backward'),
            ('@[::2]',lambda a:a[::2],r'even.*(?:position|indice|index)|every other'),
            ('@[1::2]',lambda a:a[1::2],r'odd.*(?:position|indice|index)'),
            ('[x for x in @ if @.count(x)==1]',lambda a:[x for x in a if a.count(x)==1],r'once|unique|non.repeating'),
            ('[x for x in @ if @.count(x)>1]',lambda a:[x for x in a if a.count(x)>1],r'repeat|duplicate|more than once')]:
            yield code,f,cue

    def extents(self):
        cardinal = {'one':1, 'two':2, 'three':3, 'four':4, 'five':5, 'six':6,
                    'seven':7, 'eight':8, 'nine':9, 'ten':10}
        for match in re.finditer(r'\b(first|last|top|bottom) (\d{1,2}|'+ '|'.join(cardinal)+r')\b',self.s.text):
            count = cardinal.get(match[2]) or int(match[2])
            if not 1<=count<=99:
                continue
            yield match[0],match[1] in ('last','bottom'),count

    def expand(self,w,domain):
        # All prefixes of the same type and depth class share a grammar.
        restricted = w.depth>=2 or len(self.cases)<2
        key = frozenset(domain),restricted
        if key not in self.recipes:
            def enabled(rows):
                return tuple(r for r in rows if not restricted or self.score(r[2]))
            self.recipes[key] = (enabled(self.structural()),enabled(self.predicates(domain)),
                                 enabled(self.atomics(domain)))
        structural,predicates,atomics = self.recipes[key]
        def emit(code,f,cue='',cost=0.):
            return self.make(w,code,lambda a,*_:f(a),cue,cost)
        for code,f,cue in structural:
            if f is None:
                yield self.construct(w,lambda a:apply(a,code),cue)
            elif ('.count' not in code or max(map(len,w.observed))<=128):
                yield emit(code,f,cue)
        if domain <= {list,tuple}:
            yield self.construct(w,lambda a:apply(a,'flatten'),r'flatten|nested|matrix')
            yield emit('[list(x) for x in zip(*@)]',lambda a:[list(x) for x in zip(*a)],r'column|transpose|matrix')
        if self.counts is None:
            self.counts = tuple(self.extents())
        for text,last,count in self.counts:
            if last:
                yield emit(f'@[-{count}:]',lambda v,n=count:v[-n:],text)
            else:
                yield emit(f'@[:{count}]',lambda v,n=count:v[:n],text)
        if self.arity==2 and self.s.supports(1,int):
            yield self.make(w,'@[:b]',lambda a,b:a[:b],r'first|top|smallest|prefix')
            yield self.make(w,'@[-b:]',lambda a,b:a[-b:],r'last|largest|suffix')
        source = Expr('argument',declared=w.root.type,value=0)
        if source.type.kind not in ('record','sequence','text'):
            return
        row = item(source)
        for code,test,cue in predicates:
            pattern = re.sub(r'\bx\b','@0',code)
            condition = primitive(code,(row,*self.args[1:]),pattern,test,FLAG)
            yield self.extend(w,pipeline(source,predicate=condition),cue)
            if self.types & {list,int} and self.score('index|position|indices|indexes'):
                yield self.make(w,'[i for i,x in enumerate(@) if '+code+']',
                                lambda a,*xs,f=test:[i for i,x in enumerate(a) if f(x,*xs)],cue)
            if bool in self.types:
                for fn,quantifier in [(any,r'any|exist|some|at least|one'),(all,r'all|every|each')]:
                    self.extend(w,pipeline(source,predicate=condition,finish=fn.__name__),
                                cue,cost=-self.score(quantifier)*1.5,terminal=True)
        for code,f,cue in atomics:
            # A compound key can compare or order the *original* elements,
            # without losing them when a projection is many-to-one.
            if self.score(r'order|sort|highest|lowest|smallest|largest|longest|shortest|maximum|minimum|most|least|greatest|closest|farthest') and self.score(cue):
                for kind,criterion in [(min,r'min|least|smallest|lowest|shortest|closest'),(max,r'max|greatest|largest|biggest|highest|longest|most|farthest')]:
                    if self.score(criterion):
                        sel = kind.__name__+'(@, key=lambda x: '+code+', default=None)'
                        def select(a,key=f,pick=kind):
                            return pick(a,key=key,default=None)
                        emit(sel,select,cue,-self.score(criterion))
                        if self.score('index|indices|position'):
                            emit('@.index('+sel+')',lambda a,pick=select:a.index(pick(a)),cue,-2)
                if self.score('order|sort') and not w.code.startswith('sorted('):
                    for desc in (False,True):
                        suffix=', reverse=True' if desc else ''
                        if self.score(r'tie|same|equal|secondary|then|alphabetic'):
                            for order,tie in [('x',lambda x:x),('-x',operator.neg)]:
                                yield emit('sorted(@, key=lambda x: ('+code+', '+order+')'+suffix+')',
                                           lambda a,key=f,extra=tie,d=desc:sorted(a,key=lambda x:(key(x),extra(x)),reverse=d),
                                           cue,.1)
                        yield emit('sorted(@, key=lambda x: '+code+suffix+')',
                                   lambda a,key=f,d=desc:sorted(a,key=key,reverse=d),
                                   cue,-1.8)
            projection = primitive(code,(row,),re.sub(r'\bx\b','@0',code),f)
            yield self.extend(w,pipeline(source,transform=projection),cue)

    def search(self):
        if sum(len(repr(a)) for a in self.cases)>7500:
            return
        seen = set()
        frontier = {}
        admit(frontier,seen,self.seeds(),self.stats)
        for depth in range(5):
            if not frontier:
                break
            beam = sorted(frontier.items(),key=lambda kv:kv[1].priority,reverse=True)[:32]
            seen.update(key for key,_ in beam)
            frontier = {}
            # Reconsider the reserve against the best verified program so far.
            # A tuple component or a verbal answer needs its own score bound.
            width = self.s.review.beam if self.s.review and self.s.review.beam else 4
            self.stats.reserved += max(0,len(beam)-width)
            for rank,(_,w) in enumerate(beam):
                if self.limit<=0:
                    break
                if rank>=width:
                    if self.simple and not promising(w,5-depth,self.best_verified):
                        self.stats.bound_pruned += 1
                        continue
                    self.stats.reopened += 1
                domain = {type(x) for v in w.observed for x in v}
                if not domain:
                    continue
                if depth==4 and self.types=={list} and list not in domain:
                    self.stats.type_conflict += 1
                    continue
                self.finish(w,domain)
                if depth<4:
                    admit(frontier,seen,self.expand(w,domain),self.stats)
        if self.parts and self.parts.keys()==self.other.keys():
            components=tuple(self.other[j] for j in range(len(self.parts)))
            form=type(self.goal[0])
            root = Expr('record' if form is tuple else 'stack',tuple(p.root for p in components))
            outputs = tuple(root.evaluate(x) for x in self.cases)
            if equal(outputs,self.goal):
                self.record(Witness.typed(root,outputs,sum(p.reward for p in components),
                                    frozenset(),sum(p.depth for p in components)))
