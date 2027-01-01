"""String and bracket productions."""
import collections
import re


def string(problem):
    for expr, fn, cue in [
        ('a.lower()', str.lower, r'lower.?case'),
        ('a.upper()', str.upper, r'upper.?case|capital letters'),
        ('a.swapcase()', str.swapcase, r'swap.?case|toggle.*case|flip.*case|reverse.*case|upper.*lower.*vice versa'),
        ('a.capitalize()', str.capitalize, r'capitalize.*first'),
        ('a.title()', str.title, r'title case|capitalize.*word'),
        ('a.strip()', str.strip, r'trim|strip'),
        ('a.split()', str.split, r'words|split|whitespace'),
        ('a.splitlines()', str.splitlines, r'lines'),
        ("' '.join(a.split())", lambda a: ' '.join(a.split()), r'normalize|collapse|multiple spaces'),
        ("''.join(a.split())", lambda a: ''.join(a.split()), r'remove.*spaces?|no spaces?'),
        ("' '.join(a.split()[::-1])", lambda a: ' '.join(a.split()[::-1]), r'reverse.*words'),
        ("''.join(x[0] for x in a.split())", lambda a: ''.join(x[0] for x in a.split()), r'initials|first (?:letter|character) of each|acronym'),
        ('len(a.split())', lambda a: len(a.split()), r'number of words|word count|count words'),
        ('len(set(a.lower()))', lambda a: len(set(a.lower())), r'distinct characters|different characters|unique characters'),
        ('a.isdigit()', str.isdigit, r'only digits|numeric'),
        ('a.isalpha()', str.isalpha, r'only (?:alphabet|letters)'),
        ('a.isupper()', str.isupper, r'upper.?case'),
        ('a.islower()', str.islower, r'lower.?case'),
        ('int(a, 2)', lambda a: int(a,2), r'binary to decimal|binary string'),
        ('int(a, 16)', lambda a: int(a,16), r'hexadecimal'),
        ('[a[:i] for i in range(1, len(a) + 1)]', lambda a: [a[:i] for i in range(1,len(a)+1)], r'prefixes|all prefixes'),
        ('[a[i:] for i in range(len(a))]', lambda a: [a[i:] for i in range(len(a))], r'suffixes'),
        ('[len(x) for x in a.split()]', lambda a: [len(x) for x in a.split()], r'length.*words?'),
        ('max(a.split(), key=len)', lambda a: max(a.split(), key=len), r'longest word'),
        ('min(a.split(), key=len)', lambda a: min(a.split(), key=len), r'shortest word'),
        ("' '.join(sorted(a.split()))", lambda a: ' '.join(sorted(a.split())), r'sort.*words'),
        ("''.join(sorted(a))", lambda a: ''.join(sorted(a)), r'sort.*(?:letters|characters|alphabet)'),
        ("''.join(dict.fromkeys(a))", lambda a: ''.join(dict.fromkeys(a)), r'remove duplicate|unique char'),
        ('dict(collections.Counter(a.split()))', lambda a: dict(collections.Counter(a.split())), r'word frequenc|count.*each word'),
        ("' '.join(x[::-1] for x in a.split())", lambda a: ' '.join(x[::-1] for x in a.split()), r'reverse each word'),
        ("' '.join(''.join(sorted(x)) for x in a.split())", lambda a: ' '.join(''.join(sorted(x)) for x in a.split()), r'sort.*(?:letters|characters).*word'),
    ]:
        problem.offer(cue, expr, fn)
    if problem.score(r'palindrom'):
        problem.offer(r'ignor|case.insensitive|alphanumeric', 'value = "".join(x for x in a.casefold() if x.isalnum())\nreturn value == value[::-1]', lambda a: (s:=''.join(x for x in a.casefold() if x.isalnum()))==s[::-1], 7, True)
        problem.offer(r'append|extend|shortest|adding|make', 'for i in range(len(a) + 1):\n    if a[i:] == a[i:][::-1]:\n        return a + a[:i][::-1]', lambda a: next(a+a[:i][::-1] for i in range(len(a)+1) if a[i:]==a[i:][::-1]), 7, True)
    if problem.score(r'paren|bracket|balanced|nesting|nested|matching'):
        brackets(problem)
    if problem.score(r'cipher|shift|rotat|encode|decode|alphabet'):
        for offset in (-1,1,-2,2,-3,3,13):
            def rotated(a,offset=offset):
                return ''.join(chr((ord(x)-97+offset)%26+97) if 'a' <= x <= 'z' else x for x in a)
            code = f"''.join(chr((ord(x) - 97 + ({offset})) % 26 + 97) if 'a' <= x <= 'z' else x for x in a)"
            cue = r'decode|backward' if offset<0 else r'encode|forward'
            problem.leaf(code, rotated, [(cue, 2), ('shift|cipher', 2), (rf'\b{abs(offset)}\b', 2)])
    if problem.score(r'words?|digits?|characters?|letters?|upper|lower|vowel|consonant'):
        for rule, fn, cue in [
            ('x.isupper()', str.isupper, 'upper|capital'),
            ('x.islower()', str.islower, 'lower'),
            ('x.lower() in "aeiou"', lambda x:x.lower() in 'aeiou', 'vowel'),
            ('x.isalpha() and x.lower() not in "aeiou"', lambda x:x.isalpha() and x.lower() not in 'aeiou', 'consonant'),
            ('x.isdigit()', str.isdigit, 'digit'),
            ('x.isalpha()', str.isalpha, 'alphabet|letter'),
        ]:
            if not problem.score(cue):
                continue
            problem.leaf('sum(ord(x) for x in a if ' + rule + ')', lambda a,fn=fn: sum(ord(x) for x in a if fn(x)), [(cue,3), ('ascii|code|ordinal',4)])
            problem.leaf('sum(' + rule + ' for x in a)', lambda a,fn=fn: sum(fn(x) for x in a), [(cue,3), (r'count|number of',3)])
            problem.leaf("''.join(x for x in a if not (" + rule + '))', lambda a,fn=fn: ''.join(x for x in a if not fn(x)), [(cue, 3), ('remove|exclude|without', 3)])
    for old, new in re.findall(r"""(?:replace|substitute)\s+(?:all\s+)?["']([^"'\n]{1,16})["']\s+(?:with|by)\s+["']([^"'\n]{0,16})["']""", problem.text):
        problem.offer('replace|substitute', f'a.replace({old!r}, {new!r})', lambda a,old=old,new=new: a.replace(old,new), 7)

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
