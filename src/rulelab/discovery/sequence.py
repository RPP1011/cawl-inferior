"""Feature vocabulary for example-directed sequence search.

These are operand hypotheses and lexical weights. RuleLab handles lifting,
argument scope, key selection, rendering, and evaluation.
"""
import math
import re

from rulelab.discovery.support import Op, fallback_type
from rulelab.discovery.numeric import decimal_digits, prime_test, square_test
from rulelab.flow.expression import Expr, Flow, OPS_FLOW
from rulelab.relational.algebra import FLAG, NUMBER, TEXT, UNKNOWN, seq
from rulelab.relational.domains import Grouping
from rulelab.composition import apply, arguments, bind_value, item, pipeline, primitive, signature


def feature(name,cue,weight=3):
    return Op(OPS_FLOW[name].spelling.replace('@','x'),None,cue,weight,operator=name)


def binary(symbol,cue):
    return Op('x '+symbol+' b',None,cue,operator=symbol)


def features(s):
    samples = [v for xs in s.values for v in xs[0]]
    nums = not samples or all(type(v) in (int, float) for v in samples)
    strs = not samples or all(type(v) == str for v in samples)
    int_data = not samples or all(type(v) == int for v in samples)
    seq = s.supports(0, list, tuple)
    if not samples:
        if not seq or 'str' in s.types[0] or s.score(r'\blist of (?:strings|words)|\bwords\b'):
            nums = int_data = False
        elif 'int' in s.types[0] or 'float' in s.types[0] or s.score(r'\b(?:numbers|integers|positive|negative|odd|even|zero|greater|smaller|squares?)\b'):
            strs = False
    # Predicates are chosen independently of mappers, then fed to a collector.
    predicates = [None]
    transforms = [None]
    if s.n == 1:
        predicates += [
            Op('a.count(x) == 1', lambda x, a: a.count(x)==1, r'appear.*once|occur.*once|non.repeated|not repeated|all (?:copies|occurrences)'),
            Op('a.count(x) > 1', lambda x, a: a.count(x)>1, r'only repeated|more than once|appear.*multiple'),
            Op('isinstance(x, int)', lambda x, a: isinstance(x,int), r'only (?:the )?integers?|filter.*integers?|int values'),
            Op('isinstance(x, str)', lambda x, a: isinstance(x,str), r'only (?:the )?strings?|filter.*strings?'),
            Op('x is not None', lambda x, a: x is not None, r'(?:remove|exclude|drop).*none'),
        ]
        if nums:
            predicates.extend([
                feature('positive', r'\bpositive|greater than (?:zero|0)'),
                Op('x >= 0', lambda x,a: x>=0, r'non.?negative|remove negative'),
                feature('negative', r'negative|below (?:zero|0)'),
                Op('x <= 0', lambda x,a: x<=0, r'non.?positive|not positive'),
                Op('x != 0', lambda x,a: x!=0, r'non.?zero|remove zero'),
                Op('x == 0', lambda x,a: x==0, r'zero(?:s)?\b'),
                Op('x > sum(a) / len(a)', lambda x,a: x>sum(a)/len(a), r'above (?:the )?(?:mean|average)'),
                Op('x < sum(a) / len(a)', lambda x,a: x<sum(a)/len(a), r'below (?:the )?(?:mean|average)'),
            ])
            transforms.extend([
                Op('x + 1', lambda x,a: x+1, r'\bincre(?:ment|ase)|\badd (?:one|1)\b'),
                Op('x - 1', lambda x,a: x-1, r'decrement|decrease|subtract (?:one|1)'),
                Op('-x', lambda x,a: -x, r'negate|opposite|invert (?:the )?sign'),
                Op('x * 2', lambda x,a: x*2, r'double|twice|multiply.*(?:2|two)'),
                feature('square', r'square'),
                feature('cube', r'cub(?:e|ic)'),
                feature('abs', r'absolute|magnitude|\babs\b'),
                Op('math.ceil(x)', lambda x,a: math.ceil(x), r'ceil|round(?:ed)? up'),
                Op('math.floor(x)', lambda x,a: math.floor(x), r'floor|round(?:ed)? down'),
                feature('round', r'round'),
                Op('str(x)', lambda x,a: str(x), r'to strings?|convert.*str'),
            ])
        if int_data:
            predicates.extend([
                feature('even', r'even|divisible by (?:2|two)'),
                feature('odd', r'odd'),
                Op('prime',None,r'\bprimes?\b',builder=prime_test),
                Op('perfect square',None,r'perfect square',builder=square_test),
            ])
            transforms.extend([
                Op('digit sum',None,r'sum of (?:the )?digits|digit sum',
                   builder=lambda x:apply(decimal_digits(x),'sum')),
                Op('bit count',None,r'one bits|number of ones|set bits|binary',
                   builder=lambda x:Expr('count',(apply(x,'binary'),Expr('string',value='1')))),
            ])
            for k in {int(v) for v in re.findall(r'(?:divisible by|multiple[s]? of)\s+([1-9]\d?)\b', s.text)}:
                predicates.append(Op(f'x % {k} == 0', lambda x,a,k=k: x%k==0, 'divisible|multiple', 4))
        if strs:
            predicates.extend([
                Op('x == x[::-1]', lambda x,a: x == x[::-1], r'palindrom'),
                feature('isdigit', r'digit|numeric|numbers'),
                feature('isalpha', r'alphabetic|only letters?|all letters?'),
                feature('isupper', r'upper.?case|capital', 4),
                feature('islower', r'lower.?case', 4),
                Op('x.lower() in "aeiou"', lambda x,a: x.lower() in 'aeiou', r'vowels?'),
                Op('x.lower() not in "aeiou"', lambda x,a: x.lower() not in 'aeiou', r'remove.*vowel|without.*vowel|consonant'),
                Op('x.strip()', lambda x,a: x.strip(), r'non.?empty|blank|white.?space'),
                Op('len(x) % 2 == 0', lambda x,a: len(x)%2 == 0, r'even length|length is even'),
                Op('len(x) % 2 == 1', lambda x,a: len(x)%2 == 1, r'odd length|length is odd'),
            ])
            transforms.extend([
                feature('size', r'length|number of characters'),
                feature('lower', r'lower.?case'),
                feature('upper', r'upper.?case'),
                feature('reverse', r'reverse'),
                Op('x.strip()', lambda x,a: x.strip(), r'strip|trim|whitespace'),
                feature('first', r'initial|first (?:letter|character)'),
                feature('last', r'last (?:letter|character)'),
                Op('int(x)', lambda x,a: int(x), r'to (?:numbers?|integers?)|convert.*int'),
                Op('ord(x)', lambda x,a: ord(x), r'character code|ascii|ordinal'),
            ])
    elif s.n == 2:
        predicates += [
            binary('==', r'occur|equal|count'),
            Op('x != b', lambda x,a,b: x != b, r'except|remove|exclude'),
            Op('x in b', lambda x,a,b: x in b, r'common|intersection|both|contained'),
            Op('x not in b', lambda x,a,b: x not in b, r'without|difference|missing|absent|not in'),
        ]
        if strs:
            predicates.extend([
                Op('b in x', lambda x,a,b: b in x, r'substring|contains?|includes?'),
                Op('x.startswith(b)', lambda x,a,b: x.startswith(b), r'prefix|starts?|begin'),
                Op('x.endswith(b)', lambda x,a,b: x.endswith(b), r'suffix|ends?'),
                Op('len(x) == b', lambda x,a,b: len(x) == b, r'length|exactly'),
                Op('len(x) > b', lambda x,a,b: len(x)>b, r'longer|length is greater'),
                Op('len(x) >= b', lambda x,a,b: len(x)>=b, r'length at least|at least'),
            ])
        if nums:
            predicates.extend([
                binary('<', r'less|smaller|below|lower'),
                binary('<=', r'at most|no greater|less than or equal'),
                binary('>', r'larger|greater|above|higher|exceed'),
                binary('>=', r'at least|no less|greater than or equal'),
                Op('x % b == 0', lambda x,a,b: x % b == 0, r'divisible|multiple'),
            ])
            if s.supports(1, int, float):
                transforms += [
                    binary('+', r'add|increment|increase'),
                    binary('-', r'subtract|decrease'),
                    binary('*', r'multiply|scale|times'),
                    Op('x % b', lambda x,a,b: x%b, r'remainder|modulo'),
                ]

    return predicates,transforms,nums,seq


