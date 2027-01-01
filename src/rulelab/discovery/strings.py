"""String and bracket productions."""
import re

from rulelab.composition import apply, bind_value, compose, item, literal, pipeline
from rulelab.flow.expression import Expr


def join_words(source):
    return Expr('join_by',(source,literal(' ')))


def slices(a,prefix):
    size = apply(a,'size')
    indices = Expr('range',(literal(1),Expr('+',(size,literal(1))))) if prefix else Expr('range',(literal(0),size))
    part = Expr('before' if prefix else 'after',(a,item(indices)))
    return apply(indices,part,'map')


def sort_letters(a):
    words = apply(a,'words')
    return join_words(apply(words,compose(item(words),('ascending','join')),'map'))


def palindrome(a):
    clean = pipeline(apply(a,'casefold'),predicate='isalnum',finish='join')
    return bind_value(clean,lambda v:Expr('==',(v,apply(v,'reverse'))))


def shift(a,offset):
    x = item(a)
    code = apply(x,'ordinal')
    base = literal(ord('a'))
    delta = Expr('+',(Expr('-',(code,base)),literal(offset)))
    value = apply(Expr('+',(Expr('%',(delta,literal(26))),base)),'character')
    inside = Expr('all',(Expr('flags',(Expr('>=',(code,base)),Expr('<=',(code,literal(ord('z')))))),))
    return pipeline(a,transform=Expr('if',(inside,value,x)),finish='join')


def character(a,op):
    x = item(a)
    if op in ('vowel','consonant'):
        test = Expr('contains',(literal('aeiou'),apply(x,'lower')))
        if op=='vowel':
            return test
        return apply(Expr('flags',(apply(x,'isalpha'),apply(test,'not'))),'all')
    return apply(x,op)


def string(problem):
    for operation,cue in (
            ('lower', r'lower.?case'),
            ('upper', r'upper.?case|capital letters'),
            ('words', r'words|split|whitespace'),
            (('words', 'join'), r'remove.*spaces?|no spaces?'),
            (('words', 'size'), r'number of words|word count|count words'),
            (('ascending', 'join'), r'sort.*(?:letters|characters|alphabet)'),
            (('unique', 'join'), r'remove duplicate|unique char'),
            (('words', 'groups'), r'word frequenc|count.*each word'),
        ):
        problem.operation(operation,cue)
    problem.build(r'swap.?case|toggle.*case|flip.*case|reverse.*case|upper.*lower.*vice versa', lambda a:apply(a,'swapcase'))
    problem.build(r'trim|strip', lambda a:apply(a,'strip'))
    problem.build(r'normalize|collapse|multiple spaces', lambda a:join_words(apply(a,'words')))
    problem.build(r'reverse.*words', lambda a:join_words(compose(a,('words','reverse'))))
    problem.build(r'initials|first (?:letter|character) of each|acronym', lambda a:pipeline(apply(a,'words'),transform='first',finish='join'))
    problem.build(r'distinct characters|different characters|unique characters', lambda a:compose(a,('lower','unique','size')))
    problem.build(r'only digits|numeric', lambda a:apply(a,'isdigit'))
    problem.build(r'only (?:alphabet|letters)', lambda a:apply(a,'isalpha'))
    problem.build(r'upper.?case', lambda a:apply(a,'isupper'))
    problem.build(r'lower.?case', lambda a:apply(a,'islower'))
    problem.build(r'prefixes|all prefixes', lambda a:slices(a,True))
    problem.build(r'suffixes', lambda a:slices(a,False))
    problem.build(r'length.*words?', lambda a:apply(apply(a,'words'),'size','map'))
    problem.build(r'longest word', lambda a:apply(apply(a,'words'),'size','by high'))
    problem.build(r'shortest word', lambda a:apply(apply(a,'words'),'size','by low'))
    problem.build(r'sort.*words', lambda a:join_words(compose(a,('words','ascending'))))
    problem.build(r'reverse each word', lambda a:join_words(apply(apply(a,'words'),'reverse','map')))
    problem.build(r'sort.*(?:letters|characters).*word', sort_letters)
    for expr, fn, cue in [
        ('a.capitalize()', str.capitalize, r'capitalize.*first'),
        ('a.title()', str.title, r'title case|capitalize.*word'),
        ('a.splitlines()', str.splitlines, r'lines'),
        ('int(a, 2)', lambda a: int(a,2), r'binary to decimal|binary string'),
        ('int(a, 16)', lambda a: int(a,16), r'hexadecimal'),
    ]:
        problem.offer(cue, expr, fn)
    if problem.score(r'palindrom'):
        problem.build(r'ignor|case.insensitive|alphanumeric',palindrome,7)
        problem.offer(r'append|extend|shortest|adding|make', 'for i in range(len(a) + 1):\n    if a[i:] == a[i:][::-1]:\n        return a + a[:i][::-1]', lambda a: next(a+a[:i][::-1] for i in range(len(a)+1) if a[i:]==a[i:][::-1]), 7, True)
    if problem.score(r'paren|bracket|balanced|nesting|nested|matching'):
        brackets(problem)
    if problem.score(r'cipher|shift|rotat|encode|decode|alphabet'):
        for offset in (-1,1,-2,2,-3,3,13):
            cue = r'decode|backward' if offset<0 else r'encode|forward'
            problem.build(cue,lambda a:shift(a,offset),2,extra=[('shift|cipher',2),(rf'\b{abs(offset)}\b',2)])
    if problem.score(r'words?|digits?|characters?|letters?|upper|lower|vowel|consonant'):
        for op,cue in [('isupper','upper|capital'),('islower','lower'),('vowel','vowel'),
                       ('consonant','consonant'),('isdigit','digit'),('isalpha','alphabet|letter')]:
            if not problem.score(cue):
                continue
            problem.build(cue,lambda a:pipeline(a,predicate=character(a,op),transform='ordinal',finish='sum'),
                          3,extra=[('ascii|code|ordinal',4)])
            problem.build(cue,lambda a:pipeline(a,predicate=character(a,op),finish='size'),
                          3,extra=[('count|number of',3)])
            problem.build(cue,lambda a:pipeline(a,predicate=apply(character(a,op),'not'),finish='join'),
                          3,extra=[('remove|exclude|without',3)])
    for old, new in re.findall(r"""(?:replace|substitute)\s+(?:all\s+)?["']([^"'\n]{1,16})["']\s+(?:with|by)\s+["']([^"'\n]{0,16})["']""", problem.text):
        problem.build('replace|substitute',lambda a:Expr('replace',(a,literal(old),literal(new))),7)


