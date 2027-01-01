"""Factor synthesis goals by coordinate or by a witnessed partition of the examples.

A Term is an expression over the original parameters. Its evaluator is built
from bounded operations, never by compiling the emitted spelling. Only an
assembled program can be selected, by the shared world's full-example check.
"""
from dataclasses import dataclass
from itertools import combinations, product
import math
import re

from rulelab.discovery.support import equal, prime
from rulelab.discovery.views import filters
from rulelab.flow.expression import Expr, Flow
from rulelab.relational.algebra import FLAG, NUMBER, TEXT
from rulelab.composition import apply, arguments, item, pipeline, primitive, signature


@dataclass(frozen=True)
class Proposal:
    """Every candidate has a single source for execution, tracing and rendering."""
    program: Flow
    support: float

    @property
    def steps(self):
        return self.program.labels

    @property
    def body(self):
        return self.program.body()

    def evaluate(self,*args):
        return self.program.run(*args)


@dataclass(frozen=True)
class Term:
    root: Expr
    support: float = 0

    @property
    def code(self):
        return self.root.python('abcd')

    def run(self,*xs):
        return self.root.evaluate(xs)


def operands(s):
    return arguments(signature(s.values))


def fits(term, cases):
    try:
        return all(equal(term.run(*xs), y) for xs, y in cases)
    except (ArithmeticError, IndexError, TypeError, ValueError):
        return False


def guards(s):
    args = operands(s)
    a = args[0]
    if s.supports(0, int) and s.score(r'\bprime|primality'):
        yield Term(primitive('prime',(a,),'@0 >= 2 and all(@0 % k for k in range(2, math.isqrt(@0)+1))',
                             prime,FLAG),1)
    if s.n >= 2 and s.supports(0, int, float) and s.supports(1, int, float):
        if s.score('greater|exceed|less|larger|smaller|[<>]'):
            yield Term(Expr('>',args[:2]), s.score('greater|exceed|larger|>'))
            yield Term(Expr('<',args[:2]), s.score('less|smaller|<'))
    if s.score('even|odd|parity'):
        values = []
        if s.supports(0, int):
            values.append(Term(a))
        if s.n == 1 and s.supports(0, list, tuple):
            values.append(Term(apply(a,'size'), s.score('length|size')))
            if all(type(x) is int for (a,) in s.values for x in a):
                values.append(Term(apply(a,'sum'), s.score('sum|total')))
                for code,fn,cue in (('@0[0]',lambda a:a[0],'first|start'),
                                    ('@0[-1]',lambda a:a[-1],'last|end'),
                                    ('@0[0]+@0[-1]',lambda a:a[0]+a[-1],'first.*last|last.*first')):
                    credit = s.score(cue)+(s.score('sum|total') if '+' in code else 0)
                    x = primitive('endpoints',(a,),f'({code} if @0 else 0)',lambda a,f=fn:f(a) if a else 0,NUMBER)
                    values.append(Term(x,credit))
        for v in values:
            yield Term(apply(v.root,'even'),v.support+1)
    if s.n == 1 and s.supports(0, str):
        for name, fn, cue in (
                ('isalpha', str.isalpha, 'letter|alpha'),
                ('isdigit', str.isdigit, 'digit|numeric'),
                ('isupper', str.isupper, 'upper|capital'),
                ('islower', str.islower, 'lower')):
            if s.score(cue):
                credit = s.score(rf'\b(?:any|no|has|contains?)\s+(?:{cue})')
                test = primitive(name,(item(a),),f'@0.{name}()',fn,FLAG)
                yield Term(pipeline(a,predicate=test,finish='any'),1+credit)


def leaves(s):
    args = operands(s)
    a = args[0]
    yield from map(Term,args)
    if s.n == 1 and s.supports(0, str, list, tuple):
        yield Term(apply(a,'reverse'), s.score('revers|backward'))
        if s.supports(0, str):
            for name in ('upper', 'lower', 'swapcase', 'strip', 'title'):
                cue = 'swap|invert|toggle|reverse (?:its |the )?case' if name=='swapcase' else name
                yield Term(primitive(name,(a,),f'@0.{name}()',getattr(str,name),TEXT),s.score(cue))
        if s.score('sort|order'):
            yield Term(apply(a,'ascending'),1)
            yield Term(apply(a,'descending'),1)
    if all(s.supports(i, int, float) for i in range(s.n)):
        yield from arithmetic(s)
    if s.n == 1 and s.supports(0, list, tuple) and all(
            type(x) in (int, float) for (a,) in s.values for x in a):
        yield from reductions(s)