def operand(op,x,args,test):
    if op is None:
        return None
    if op.builder:
        return bind_value(x,op.builder)
    if op.operator:
        if op.operator in OPS_FLOW:
            return apply(x,op.operator)
        return Expr(op.operator,(x,args[1]))
    # The remaining predicates have context arguments (e.g. frequency)
    # or are Python-specific scalar primitives (e.g. isinstance).
    pattern = re.sub(r'\b([xab])\b',lambda m:'@'+str('xab'.index(m[1])),op.code)
    output = FLAG if test else TEXT if op.code in ('str(x)','x.strip()') else NUMBER
    return primitive(op.code,(x,*args),pattern,op.fn,output)


def options(s,types,pred,transform):
    if list in types:
        yield '', [(r'list|array|filter|only|elements?|every',1)]
        if s.score('sort') and (s.target or s.score(r'filter|map|keep|only|remove|each')):
            yield 'ascending', [('sort',2)]
    if str in types:
        yield 'join', [('string|join|letters?|remove|characters?',1.2)]
    if types & {int,float}:
        yield 'sum', [('sum|total|add up',3)]
        if s.score('max|largest|highest'):
            yield 'high', [('max|largest|highest',3)]
        if s.score('product|multiply'):
            yield 'product', [('product|multiply',3)]
    if pred and not transform:
        if int in types:
            yield 'size', [('count|number of|how many',4)]
        if bool in types:
            yield 'all', [(r'\ball\b|every|each',3)]
            yield 'any', [(r'\bany\b|at least|there is|exists?',3)]
    if not pred and transform and s.n==1 and s.score('sort|order') and s.supports(0,list,tuple):
        yield 'by ascending', [('sort',5),('ascending|increasing',2)]
        yield 'by descending', [('sort',5),('descending|decreasing',2)]


