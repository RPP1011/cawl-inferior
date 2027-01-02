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


def mirrored_extension(a):
    offsets = Expr('range',(literal(0),Expr('+',(apply(a,'size'),literal(1)))))
    suffix = Expr('after',(a,item(offsets)))
    symmetric = bind_value(suffix,lambda v:Expr('==',(v,apply(v,'reverse'))))
    cut = pipeline(offsets,predicate=symmetric,finish='first')
    return Expr('concat',(a,apply(Expr('before',(a,cut)),'reverse')))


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
        problem.build(r'append|extend|shortest|adding|make',mirrored_extension,7)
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
        a, = problem.args
        chars = apply(a,Expr('contains',(literal(left+right),item(a))),'keep')
        opening = Expr('==',(item(chars),literal(left)))
        signs = apply(chars,Expr('if',(opening,literal(1),literal(-1))),'map')
        depths = apply(signs,'running_sum')

        def ends(levels):
            return apply(levels,Expr('==',(item(levels),literal(0))),'map')

        no_underflow = apply(pipeline(depths,predicate='negative',finish='any'),'not')
        closed = Expr('==',(apply(signs,'sum'),literal(0)))
        valid = apply(Expr('flags',(no_underflow,closed)),'all')
        groups = Expr('segments',(apply(chars,'join'),ends(depths)))
        peaks = bind_value(depths,lambda d: apply(Expr('segments',(d,ends(d))),'high','map'))
        maximum = apply(Expr('concat',(Expr('stack',(literal(0),)),peaks)),'high')
        for cue,tree,score in [
                ('balanced|valid|correct|matching',valid,6),
                ('split|separate|groups',groups,7),
                ('depth|nesting|deep',peaks,7),
                ('maximum depth|max depth',maximum,7)]:
            problem.build(cue,lambda _:tree,score)