def arithmetic(s):
    """Expressions of up to two binary operations, using each argument at most once."""
    args = operands(s)
    for u,v in combinations(args,2):
        pair = Expr('record',(u,v))
        parts = [apply(pair,op) for op in ('low','high')]
        yield from map(Term,parts)
        for x,y in ((u,v),(v,u)):
            yield Term(Expr('-',(x,y)))
        yield Term(Expr('+',(u,v)))
        for t in args:
            if t not in (u,v):
                for p in parts:
                    for sign in ('+','-'):
                        yield Term(Expr(sign,(t,p)))
        for x,y in ((u,v),(v,u)):
            pair = Expr('record',(Expr('literal',value=0),Expr('-',(x,y))))
            yield Term(apply(pair,'high'))


def reductions(s):
    for name, _, _, credit in filters(s):
        if name not in ('positive', 'negative', 'even', 'odd'):
            continue
        for cue, fn in (('smallest|minimum|least|lowest', min),
                        ('greatest|maximum|largest|highest', max)):
            if not s.score(cue):
                continue
            binding = s.score(rf'(?:{cue})\s+(?:of\s+)?(?:the\s+)?{name}\b')
            for default in (None, -1, 0):
                if default is not None and str(default) not in s.text:
                    continue
                src, = operands(s)
                xs = apply(src,name,'keep')
                pick = primitive(fn.__name__,(xs,),f'{fn.__name__}(@0, default={default!r})',
                                 lambda a,f=fn,d=default:f(a,default=d))
                yield Term(pick,credit+binding+s.score(cue))


def products(s, terms):
    form = type(s.target[0])
    if form not in (list, tuple) or not 2 <= len(s.target[0]) <= 4:
        return
    if not all(type(x) is form and len(x)==len(s.target[0]) for x in s.target):
        return
    if form is list and (s.n < 2 or len(s.cases) < 3):
        return
    columns = []
    for outputs in zip(*s.target):
        examples = list(zip(s.values, outputs))
        matches = [t for t in terms if fits(t, examples)]
        if not matches:
            return
        best = max(t.support for t in matches)
        columns.append([t for t in matches if t.support == best])
    if math.prod(map(len, columns)) > 32:
        return
    for parts in product(*columns):
        root = Expr('record' if form is tuple else 'stack',tuple(t.root for t in parts))
        yield Term(root,sum(t.support for t in parts))


def branches(s, terms):
    if len(s.cases) < 2 or not s.score(r'\bif\b|otherwise|depending|when'):
        return
    for g in guards(s):
        try:
            mask = [g.run(*xs) for xs in s.values]
        except (ValueError, TypeError, ArithmeticError):
            continue
        if not any(mask) or all(mask):
            continue
        sides = []
        for want in (True, False):
            cases = [c for c, bit in zip(s.cases, mask) if bit == want]
            # A single observation can support a copy or a grounded action,
            # but doesn't distinguish arbitrary numerical expressions.
            sides.append([t for t in terms if (t.support or len(t.code)==1 or len(cases)>1)
                          and fits(t, cases)])
        for yes, no in product(*sides):
            if yes.code != no.code:
                yield Term(Expr('if',(g.root,yes.root,no.root)),
                           g.support+(yes.support+no.support)/2)


def decompose(s):
    terms = list(leaves(s))
    for t in conversions(s):
        terms.append(t)
        yield 'convert', t
    for t in powers(s):
        yield 'power', t
    # A sentinel is a branch result only when explicitly requested.
    for value in (None, -1, 0):
        if s.score(rf'\b(?:return|output|yield)s?\s+{str(value).lower()}\b'):
            terms.append(Term(primitive('sentinel',(),repr(value),lambda v=value:v),1))
    for label, group in [('coordinate', products(s, terms)), ('partition', branches(s, terms))]:
        for t in group:
            if all(re.search(rf'\b{name}\b', t.code) for name in 'abcd'[:s.n]):
                yield label, t