def brackets(problem):
    pairs = [('(',')'), ('[',']'), ('<','>'), ('{','}')]
    for left, right in pairs:
        if not any(left in x[0] or right in x[0] for x in problem.values) and problem.values:
            continue
        def chunks(s,left=left,right=right):
            depth, chunk, tallest, groups, peaks = 0, '', 0, [], []
            for ch in s:
                if ch not in (left,right):
                    continue
                chunk += ch
                depth += 1 if ch==left else -1
                if depth < 0:
                    return False, groups, peaks
                tallest = max(tallest, depth)
                if depth == 0:
                    groups.append(chunk)
                    peaks.append(tallest)
                    chunk, tallest = '',0
            return depth==0, groups, peaks
        base = f"""depth = 0
for ch in a:
    if ch == {left!r}:
        depth += 1
    elif ch == {right!r}:
        depth -= 1
        if depth < 0:
            return False
return depth == 0"""
        problem.offer(r'balanced|valid|correct|matching', base, lambda a,chunks=chunks: chunks(a)[0], 6, True)
        for mode, expr, cue in [(1,'chunk',r'split|separate|groups'), (2,'tallest',r'depth|nesting|deep')]:
            code = f"""depth = tallest = 0
chunk = ''
result = []
for ch in a:
    if ch not in {left+right!r}:
        continue
    chunk += ch
    depth += 1 if ch == {left!r} else -1
    tallest = max(tallest, depth)
    if depth == 0:
        result.append({expr})
        chunk = ''
        tallest = 0
return result"""
            problem.offer(cue, code, lambda a,chunks=chunks,mode=mode: chunks(a)[mode], 7, True)
            if mode == 2:
                problem.offer('maximum depth|max depth', code.replace('return result','return max(result, default=0)'), lambda a,chunks=chunks: max(chunks(a)[2],default=0),7,True)
