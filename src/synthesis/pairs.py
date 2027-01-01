"""Views of aligned values or key/count pairs, with typed map and reduce operations."""
from collections import Counter
import operator
import statistics

from synthesis.terms import Proposal


def pairs(s):
    if s.n == 2 and s.supports(1, list, tuple, str):
        yield 'align', 'zip(a, b)', zip, s.score('each|element|correspond|pair|position')
    if s.n != 1:
        return
    yield 'neighbors', 'zip(a, a[1:])', lambda a: zip(a, a[1:]), s.score('neighbor|consecutive|adjacent')
    yield 'reflect', 'zip(a[:len(a)//2], reversed(a))', (
        lambda a: zip(a[:len(a)//2], reversed(a))), s.score('palindrom|mirror|backward|symmetr')
    for offset, start in ((0, 0), (0, 1), (1, 1)):
        code = f'enumerate(a[{offset}:], {start})'
        yield 'position', code, lambda a, k=offset, i=start: enumerate(a[k:], i), (
            s.score('position|index|coefficient|weight|indice'))


def maps(s):
    yield 'x != y', operator.ne, s.score('different|change|mismatch|distance')
    yield 'x == y', operator.eq, s.score('equal|match|same')
    if all(type(x) in (int, float) for args in s.values for seq in args for x in seq):
        for expr, fn, cue in (
                ('x*y', operator.mul, r'product|multipl|weight|derivative|\*'),
                ('x+y', operator.add, 'add|sum|plus'),
                ('y-x', lambda x,y: y-x, 'difference|subtract|change'),
                ('abs(x-y)', lambda x,y: abs(x-y), 'absolute|gap|distance')):
            yield expr, fn, s.score(cue)
    if all(type(x) in (str, int) and x in (0, 1, '0', '1')
           for args in s.values for seq in args for x in seq):
        for token, op, cue in (('^', operator.xor, 'xor|exclusive'), ('&', operator.and_, 'and'),
                               ('|', operator.or_, 'or')):
            if s.score(rf'\b(?:{cue})\b'):
                yield f'int(x) {token} int(y)', lambda x, y, f=op: f(int(x), int(y)), 1


def aggregate(s):
    for kind, template, fn in (
            (list, 'list(@)', list), (str, '"".join(map(str, @))', lambda z: ''.join(map(str, z))),
            (int, 'sum(@)', sum), (bool, 'all(@)', all), (bool, 'any(@)', any)):
        if all(type(y) is kind for y in s.target):
            yield template, fn


def alignments(s):
    if not all(s.supports(i, list, tuple, str) for i in range(s.n)):
        return
    for label, code, view, support in pairs(s):
        for expr, fn, credit in maps(s):
            if not credit and (not support or len(s.cases) < 2):
                continue
            for template, op in aggregate(s):
                body = 'return ' + template.replace('@', f'({expr} for x, y in {code})')
                def run(*xs, source=view, f=fn, reduce=op):
                    return reduce(f(x, y) for x, y in source(*xs))
                yield Proposal((label, expr, template), body, run, credit+support)


def scales(s):
    """Broadcast a shift and a scale selected from summaries of the same series."""
    if not (s.n == 1 and s.supports(0, list, tuple) and s.score('scale|linear|normali|standardiz')
            and all(type(y) is list for y in s.target)
            and all(type(x) in (int, float) for (a,) in s.values for x in a)):
        return
    for center, get_center in [('0', lambda _: 0), ('min(a)', min), ('max(a)', max),
                               ('statistics.mean(a)', statistics.mean)]:
        for scale, get_scale in [('max(a) - min(a)', lambda a: max(a)-min(a)), ('max(a)', max),
                                 ('sum(a)', sum), ('statistics.pstdev(a)', statistics.pstdev)]:
            def transform(a, f=get_center, g=get_scale):
                lo, width = f(a), g(a)
                return [(x-lo)/width for x in a]
            body = f'center = {center}\nscale = {scale}\nreturn [(x-center)/scale for x in a]'
            yield Proposal(('subtract '+center, 'divide by '+scale), body, transform, 1)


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
    sources = [('a', lambda a: a)]
    if s.supports(0, str):
        sources.append(('a.split()', str.split))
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
    for source, tokens in sources:
        for setup, test, condition, credit in count_filters(s):
            for expr, finish in outputs:
                def run(a, get=tokens, where=condition, end=finish):
                    counts = Counter(get(a))
                    accept = where(counts)
                    return end({k:v for k,v in counts.items() if accept(k,v)})
                body = (f'counts = collections.Counter({source})\n{setup}'
                        f'selected = {{x:n for x,n in counts.items() if {test}}}\nreturn {expr}')
                yield Proposal(('count '+source, test, expr), body, run, 1+credit)


def candidates(s):
    yield from alignments(s)
    yield from groups(s)
    yield from scales(s)
