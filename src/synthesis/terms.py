"""Factor synthesis goals by coordinate or by a witnessed partition of the examples.

A Term is an expression over the original parameters. Its evaluator is built
from bounded operations, never by compiling the emitted spelling. Only an
assembled program can be selected, by the shared world's full-example check.
"""
from dataclasses import dataclass
from itertools import combinations, product
import math
import operator
import re

from compositional_code import equal, prime
from synthesis.views import filters


@dataclass(frozen=True)
class Proposal:
    steps: tuple
    body: str
    evaluate: object
    support: float
    program: object = None

    @classmethod
    def typed(cls,flow,support):
        return cls(flow.labels,'return '+flow.python('abcd'),flow.run,support,flow)


@dataclass(frozen=True)
class Term:
    code: str
    run: object
    support: float = 0

    def map(self, template, fn, credit):
        return Term(template.replace('@', self.code), lambda *xs: fn(self.run(*xs)),
                    self.support + credit)


def fits(term, cases):
    try:
        return all(equal(term.run(*xs), y) for xs, y in cases)
    except (ArithmeticError, IndexError, TypeError, ValueError):
        return False


def partition(predicate, yes, no):
    def apply(*xs):
        return (yes if predicate.run(*xs) else no).run(*xs)
    return Term(f'({yes.code} if {predicate.code} else {no.code})', apply,
                predicate.support + (yes.support + no.support) / 2)


def guards(s):
    if s.supports(0, int) and s.score(r'\bprime|primality'):
        yield Term('a >= 2 and all(a % k for k in range(2, math.isqrt(a)+1))',
                   lambda a, *_: prime(a), 1)
    if s.n >= 2 and s.supports(0, int, float) and s.supports(1, int, float):
        if s.score('greater|exceed|less|larger|smaller|[<>]'):
            yield Term('a > b', lambda a, b, *_: a > b, s.score('greater|exceed|larger|>'))
            yield Term('a < b', lambda a, b, *_: a < b, s.score('less|smaller|<'))
    if s.score('even|odd|parity'):
        values = []
        if s.supports(0, int):
            values.append(Term('a', lambda a, *_: a))
        if s.n == 1 and s.supports(0, list, tuple):
            values.append(Term('len(a)', len, s.score('length|size')))
            if all(type(x) is int for (a,) in s.values for x in a):
                values.append(Term('sum(a)', sum, s.score('sum|total')))
                for code, fn, cue in (
                        ('a[0]', lambda a: a[0], 'first|start'),
                        ('a[-1]', lambda a: a[-1], 'last|end'),
                        ('a[0]+a[-1]', lambda a: a[0]+a[-1], 'first.*last|last.*first')):
                    credit = s.score(cue)
                    if '+' in code:
                        credit += s.score('sum|total')
                    values.append(Term(f'({code} if a else 0)', lambda a, f=fn: f(a) if a else 0,
                                       credit))
        for v in values:
            yield v.map('(@) % 2 == 0', lambda n: n % 2 == 0, 1)
    if s.n == 1 and s.supports(0, str):
        for name, fn, cue in (
                ('isalpha', str.isalpha, 'letter|alpha'),
                ('isdigit', str.isdigit, 'digit|numeric'),
                ('isupper', str.isupper, 'upper|capital'),
                ('islower', str.islower, 'lower')):
            if s.score(cue):
                credit = s.score(rf'\b(?:any|no|has|contains?)\s+(?:{cue})')
                yield Term(f'any(x.{name}() for x in a)', lambda a, f=fn: any(map(f, a)), 1 + credit)


def leaves(s):
    for i, name in enumerate('abcd'[:s.n]):
        yield Term(name, lambda *xs, j=i: xs[j])
    if s.n == 1 and s.supports(0, str, list, tuple):
        yield Term('a[::-1]', lambda a: a[::-1], s.score('revers|backward'))
        if s.supports(0, str):
            for name in ('upper', 'lower', 'swapcase', 'strip', 'title'):
                cue = 'swap|invert|toggle|reverse (?:its |the )?case' if name=='swapcase' else name
                yield Term(f'a.{name}()', getattr(str, name), s.score(cue))
        if s.score('sort|order'):
            yield Term('sorted(a)', sorted, 1)
            yield Term('sorted(a, reverse=True)', lambda a: sorted(a, reverse=True), 1)
    if all(s.supports(i, int, float) for i in range(s.n)):
        yield from arithmetic(s)
    if s.n == 1 and s.supports(0, list, tuple) and all(
            type(x) in (int, float) for (a,) in s.values for x in a):
        yield from reductions(s)