def formatters(s):
    """A numeral may have a radix prefix and/or explicitly quoted delimiters."""
    markers = set(re.findall(r"""['"]([a-z0-9_.:!#-]{1,8})['"]""", s.text))
    wrappers = [('', '')]
    if len(markers) <= 4 and s.score('prefix|start|begin|suffix|end|surround|wrap'):
        for x in sorted(markers):
            wrappers.extend([(x, ''), ('', x), (x, x)])
    for cue, letter in (('binary|base 2', 'b'), ('hex|base 16', 'x'), ('octal|base 8', 'o')):
        credit = s.score(cue)
        if not credit:
            continue
        for left, right in wrappers:
            for spec in (letter, '#'+letter):
                code = f'format(@, {spec!r})'
                if left:
                    code = f'{left!r} + ' + code
                if right:
                    code += f' + {right!r}'
                def render(x, l=left, r=right, fmt=spec):
                    return l + format(x, fmt) + r
                yield code, render, credit


def conversions(s):
    if s.n == 1 and s.supports(0, str, int, float):
        if s.supports(0, str):
            if not s.score('number|integer|round|float|decimal'):
                return
            source = Term(primitive('float',operands(s),'float(@0)',float,NUMBER))
        else:
            source = Term(operands(s)[0])
    elif (s.n == 2 and all(s.supports(i, int, float) for i in (0, 1))
          and s.score('mean|average|midpoint|middle')):
        source = Term(Expr('/',(Expr('+',operands(s)),Expr('literal',value=2))),1)
        yield source
    else:
        return
    numbers = [source]
    for cue, code, fn in (
            ('round|nearest|closest', 'round(@)', round),
            (r'floor|\bdown\b', 'math.floor(@)', math.floor),
            (r'ceil|\bup\b', 'math.ceil(@)', math.ceil),
            ('away from zero|half up', 'int(math.copysign(math.floor(abs(@) + 0.5), @))',
             lambda x: int(math.copysign(math.floor(abs(x) + 0.5), x)))):
        if s.score(cue) and not (s.n == 1 and s.supports(0, int)):
            value = Term(primitive('rounding',(source.root,),code.replace('@','@0'),fn,NUMBER),source.support+s.score(cue))
            yield value
            numbers.append(value)
    if any(type(y) is str for y in s.target):
        for number in numbers:
            for code, fn, credit in formatters(s):
                yield Term(primitive('format',(number.root,),code.replace('@','@0'),fn,TEXT),number.support+credit)


def powers(s):
    if not all(s.supports(i, int) for i in range(s.n)):
        return
    def power(pattern,fn,score,output=FLAG):
        return Term(primitive('power',operands(s),pattern,fn,output),score)
    if all(type(y) is bool for y in s.target):
        if s.n == 2 and s.score('power|exponent'):
            for target, base in [('@0','@1'), ('@1','@0')]:
                def holds(a, b, reverse=target=='@1'):
                    n, m = (b, a) if reverse else (a, b)
                    return any(m**k == n for k in range(abs(n).bit_length()+2))
                yield power(f'any({base}**k == {target} for k in range(abs({target}).bit_length()+2))',
                           holds, 1)
        if s.n == 1:
            for degree, cue in enumerate(('squar', 'cub', 'fourth', 'fifth', 'sixth'), 2):
                if s.score(cue):
                    def perfect(x, k=degree):
                        return (k % 2 or x >= 0) and round(abs(x)**(1/k))**k == abs(x)
                    prefix = '' if degree % 2 else '@0 >= 0 and '
                    yield power(prefix+f'round(abs(@0)**(1/{degree}))**{degree} == abs(@0)',
                               perfect, s.score(cue))
    if s.n == 2 and s.score(r'\bmod(?:ulo|ulus)?\b|remainder|%'):
        bases = re.findall(r'\b([0-9]{1,3})\s*(?:\^|\*\*|to the power)', s.text)
        for base in sorted(set(map(int, bases)))[:4]:
            yield power(f'pow({base}, @0, @1)', lambda a,b,x=base: pow(x,a,b),1,NUMBER)
            yield power(f'pow({base}, @1, @0)', lambda a,b,x=base: pow(x,b,a),1,NUMBER)