def normalize(xs):
    lo,hi = min(xs),max(xs)
    return [(x-lo)/(hi-lo) for x in xs]


def propose(s):
    if s.n>2:
        return
    predicates,transforms,nums,series = features(s)
    inputs = signature(s.values)
    if not inputs:
        inputs = (seq() if series else TEXT,)
        if s.n>1:
            inputs += (NUMBER if s.supports(1,int,float) else UNKNOWN,)
    args = arguments(inputs)
    source = args[0]
    if source.type.kind not in ('text','record','sequence'):
        return
    x = item(source)
    types = {type(y) for y in s.target}
    if not types and fallback_type(s.out_type):
        types = {fallback_type(s.out_type)}
    types = types or {list,str,int,float,bool}
    def offer(expr,cues):
        s.propose(Flow(expr,inputs),cues)
    for pred in predicates:
        if pred and not s.target and not s.score(pred.cue):
            continue
        for transform in transforms:
            if not pred and (not transform or s.n==2 and 'b' not in transform.code):
                continue
            if transform and not s.score(transform.cue) and (not s.target or pred and not s.score(pred.cue)):
                continue
            cues = [(k.cue,k.weight) for k in (pred,transform) if k]
            try:
                test = operand(pred,x,args,True)
                value = operand(transform,x,args,False)
            except ValueError:
                continue
            for op,extra in options(s,types,pred,transform):
                try:
                    root = pipeline(source,predicate=test,transform=value,finish=op)
                except ValueError:
                    continue
                offer(root,cues+extra)
    if s.n==1 and nums and source.type.kind=='sequence' and NUMBER.accepts(x.type):
        for offset,pattern in enumerate((r'even (?:positions|indices|indexes)',r'odd (?:positions|indices|indexes)')):
            sliced = primitive('stride',(source,),f'@0[{offset}::2]',lambda a,k=offset:a[k::2],source.type)
            offer(apply(sliced,'sum'),[(pattern,5)])
        offer(apply(source,'running_low'), [('prefix|cumulative|running|rolling min',5)])
        # Keep extrema outside the loop over items.
        scaled = primitive('normalize',(source,),
            '(lambda low,high: [(x-low)/(high-low) for x in @0])(min(@0),max(@0))',
            normalize,seq(NUMBER))
        offer(scaled,[(r'(?:normaliz|rescal|scale).*0.*1|unit interval',5)])
    if s.n==2 and nums and inputs[1]==NUMBER and NUMBER.accepts(x.type):
        rows = Grouping('combinations',2).bind(args)
        row = item(rows)
        gap = apply(Expr('-',(apply(row,'first'),apply(row,'second'))),'abs')
        for op,cue in [('<','closer|less than|below'),('<=','within|at most|no more than'),('==','equal|exactly')]:
            test = Expr(op,(gap,args[1]))
            offer(pipeline(rows,predicate=test,finish='any'),[(cue,4),('pair|two|distance|difference',2)])
        test = Expr('==',(apply(row,'sum'),args[1]))
        offer(pipeline(rows,predicate=test,finish='any'),[('(?:two|pair).*sum|target sum',5)])
