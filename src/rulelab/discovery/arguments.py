"""Multiple operand productions."""
import math
from rulelab.composition import apply, bind_value, compose, fold, item, literal, pipeline
from rulelab.discovery.numeric import increment, prime_test
from rulelab.discovery.support import limited
from rulelab.flow.expression import Expr


def units(n):
    return Expr('%',(apply(n,'abs'),literal(10)))


def rotate(a,k):
    return Expr('concat',(Expr('after',(a,k)),Expr('before',(a,k))))


def intersperse(a,b):
    rows = apply(a,Expr('stack',(b,item(a))),'map')
    return Expr('after',(apply(rows,'flatten'),literal(1)))


def ordered_set(a):
    return compose(a,('unique','ascending'))


def members(a,b,include):
    test = Expr('contains',(b,item(a)))
    return ordered_set(apply(a,test if include else apply(test,'not'),'keep'))


def paired(a,b,op):
    rows = Expr('align',(a,b))
    row = item(rows)
    return apply(rows,Expr(op,(apply(row,'first'),apply(row,'second'))),'map')


def positions(a,b):
    indices = Expr('range',(literal(0),apply(a,'size')))
    suffix = Expr('after',(a,item(indices)))
    prefix = Expr('before',(suffix,apply(b,'size')))
    return apply(indices,Expr('==',(prefix,b)),'keep')


def additive_triple(a,b,c):
    checks = tuple(Expr('==',(Expr('+',(x,y)),z)) for x,y,z in ((a,b,c),(b,c,a),(a,c,b)))
    return apply(Expr('flags',checks),'any')


def right_triangle(*args):
    sides = Expr('stack',args)
    positive = apply(apply(sides,'low'),'positive')
    squares = pipeline(sides,transform='square',finish='sum')
    twice = Expr('*',(literal(2),compose(sides,('high','square'))))
    return apply(Expr('flags',(positive,Expr('==',(squares,twice)))),'all')


def area(operands,places):
    sides = Expr('stack',operands)
    half = Expr('/',(fold('+',operands),literal(2)))
    valid = Expr('flags',(compose(sides,('low','positive')),Expr('>',(half,apply(sides,'high')))))
    # A separate product over the gaps would reassociate floating-point factors.
    gaps = tuple(Expr('-',(half,side)) for side in operands)
    result = apply(fold('*',(half,*gaps)),'sqrt')
    if places is not None:
        result = Expr('round_to',(result,literal(places)))
    return Expr('if',(apply(valid,'all'),result,literal(-1)))


def interval(a,b,op,finish):
    ends = Expr('stack',(a,b))
    numbers = Expr('range',(apply(ends,'low'),increment(apply(ends,'high'))))
    test = bind_value(item(numbers),prime_test) if op=='prime' else op
    return pipeline(numbers,predicate=test,finish=finish)