def arithmetic(s):
    """Expressions of up to two binary operations, using each argument at most once."""
    operands = [Term(name, lambda *xs, j=i: xs[j]) for i, name in enumerate('abcd'[:s.n])]
    for u, v in combinations(operands, 2):
        parts = [Term(f'{op.__name__}({u.code}, {v.code})',
                      lambda *xs, f=op, l=u, r=v: f(l.run(*xs), r.run(*xs)))
                 for op in (min, max)]
        yield from parts
        for x, y in [(u, v), (v, u)]:
            yield Term(f'({x.code} - {y.code})', lambda *xs, l=x, r=y: l.run(*xs)-r.run(*xs))
        yield Term(f'({u.code} + {v.code})', lambda *xs, l=u, r=v: l.run(*xs)+r.run(*xs))
        for t in operands:
            if t in (u, v):
                continue
            for p in parts:
                for sign, op in [('+', operator.add), ('-', operator.sub)]:
                    yield Term(f'({t.code} {sign} {p.code})',
                               lambda *xs, f=op, l=t, r=p: f(l.run(*xs), r.run(*xs)))
        # Clamp a difference at zero.
        for x, y in [(u, v), (v, u)]:
            yield Term(f'max(0, {x.code} - {y.code})',
                       lambda *xs, l=x, r=y: max(0, l.run(*xs)-r.run(*xs)))


def reductions(s):
    for name, test, pred, credit in filters(s):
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
                expr = f'{fn.__name__}((x for x in a if {test}), default={default!r})'
                def select(a, op=fn, f=pred, d=default):
                    return op((x for x in a if f(x)), default=d)
                yield Term(expr, select, credit + binding + s.score(cue))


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
        left, right = ('(', ')') if form is tuple else ('[', ']')
        code = left + ', '.join(t.code for t in parts) + right
        yield Term(code, lambda *xs, ts=parts: form(t.run(*xs) for t in ts),
                   sum(t.support for t in parts))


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
                yield partition(g, yes, no)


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
            terms.append(Term(repr(value), lambda *xs, v=value: v, 1))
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
            source = Term('float(a)', float)
        else:
            source = Term('a', lambda a: a)
    elif (s.n == 2 and all(s.supports(i, int, float) for i in (0, 1))
          and s.score('mean|average|midpoint|middle')):
        source = Term('((a + b) / 2)', lambda a, b: (a+b)/2, 1)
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
            value = source.map(code, fn, s.score(cue))
            yield value
            numbers.append(value)
    if any(type(y) is str for y in s.target):
        for number in numbers:
            for code, fn, credit in formatters(s):
                yield number.map(code, fn, credit)


def powers(s):
    if not all(s.supports(i, int) for i in range(s.n)):
        return
    if all(type(y) is bool for y in s.target):
        if s.n == 2 and s.score('power|exponent'):
            for target, base in [('a','b'), ('b','a')]:
                def holds(a, b, reverse=target=='b'):
                    n, m = (b, a) if reverse else (a, b)
                    return any(m**k == n for k in range(abs(n).bit_length()+2))
                yield Term(f'any({base}**k == {target} for k in range(abs({target}).bit_length()+2))',
                           holds, 1)
        if s.n == 1:
            for degree, cue in enumerate(('squar', 'cub', 'fourth', 'fifth', 'sixth'), 2):
                if s.score(cue):
                    def perfect(x, k=degree):
                        return (k % 2 or x >= 0) and round(abs(x)**(1/k))**k == abs(x)
                    prefix = '' if degree % 2 else 'a >= 0 and '
                    yield Term(prefix+f'round(abs(a)**(1/{degree}))**{degree} == abs(a)',
                               perfect, s.score(cue))
    if s.n == 2 and s.score(r'\bmod(?:ulo|ulus)?\b|remainder|%'):
        bases = re.findall(r'\b([0-9]{1,3})\s*(?:\^|\*\*|to the power)', s.text)
        for base in sorted(set(map(int, bases)))[:4]:
            yield Term(f'pow({base}, a, b)', lambda a,b,x=base: pow(x,a,b), 1)
            yield Term(f'pow({base}, b, a)', lambda a,b,x=base: pow(x,b,a), 1)
