"""Multiple operand productions."""
import itertools
import math
import operator
import statistics
from rulelab.discovery.support import limited, prime


def multi(problem):
    offer = problem.offer
    if problem.n >= 3:
        args = ', '.join('abcd'[:problem.n])
        if all(problem.supports(i,int,float) for i in range(problem.n)):
            for spelling, operation, cue in [('max',max,'largest|maximum|greatest'), ('min',min,'minimum|smallest|least'), ('statistics.median',statistics.median,'median|middle')]:
                offer(cue, f'{spelling}([{args}])', lambda *xs,operation=operation: operation(xs))
            offer(r'sum|total', f'sum([{args}])', lambda *xs: sum(xs))
            offer(r'average|mean', f'statistics.mean([{args}])', lambda *xs: statistics.mean(xs))
            offer(r'product|multiply', f'math.prod([{args}])', lambda *xs: math.prod(xs))
            offer(r'distinct|different|unique', f'len(set([{args}])) == {problem.n}', lambda *xs: len(set(xs))==len(xs))
            offer(r'are equal|identical|all the same', f'len(set([{args}])) == 1', lambda *xs: len(set(xs))==1)
            if problem.n == 3:
                offer('between|clamp|limit|bound', 'max(b, min(c, a))', lambda a,b,c:max(b,min(c,a)))
                offer(r'between|range', 'b <= a <= c', lambda a,b,c:b <= a <= c)
                offer(r'between|range', 'a <= b <= c', lambda a,b,c:a <= b <= c)
                offer(r'sum.*(?:other|remaining)|sum.*two', 'a + b == c or b + c == a or a + c == b', lambda a,b,c:a+b==c or b+c==a or a+c==b)
                offer(r'linear|multiply.*add', 'a * b + c', lambda a,b,c:a*b+c)
                offer(r'modulo|remainder|power', 'pow(a, b, c)', lambda a,b,c:pow(a,limited(b,10**9),c))
                offer(r'valid triangle|form a triangle', 'min(a,b,c) > 0 and a+b+c > 2*max(a,b,c)', lambda a,b,c:min(a,b,c)>0 and a+b+c>2*max(a,b,c))
                offer(r'right.*triangle|pythagor', 'x, y, z = sorted((a, b, c))\nreturn x > 0 and x*x + y*y == z*z', lambda *xs:min(xs)>0 and sum(x*x for x in xs)==2*max(xs)**2, 7, True)
                if problem.score('area|heron'):
                    def area(a,b,c):
                        s = (a+b+c)/2
                        if min(a,b,c)<=0 or s <= max(a,b,c):
                            return -1
                        return math.sqrt(s*(s-a)*(s-b)*(s-c))
                    for places in [None, 2, 1, 3]:
                        expr = 'math.sqrt(s * (s-a) * (s-b) * (s-c))'
                        if places is not None:
                            expr = f'round({expr}, {places})'
                        code = 's = (a+b+c)/2\nif min(a,b,c) <= 0 or s <= max(a,b,c):\n    return -1\nreturn ' + expr
                        problem.leaf(code, lambda *xs,places=places: area(*xs) if places is None else round(area(*xs),places),
                                 [('area|heron',6),(r'round|decimal' if places==2 else '', 2)], body=True)
            if problem.n == 4:
                offer(r'distance|euclidean', 'math.hypot(a-c, b-d)',lambda a,b,c,d:math.hypot(a-c,b-d))
                offer(r'overlap|intersect', 'max(0, min(b,d)-max(a,c))',lambda a,b,c,d:max(0,min(b,d)-max(a,c)))
        if problem.n==3 and problem.supports(0,str):
            offer(r'replace|substitute', 'a.replace(b, c)', lambda a,b,c: a.replace(b,c))
            offer(r'slice|substring', 'a[b:c]', lambda a,b,c: a[b:c])
        if problem.n==3 and problem.supports(0,list,tuple):
            offer(r'between|within|range', '[x for x in a if b <= x <= c]', lambda a,b,c:[x for x in a if b<=x<=c])
        return
    if problem.supports(0,int,float) and problem.supports(1,int,float):
        for expr, fn, cue in [
            ('a + b', operator.add, r'add|sum|total|plus'),
            ('a - b', operator.sub, r'subtract|difference|minus'),
            ('abs(a - b)', lambda a,b: abs(a-b), r'absolute difference|distance'),
            ('a * b', operator.mul, r'multiply|product|area of.*rectangle'),
            ('a / b', operator.truediv, r'divide|quotient|ratio'),
            ('a // b', operator.floordiv, r'integer division|floor|quotient'),
            ('a % b', operator.mod, r'remainder|modulo'),
            ('divmod(a,b)', divmod, r'quotient.*remainder'),
            ('a % b == 0', lambda a,b:a%b==0, r'divisible|multiple of'),
            ('(a + b) / 2', lambda a,b:(a+b)/2, r'mean|average|midpoint'),
            ('(a + b) // 2', lambda a,b:(a+b)//2, r'average|midpoint'),
            ('a ** b', lambda a,b:a**limited(b,128), r'power|exponent'),
            ('math.gcd(a, b)', math.gcd, r'\bgcd\b|greatest common divisor|highest common factor'),
            ('math.lcm(a, b)', math.lcm, r'\blcm\b|least common multiple|lowest common multiple'),
            ('min(a, b)', min, r'minimum|smaller|lesser'),
            ('max(a, b)', max, r'maximum|larger|greater'),
            ('a * b / 2', lambda a,b:a*b/2, r'area.*triangle|triangle.*area|base.*height'),
            ('math.hypot(a, b)', math.hypot, r'hypotenuse|euclidean|diagonal|distance'),
            ('2 * (a + b)', lambda a,b:2*(a+b), r'perimeter'),
            ('a == b', operator.eq, r'equal|same'),
            ('a > b', operator.gt, r'greater than|larger than'),
            ('a < b', operator.lt, r'less than|smaller than'),
            ('math.comb(a, b)', lambda a,b:math.comb(limited(a),limited(b)), r'combination|binomial|choose'),
            ('math.perm(a, b)', lambda a,b:math.perm(limited(a,100),limited(b,100)), r'permutation'),
            ('list(range(a, b))', lambda a,b:list(range(a,b)) if b-a<4096 else None, r'from.*to|range'),
            ('list(range(a, b + 1))', lambda a,b:list(range(a,b+1)) if b-a<4096 else None, r'inclusive|between'),
            ('(b-a+1)*(a+b)//2', lambda a,b:(b-a+1)*(a+b)//2, r'sum.*between|sum.*from'),
            ('int(str(a)[-1]) * int(str(b)[-1])', lambda a,b:int(str(a)[-1])*int(str(b)[-1]), r'last digits?|units digits?'),
        ]:
            offer(cue, expr, fn)
        if problem.score(r'base|radix'):
            def convert(n, base):
                if not (2 <= base <= 36 and type(n) is int and type(base) is int):
                    raise ValueError
                s, sign, n = '', '-' if n<0 else '', abs(n)
                while n:
                    n, d = divmod(n, base)
                    s = '0123456789abcdefghijklmnopqrstuvwxyz'[d] + s
                return sign + (s or '0')
            offer(r'base|radix', """if not 2 <= b <= 36:
    raise ValueError("base must be between 2 and 36")
s, sign, a = '', '-' if a < 0 else '', abs(a)
while a:
    a, digit = divmod(a, b)
    s = '0123456789abcdefghijklmnopqrstuvwxyz'[digit] + s
return sign + (s or '0')""", convert, 7, True)
        if problem.score(r'between|interval|range|even|odd|prime|divisible'):
            for pred, test, cue in [('x % 2 == 0',lambda x:x%2==0,'even'), ('x % 2 != 0',lambda x:x%2!=0,'odd'), ('x >= 2 and all(x % d for d in range(2, math.isqrt(x)+1))',prime,'prime')]:
                def filtered(a,b,test=test):
                    limited(abs(b-a), 2048)
                    return [x for x in range(min(a,b),max(a,b)+1) if test(x)]
                basis = '[x for x in range(min(a, b), max(a, b) + 1) if ' + pred + ']'
                problem.leaf(basis, filtered, [(cue,4), ('between|range|interval',2)])
                problem.leaf('sum(' + basis + ')', lambda a,b,filtered=filtered:sum(filtered(a,b)), [(cue,4), ('sum',3)])
                problem.leaf('len(' + basis + ')', lambda a,b,filtered=filtered:len(filtered(a,b)), [(cue,4), ('count|number of',3)])
    if problem.supports(0,list,tuple,str):
        for expr, fn, cue in [
            ('a.count(b)', lambda a,b:a.count(b), r'count|occurrences|number of times|appears'),
            ('b in a', lambda a,b:b in a, r'contains?|exists?|member|present|substring'),
            ('a.index(b) if b in a else -1', lambda a,b:a.index(b) if b in a else -1, r'index|first occurrence|find'),
            ('a[:b]', lambda a,b:a[:b], r'first|prefix'),
            ('a[-b:]', lambda a,b:a[-b:], r'last|suffix'),
            ('a[::b]', lambda a,b:a[::b], r'every|step'),
            ('a[b:]+a[:b]', lambda a,b:a[b:]+a[:b], r'rotate.*left|shift.*left'),
            ('a[-b:]+a[:-b]', lambda a,b:a[-b:]+a[:-b], r'rotate.*right|shift.*right'),
            ('[a[i:i+b] for i in range(0, len(a), b)]', lambda a,b:[a[i:i+b] for i in range(0,len(a),b)], r'chunks?|partition|divide into|groups of'),
            ('[a[i:i+b] for i in range(len(a)-b+1)]', lambda a,b:[a[i:i+b] for i in range(limited(len(a)-b+1))], r'substrings?|windows?|consecutive'),
            ('sorted(a)[:b]', lambda a,b:sorted(a)[:b], r'smallest|lowest'),
            ('sorted(a)[-b:] if b else []', lambda a,b:sorted(a)[-b:] if b else [], r'largest|highest|top|maximum'),
            ('sorted(a, reverse=True)[:b]', lambda a,b:sorted(a,reverse=True)[:b], r'top|largest|greatest'),
            ('sorted(a)[b-1]', lambda a,b:sorted(a)[b-1], r'kth smallest|k.th smallest'),
            ('sorted(a)[-b]', lambda a,b:sorted(a)[-b], r'kth largest|k.th largest'),
            ('[b] * max(0, len(a)-1)', lambda a,b:[b]*max(0,len(a)-1), r'fill|repeat'),
            ('[z for i,x in enumerate(a) for z in ([b,x] if i else [x])]', lambda a,b:list(itertools.chain.from_iterable([b,x] if i else [x] for i,x in enumerate(a))), r'insert.*between|intersperse|separator|delimiter'),
        ]:
            offer(cue, expr, fn)
    if problem.supports(0,list,tuple,str) and problem.supports(1,list,tuple,str):
        for expr, fn, cue in [
            ('a + b', operator.add, r'concatenate|append|combine|join|merge'),
            ('sorted(a+b)', lambda a,b:sorted(a+b), r'merge.*sort|sorted.*merge'),
            ('sorted(set(a) & set(b))', lambda a,b:sorted(set(a)&set(b)), r'intersection|common|both'),
            ('sorted(set(a) | set(b))', lambda a,b:sorted(set(a)|set(b)), r'union|all distinct'),
            ('sorted(set(a) - set(b))', lambda a,b:sorted(set(a)-set(b)), r'difference|in.*but not'),
            ('sorted(set(a) ^ set(b))', lambda a,b:sorted(set(a)^set(b)), r'symmetric difference|exactly one'),
            ('set(a) == set(b)', lambda a,b:set(a)==set(b), r'same (?:set|elements|characters)|sets? equal'),
            ('sorted(a) == sorted(b)', lambda a,b:sorted(a)==sorted(b), r'anagrams?|permutation|same multiset'),
            ('list(zip(a, b))', lambda a,b:list(zip(a,b)), r'zip|pairs'),
            ('[z for pair in zip(a, b) for z in pair]', lambda a,b:[z for pair in zip(a,b) for z in pair], r'interleave|alternat'),
            ('dict(zip(a,b))', lambda a,b:dict(zip(a,b)), r'dictionary|mapping'),
            ('sum(x != y for x,y in zip(a,b))', lambda a,b:sum(x!=y for x,y in zip(a,b)), r'hamming|different positions|mismatch'),
            ('[x+y for x,y in zip(a,b)]', lambda a,b:[x+y for x,y in zip(a,b)], r'element.?wise sum|pairwise.*add'),
            ('[x-y for x,y in zip(a,b)]', lambda a,b:[x-y for x,y in zip(a,b)], r'element.?wise difference|subtract'),
        ]:
            offer(cue, expr, fn)
        if all(all(type(x) in (int,float) for x in a+b) for a,b in problem.values if type(a)==type(b)) and problem.supports(0,list) and problem.supports(1,list):
            problem.offer(r'dot product|inner product|scalar product','sum(x*y for x,y in zip(a,b))',lambda a,b:sum(operator.mul(float(x),float(y)) for x,y in zip(a,b)))
        if problem.supports(0,str) and problem.supports(1,str):
            for expr, fn, cue in [
                ('a.startswith(b)', str.startswith, r'starts?|prefix'),
                ('a.endswith(b)', str.endswith, r'ends?|suffix'),
                ('a.split(b)', str.split, r'split|delimiter'),
                ('sum(a.startswith(b, i) for i in range(len(a)))', lambda a,b:sum(a.startswith(b,i) for i in range(len(a))),r'overlap|substring.*occur|occurrences.*substring'),
                ('[i for i in range(len(a)) if a.startswith(b, i)]', lambda a,b:[i for i in range(len(a)) if a.startswith(b,i)],r'indices|positions'),
                ('a.casefold() == b.casefold()', lambda a,b:a.casefold()==b.casefold(), r'case.insensitive|ignoring case'),
                ('a.replace(b, "")',lambda a,b:a.replace(b,''),r'remove|delete'),
                ('len(a) == len(b) and b in a+a', lambda a,b:len(a)==len(b) and b in a+a,r'cyclic|rotation'),
            ]:
                offer(cue,expr,fn)
    if problem.supports(0,list,tuple) and problem.supports(1,str):
        problem.offer('join|separat|delimiter', 'b.join(a)', lambda a,b:b.join(a))
