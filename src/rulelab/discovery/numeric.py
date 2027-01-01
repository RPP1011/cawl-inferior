"""Scalar and recurrence productions."""
import math
import re
from rulelab.discovery.support import limited, prime, digits


def numeric(problem):
    offer = problem.offer
    for code, fn, cue in [
        ('abs(a)', abs, r'absolute|magnitude'),
        ('math.floor(a)', math.floor, r'floor|round down'),
        ('math.ceil(a)', math.ceil, r'ceil|round up'),
        ('round(a)', round, r'nearest integer|round(?:ed)?\b'),
        ('a - int(a)', lambda a: a - int(a), r'fractional|decimal (?:part|portion)|after (?:the )?decimal'),
        ('a % 1', lambda a: a % 1, r'fractional'),
        ('int(a)', int, r'integer (?:part|portion)|truncate|before (?:the )?decimal'),
        ('a ** 2', lambda a: a ** 2, r'square(?:d)?\b'),
        ('a ** 3', lambda a: a ** 3, r'cube(?:d)?\b'),
        ('math.sqrt(a)', math.sqrt, r'square root|sqrt'),
        ('a > 0', lambda a: a > 0, r'positive'),
        ('a < 0', lambda a: a < 0, r'negative'),
        ('a % 2 == 0', lambda a: a % 2 == 0, r'\beven\b'),
        ('a % 2 != 0', lambda a: a % 2 != 0, r'\bodd\b'),
        ('a >= 0 and math.isqrt(a) ** 2 == a', lambda a: a>=0 and math.isqrt(a)**2 == a, r'perfect square|square (?:number|of)'),
        ('a >= 2 and all(a % d for d in range(2, math.isqrt(a) + 1))', prime, r'\bprime\b|primality'),
        ('a > 0 and (a & (a - 1)) == 0', lambda a: a>0 and a & (a-1)==0, r'power of (?:two|2)'),
        ('math.factorial(a)', lambda a: math.factorial(limited(a, 500)), r'factorial'),
        ('a * (a + 1) // 2', lambda a: a*(a+1)//2, r'sum.*(?:1 to|first|integers)|triangular'),
        ('a * (a + 1) * (2 * a + 1) // 6', lambda a: a*(a+1)*(2*a+1)//6, r'sum.*squares'),
        ('len(str(abs(a)))', lambda a: len(str(abs(a))), r'number of digits|digit count|count digits'),
        ('sum(map(int, str(abs(a))))', lambda a: sum(digits(a)), r'sum.*digits|digit sum'),
        ('math.prod(map(int, str(abs(a))))', lambda a: math.prod(digits(a)), r'product.*digits|multiply.*digits'),
        ('int(str(abs(a))[::-1])', lambda a: int(str(abs(a))[::-1]), r'reverse.*digits|reverse.*number'),
        ('str(a) == str(a)[::-1]', lambda a: str(a) == str(a)[::-1], r'palindrom'),
        ('str(a)', str, r'convert.*string|string representation'),
        ('bin(a)[2:]', lambda a: bin(a)[2:], r'binary|base (?:2|two)'),
        ('hex(a)[2:]', lambda a: hex(a)[2:], r'hexadecimal|base 16'),
        ('bin(a).count("1")', lambda a: bin(a).count('1'), r'popcount|hamming weight|number of ones|set bits'),
        ('list(range(a))', lambda a: list(range(limited(a))), r'from (?:zero|0)|range'),
        ('list(range(1, a + 1))', lambda a: list(range(1, limited(a)+1)), r'from (?:one|1)|first.*integers'),
        ('list(range(a + 1))', lambda a: list(range(limited(a)+1)), r'from (?:zero|0).*inclus'),
        ('list(range(a, 0, -1))', lambda a: list(range(limited(a),0,-1)), r'countdown|descending'),
        ('[x * x for x in range(1, a + 1)]', lambda a: [x*x for x in range(1,limited(a)+1)], r'perfect squares|squares.*from'),
        ('[d for d in range(1, a + 1) if a % d == 0]', lambda a: [d for d in range(1,limited(a)+1) if a%d==0], r'\bfactors\b|\bdivisors\b'),
        ('max((d for d in range(1, a) if a % d == 0), default=1)', lambda a: max((d for d in range(1,limited(a,50000)) if a%d==0), default=1), r'(?:largest|greatest|biggest).*divisor'),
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
            end = 'a + 1' if plus else 'a'
            problem.leaf(f'[x for x in range(2, {end}) if all(x % d for d in range(2, math.isqrt(x) + 1))]',
                     lambda a,plus=plus: [x for x in range(2,limited(a)+plus) if prime(x)],
                     [(r'primes?\b', 4), (r'up to|inclusive' if plus else r'less than|below|smaller than', 2)])
    if problem.score(r'fibo|tribo|recurr|sequence|series|previous|preceding|sum of (?:last|the last)'):
        recurrence(problem)
    if problem.score(r'join|space|separat|range|string'):
        for start in (0, 1):
            for offset in (0, 1):
                for sep, cue in [(' ', 'space'), (', ', 'comma'), ('', 'concatenat')]:
                    end = 'a' if not offset else 'a + 1'
                    problem.leaf(f'{sep!r}.join(map(str, range({start}, {end})))', lambda a,sep=sep,start=start,offset=offset: sep.join(map(str,range(start,limited(a)+offset))),
                             [(cue, 2), ('join|separat|string', 3), (r'from 0|from zero' if start==0 else r'from 1|from one', 1), (r'inclusive' if offset else r'exclusive', 1)])
    if problem.score(r'(?:even|odd).*digits?|digits?.*(?:even|odd)'):
        for p in (0, 1):
            for kind, op in [('count', len), ('sum', sum), ('product', math.prod)]:
                spelling = {'count':'len', 'sum':'sum', 'product':'math.prod'}[kind]
                expr = f'{spelling}([int(x) for x in str(abs(a)) if int(x) % 2 == {p}])'
                problem.leaf(expr, lambda a,op=op,p=p: op([x for x in digits(a) if x%2==p]), [('odd' if p else 'even', 3), (kind, 3), ('digit',1)])
        offer(r'even and odd|even.*odd digit', 'tuple(sum(1 for x in str(abs(a)) if int(x) % 2 == p) for p in (0, 1))', lambda a: tuple(sum(x%2==p for x in digits(a)) for p in (0,1)), 8)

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
