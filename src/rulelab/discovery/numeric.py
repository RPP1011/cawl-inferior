"""Scalar and recurrence productions."""
import math
import re
from rulelab.discovery.support import limited
from rulelab.composition import apply, bind_value, compose, item, literal, pipeline
from rulelab.flow.expression import Expr


def increment(a):
    return Expr('+',(a,literal(1)))


def decimal_digits(a):
    return apply(compose(a,('abs','stringify')),'decimal','map')


def divisors(a,stop):
    candidates = Expr('range',(literal(1),stop))
    divisible = Expr('==',(Expr('%',(a,item(candidates))),literal(0)))
    return apply(candidates,divisible,'keep')


def prime_test(a):
    candidates = Expr('range',(literal(2),increment(apply(a,'isqrt'))))
    divisible = Expr('==',(Expr('%',(a,item(candidates))),literal(0)))
    no_factors = apply(pipeline(candidates,predicate=divisible,finish='any'),'not')
    return Expr('if',(Expr('>=',(a,literal(2))),no_factors,Expr('boolean',value=False)))


def square_test(a):
    exact = Expr('==',(compose(a,('isqrt','square')),a))
    return Expr('if',(Expr('>=',(a,literal(0))),exact,Expr('boolean',value=False)))


def numeric(problem):
    offer = problem.offer
    for operation,cue in (
            ('abs', r'absolute|magnitude'),
            ('round', r'nearest integer|round(?:ed)?\b'),
            ('square', r'square(?:d)?\b'),
            ('cube', r'cube(?:d)?\b'),
            ('sqrt', r'square root|sqrt'),
            ('positive', r'positive'),
            ('negative', r'negative'),
            ('even', r'\beven\b'),
            ('odd', r'\bodd\b'),
            ('digits', r'number of digits|digit count|count digits'),
        ):
        problem.operation(operation,cue)
    problem.build(r'fractional|decimal (?:part|portion)|after (?:the )?decimal', lambda a:Expr('-',(a,apply(a,'truncate'))))
    problem.build(r'fractional', lambda a:Expr('%',(a,literal(1))))
    problem.build(r'integer (?:part|portion)|truncate|before (?:the )?decimal', lambda a:apply(a,'truncate'))
    problem.build(r'perfect square|square (?:number|of)', square_test)
    problem.build(r'\bprime\b|primality', prime_test)
    problem.build(r'sum.*(?:1 to|first|integers)|triangular', lambda a:Expr('//',(Expr('*',(a,increment(a))),literal(2))))
    problem.build(r'sum.*digits|digit sum', lambda a:apply(decimal_digits(a),'sum'))
    problem.build(r'product.*digits|multiply.*digits', lambda a:apply(decimal_digits(a),'product'))
    problem.build(r'reverse.*digits|reverse.*number', lambda a:compose(a,('abs','stringify','reverse','decimal')))
    problem.build(r'palindrom', lambda a:Expr('==',(apply(a,'stringify'),compose(a,('stringify','reverse')))))
    problem.build(r'convert.*string|string representation', lambda a:apply(a,'stringify'))
    problem.build(r'binary|base (?:2|two)', lambda a:Expr('after',(apply(a,'binary'),literal(2))))
    problem.build(r'hexadecimal|base 16', lambda a:Expr('after',(apply(a,'hexadecimal'),literal(2))))
    problem.build(r'popcount|hamming weight|number of ones|set bits', lambda a:Expr('count',(apply(a,'binary'),literal('1'))))
    problem.build(r'from (?:zero|0)|range', lambda a:Expr('range',(literal(0),a)))
    problem.build(r'from (?:one|1)|first.*integers', lambda a:Expr('range',(literal(1),increment(a))))
    problem.build(r'from (?:zero|0).*inclus', lambda a:Expr('range',(literal(0),increment(a))))
    problem.build(r'countdown|descending', lambda a:apply(Expr('range',(literal(1),increment(a))),'reverse'))
    problem.build(r'perfect squares|squares.*from', lambda a:apply(Expr('range',(literal(1),increment(a))),'square','map'))
    problem.build(r'\bfactors\b|\bdivisors\b', lambda a:divisors(a,increment(a)))
    problem.build(r'(?:largest|greatest|biggest).*divisor', lambda a:apply(Expr('concat',(Expr('stack',(literal(1),)),divisors(a,a))),'high'))
    for code, fn, cue in [
        ('math.floor(a)', math.floor, r'floor|round down'),
        ('math.ceil(a)', math.ceil, r'ceil|round up'),
        ('a > 0 and (a & (a - 1)) == 0', lambda a: a>0 and a & (a-1)==0, r'power of (?:two|2)'),
        ('math.factorial(a)', lambda a: math.factorial(limited(a, 500)), r'factorial'),
        ('a * (a + 1) * (2 * a + 1) // 6', lambda a: a*(a+1)*(2*a+1)//6, r'sum.*squares'),
    ]:
        offer(cue, code, fn)
    if not problem.supports(0, int):
        return
    if problem.score(r'prime|factor|divisor'):
        def factors(a):
            limited(a, 10**9)
            result, d = [], 2
            while d*d <= a:
                while a%d == 0:
                    result.append(d)
                    a //= d
                d += 1
            if a > 1:
                result.append(a)
            return result
        offer(r'factoriz|prime (?:factors?|divisors?)|factorisation', '''factors = []
d = 2
while d*d <= a:
    while a % d == 0:
        factors.append(d)
        a //= d
    d += 1
if a > 1:
    factors.append(a)
return factors''', factors, 7, True)
        for plus in (0, 1):
            def primes(a):
                xs = Expr('range',(literal(2),increment(a) if plus else a))
                return apply(xs,bind_value(item(xs),prime_test),'keep')
            bound = r'up to|inclusive' if plus else r'less than|below|smaller than'
            problem.build(r'primes?\b',primes,4,extra=[(bound,2)])
    if problem.score(r'fibo|tribo|recurr|sequence|series|previous|preceding|sum of (?:last|the last)'):
        recurrence(problem)
    if problem.score(r'join|space|separat|range|string'):
        for start in (0, 1):
            for offset in (0, 1):
                for sep, cue in [(' ', 'space'), (', ', 'comma'), ('', 'concatenat')]:
                    def series(a):
                        xs = Expr('range',(literal(start),increment(a) if offset else a))
                        return Expr('join_by',(apply(xs,'stringify','map'),literal(sep)))
                    problem.build(cue,series,2,extra=[
                        ('join|separat|string',3),
                        (r'from 0|from zero' if start==0 else r'from 1|from one',1),
                        (r'inclusive' if offset else r'exclusive',1)])
    if problem.score(r'(?:even|odd).*digits?|digits?.*(?:even|odd)'):
        for parity in ('even','odd'):
            for kind,op in [('count','size'),('sum','sum'),('product','product')]:
                problem.build(parity,lambda a:pipeline(decimal_digits(a),predicate=parity,finish=op),
                              3,extra=[(kind,3),('digit',1)])
        def counts(a):
            xs = decimal_digits(a)
            return Expr('record',tuple(pipeline(xs,predicate=p,finish='size') for p in ('even','odd')))
        problem.build(r'even and odd|even.*odd digit',counts,8)


def recurrence(problem):
    seeds = [(0,1), (1,1), (0,0,1), (0,1,1), (1,1,1)]
    initial = {}
    for i, v in re.findall(r'(?:\w+)\s*[\[(]\s*([0-5])\s*[\])]\s*=\s*(-?\d{1,4})\b', problem.text):
        initial[int(i)] = int(v)
    for xs,out in problem.cases:
        if type(out) == int and 0 <= xs[0] <= 5:
            initial[xs[0]] = out
    # Stop at the first gap. Later observations test the recurrence, and
    # must not be copied into its initial state.
    prefix = []
    while len(prefix) in initial:
        prefix.append(initial[len(prefix)])
    for width in range(2, len(prefix)+1):
        if any(args[0] >= width for args, _ in problem.cases):
            seeds.insert(0, tuple(prefix[:width]))
    for seed in dict.fromkeys(seeds):
        k = len(seed)
        pattern = r'fibo' if k==2 else (r'tribo' if k==3 else rf'\b{k}\b')
        for output, offset in [('vals[a]',1), ('vals[:a]',0), ('vals[:a + 1]',1), ('vals[a - 1]',0)]:
            def recurrence(a,seed=seed,k=k,offset=offset,output=output):
                limited(a,1000)
                vals = list(seed)
                for _ in range(k, a+offset):
                    vals.append(sum(vals[-k:]))
                return vals[:a+offset] if ':' in output else vals[a+offset-1]
            body = f'vals = {list(seed)!r}\nfor _ in range({k}, a + {offset}):\n    vals.append(sum(vals[-{k}:]))\nreturn {output}'
            cue = r'first|list' if ':' in output else r'nth|n.th|term|element'
            problem.leaf(body, recurrence, [(pattern,4), (r'previous|recurr|preceding',2), (cue,2)], weight=(2 if seed==seeds[0] else 0), body=True)