def multi(problem):
    offer = problem.offer
    if problem.n >= 3:
        if all(problem.supports(i,int,float) for i in range(problem.n)):
            for reduction,cue in [('high','largest|maximum|greatest'),('low','minimum|smallest|least'),
                                  ('median','median|middle'),('sum','sum|total'),('mean','average|mean'),
                                  ('product','product|multiply'),('distinct','distinct|different|unique'),
                                  ('agree','are equal|identical|all the same')]:
                problem.build(cue,lambda *xs:apply(Expr('stack',xs),reduction))
            if problem.n == 3:
                offer('between|clamp|limit|bound', 'max(b, min(c, a))', lambda a,b,c:max(b,min(c,a)))
                offer(r'between|range', 'b <= a <= c', lambda a,b,c:b <= a <= c)
                offer(r'between|range', 'a <= b <= c', lambda a,b,c:a <= b <= c)
                problem.build(r'sum.*(?:other|remaining)|sum.*two',additive_triple)
                problem.build(r'linear|multiply.*add',lambda a,b,c:Expr('+',(Expr('*',(a,b)),c)))
                offer(r'modulo|remainder|power', 'pow(a, b, c)', lambda a,b,c:pow(a,limited(b,10**9),c))
                offer(r'valid triangle|form a triangle', 'min(a,b,c) > 0 and a+b+c > 2*max(a,b,c)', lambda a,b,c:min(a,b,c)>0 and a+b+c>2*max(a,b,c))
                problem.build(r'right.*triangle|pythagor',right_triangle,7)
                if problem.score('area|heron'):
                    for places in (None,2,1,3):
                        problem.build('area|heron',lambda *xs:area(xs,places),6,
                                      extra=[(r'round|decimal' if places==2 else '',2)])
            if problem.n == 4:
                offer(r'distance|euclidean', 'math.hypot(a-c, b-d)',lambda a,b,c,d:math.hypot(a-c,b-d))
                offer(r'overlap|intersect', 'max(0, min(b,d)-max(a,c))',lambda a,b,c,d:max(0,min(b,d)-max(a,c)))
        if problem.n==3 and problem.supports(0,str):
            problem.operation('replace',r'replace|substitute')
            offer(r'slice|substring', 'a[b:c]', lambda a,b,c: a[b:c])
        if problem.n==3 and problem.supports(0,list,tuple):
            offer(r'between|within|range', '[x for x in a if b <= x <= c]', lambda a,b,c:[x for x in a if b<=x<=c])
        return
    if problem.supports(0,int,float) and problem.supports(1,int,float):
        for operation,cue in (
                ('+', r'add|sum|total|plus'),
                ('-', r'subtract|difference|minus'),
                ('*', r'multiply|product|area of.*rectangle'),
                ('/', r'divide|quotient|ratio'),
                ('==', r'equal|same'),
                ('>', r'greater than|larger than'),
                ('<', r'less than|smaller than'),
            ):
            problem.operation(operation,cue)
        problem.build(r'absolute difference|distance', lambda a,b:apply(Expr('-',(a,b)),'abs'))
        problem.build(r'integer division|floor|quotient', lambda a,b:Expr('//',(a,b)))
        problem.build(r'remainder|modulo', lambda a,b:Expr('%',(a,b)))
        problem.build(r'divisible|multiple of', lambda a,b:Expr('==',(Expr('%',(a,b)),literal(0))))
        problem.build(r'mean|average|midpoint', lambda a,b:Expr('/',(Expr('+',(a,b)),literal(2))))
        problem.build(r'average|midpoint', lambda a,b:Expr('//',(Expr('+',(a,b)),literal(2))))
        problem.build(r'power|exponent', lambda a,b:Expr('**',(a,b)))
        problem.build(r'minimum|smaller|lesser', lambda *xs:apply(Expr('stack',xs),'low'))
        problem.build(r'maximum|larger|greater', lambda *xs:apply(Expr('stack',xs),'high'))
        problem.build(r'area.*triangle|triangle.*area|base.*height', lambda a,b:Expr('/',(Expr('*',(a,b)),literal(2))))
        problem.build(r'perimeter', lambda a,b:Expr('*',(literal(2),Expr('+',(a,b)))))
        problem.build(r'from.*to|range', lambda a,b:Expr('range',(a,b)))
        problem.build(r'inclusive|between', lambda a,b:Expr('range',(a,increment(b))))
        problem.build(r'last digits?|units digits?', lambda a,b:Expr('*',(units(a),units(b))))
        for expr, fn, cue in [
            ('divmod(a,b)', divmod, r'quotient.*remainder'),
            ('math.gcd(a, b)', math.gcd, r'\bgcd\b|greatest common divisor|highest common factor'),
            ('math.lcm(a, b)', math.lcm, r'\blcm\b|least common multiple|lowest common multiple'),
            ('math.hypot(a, b)', math.hypot, r'hypotenuse|euclidean|diagonal|distance'),
            ('math.comb(a, b)', lambda a,b:math.comb(limited(a),limited(b)), r'combination|binomial|choose'),
            ('math.perm(a, b)', lambda a,b:math.perm(limited(a,100),limited(b,100)), r'permutation'),
            ('(b-a+1)*(a+b)//2', lambda a,b:(b-a+1)*(a+b)//2, r'sum.*between|sum.*from'),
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
            for op in ('even','odd','prime'):
                for finish,cue,weight in [('', 'between|range|interval',2),
                                          ('sum','sum',3),('size','count|number of',3)]:
                    problem.build(op,lambda a,b:interval(a,b,op,finish),4,extra=[(cue,weight)])
    if problem.supports(0,list,tuple,str):
        problem.build(r'count|occurrences|number of times|appears', lambda a,b:Expr('count',(a,b)))
        problem.build(r'contains?|exists?|member|present|substring', lambda a,b:Expr('contains',(a,b)))
        problem.build(r'index|first occurrence|find', lambda a,b:Expr('if',(Expr('contains',(a,b)),Expr('index',(a,b)),literal(-1))))
        problem.build(r'first|prefix', lambda a,b:Expr('before',(a,b)))
        problem.build(r'last|suffix', lambda a,b:Expr('after',(a,apply(b,'negate'))))
        problem.build(r'rotate.*left|shift.*left', rotate)
        problem.build(r'rotate.*right|shift.*right', lambda a,b:rotate(a,apply(b,'negate')))
        problem.build(r'smallest|lowest', lambda a,b:Expr('take',(apply(a,'ascending'),b)))
        problem.build(r'largest|highest|top|maximum', lambda a,b:Expr('tail',(apply(a,'ascending'),b)))
        problem.build(r'top|largest|greatest', lambda a,b:Expr('take',(apply(a,'descending'),b)))
        problem.build(r'insert.*between|intersperse|separator|delimiter', intersperse)
        for expr, fn, cue in [
            ('a[::b]', lambda a,b:a[::b], r'every|step'),
            ('[a[i:i+b] for i in range(0, len(a), b)]', lambda a,b:[a[i:i+b] for i in range(0,len(a),b)], r'chunks?|partition|divide into|groups of'),
            ('[a[i:i+b] for i in range(len(a)-b+1)]', lambda a,b:[a[i:i+b] for i in range(limited(len(a)-b+1))], r'substrings?|windows?|consecutive'),
            ('sorted(a)[b-1]', lambda a,b:sorted(a)[b-1], r'kth smallest|k.th smallest'),
            ('sorted(a)[-b]', lambda a,b:sorted(a)[-b], r'kth largest|k.th largest'),
            ('[b] * max(0, len(a)-1)', lambda a,b:[b]*max(0,len(a)-1), r'fill|repeat'),
        ]:
            offer(cue, expr, fn)
    if problem.supports(0,list,tuple,str) and problem.supports(1,list,tuple,str):
        problem.build(r'concatenate|append|combine|join|merge', lambda a,b:Expr('concat',(a,b)))
        problem.build(r'merge.*sort|sorted.*merge', lambda a,b:apply(Expr('concat',(a,b)),'ascending'))
        problem.build(r'intersection|common|both', lambda a,b:members(a,b,True))
        problem.build(r'union|all distinct', lambda a,b:ordered_set(Expr('concat',(a,b))))
        problem.build(r'difference|in.*but not', lambda a,b:members(a,b,False))
        problem.build(r'same (?:set|elements|characters)|sets? equal', lambda a,b:Expr('==',(ordered_set(a),ordered_set(b))))
        problem.build(r'anagrams?|permutation|same multiset', lambda a,b:Expr('==',(apply(a,'ascending'),apply(b,'ascending'))))
        problem.build(r'zip|pairs', lambda *xs:Expr('align',xs))
        problem.build(r'interleave|alternat', lambda *xs:apply(Expr('align',xs),'flatten'))
        problem.build(r'element.?wise sum|pairwise.*add', lambda a,b:paired(a,b,'+'))
        problem.build(r'element.?wise difference|subtract', lambda a,b:paired(a,b,'-'))
        for expr, fn, cue in [
            ('sorted(set(a) ^ set(b))', lambda a,b:sorted(set(a)^set(b)), r'symmetric difference|exactly one'),
            ('dict(zip(a,b))', lambda a,b:dict(zip(a,b)), r'dictionary|mapping'),
            ('sum(x != y for x,y in zip(a,b))', lambda a,b:sum(x!=y for x,y in zip(a,b)), r'hamming|different positions|mismatch'),
        ]:
            offer(cue, expr, fn)
        if all(all(type(x) in (int,float) for x in a+b) for a,b in problem.values if type(a)==type(b)) and problem.supports(0,list) and problem.supports(1,list):
            problem.build(r'dot product|inner product|scalar product',
                          lambda a,b:apply(paired(a,b,'*'),'sum'))
        if problem.supports(0,str) and problem.supports(1,str):
            problem.build(r'overlap|substring.*occur|occurrences.*substring', lambda a,b:apply(positions(a,b),'size'))
            problem.build(r'indices|positions', positions)
            problem.build(r'case.insensitive|ignoring case', lambda a,b:Expr('==',(apply(a,'casefold'),apply(b,'casefold'))))
            problem.build(r'remove|delete', lambda a,b:Expr('replace',(a,b,literal(''))))
            for expr, fn, cue in [
                ('a.startswith(b)', str.startswith, r'starts?|prefix'),
                ('a.endswith(b)', str.endswith, r'ends?|suffix'),
                ('a.split(b)', str.split, r'split|delimiter'),
                ('len(a) == len(b) and b in a+a', lambda a,b:len(a)==len(b) and b in a+a,r'cyclic|rotation'),
            ]:
                offer(cue,expr,fn)
    if problem.supports(0,list,tuple) and problem.supports(1,str):
        problem.operation('join_by','join|separat|delimiter')
