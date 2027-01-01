"""Synthesize small Python functions from signatures, English descriptions and examples.

Each production has a Python spelling and a fixed, local operation. Search
applies the operations to *data* in the examples, never to code in the prompt.
Candidate source is emitted only after selection. The optional session planner
learns preferences from local demonstrations. No prompt code is executed.
"""
from __future__ import annotations

import ast
import builtins
import collections
import itertools
import math
import operator
import re
import statistics
import textwrap
from dataclasses import dataclass
from functools import lru_cache
from world_construction import Construction, admit, derivation, promising


def literal(node):
    nodes = list(ast.walk(node))
    if len(nodes) > 640:
        raise ValueError
    for n in nodes:
        if not isinstance(n, (ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Load, ast.Constant,
                              ast.UnaryOp, ast.USub, ast.UAdd)):
            raise ValueError
        if isinstance(n, ast.Constant):
            if isinstance(n.value, str) and len(n.value) > 1000:
                raise ValueError
            if isinstance(n.value, (int, float)) and not (-10**14 <= n.value <= 10**14):
                raise ValueError
            if not isinstance(n.value, (str, int, float, type(None))):
                raise ValueError
    return ast.literal_eval(node)


def first_expr(text):
    """Find a complete, balanced literal/call. No function calls are evaluated."""
    opened, quote, escaped = 0, None, False
    for i, ch in enumerate(text[:3200]):
        if quote:
            if not escaped and ch == quote:
                quote = None
                if opened == 0:
                    return text[:i+1]
            escaped = ch == '\\' and not escaped
        elif ch in "'\"":
            quote = ch
        elif ch in '([{':
            opened += 1
        elif ch in ')]}':
            opened -= 1
            if not opened:
                return text[:i+1]
        elif not opened and ch in '\n,;':
            return text[:i].strip()
    return text[:3200].splitlines()[0].strip() if text else ''


def expected_value(text):
    """Read a literal or a bounded integer calculation with an optional check."""
    def arithmetic(node):
        if isinstance(node,ast.BinOp) and type(node.op) in binary:
            x,y = arithmetic(node.left),arithmetic(node.right)
            n = binary[type(node.op)](x,y)
        else:
            n = literal(node)
        if type(n) is not int or abs(n)>10**14:
            raise ValueError
        return n
    binary = {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,
              ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
    try:
        return literal(ast.parse(text,mode='eval').body)
    except (SyntaxError,ValueError):
        if len(text)>240 or not re.fullmatch(r'[\d ()+*/%=\t-]+',text):
            raise ValueError
    parts = text.split('=')
    if len(parts)>2:
        raise ValueError
    nodes = [ast.parse(p.strip(),mode='eval').body for p in parts]
    if not isinstance(nodes[0],ast.BinOp) or any(len(list(ast.walk(n)))>40 for n in nodes):
        raise ValueError
    value = arithmetic(nodes[0])
    if len(nodes)==2 and arithmetic(nodes[1])!=value:
        raise ValueError('Inconsistent worked example')
    return value


def parse_examples(doc, name, params, defaults=None):
    cases = []
    for m in list(re.finditer(r'(?<!\w)' + re.escape(name) + r'\s*(?=\()', doc))[:32]:
        try:
            tail = doc[m.end():].lstrip()
            call = first_expr(tail)
            trail = tail[len(call):]
            trail = re.sub(r'^[ \t]*#[ \t]*', '', trail, count=1)
            delimiter = re.match(r'(?:[ \t]*(?:(?:[=-]+>|==?|[→⇒➜➝➞⟶⟹]|(?:(?:will|should|must) +)?(?:returns?|gives?|yields?|outputs?)\b|:|is\b)\s*:?\s*|\n\s*(?:\.\.\.\s*)?))', trail, re.I)
            if not delimiter:
                continue
            rhs = trail[delimiter.end():].lstrip()
            expected = first_expr(rhs)
            if expected.startswith('(') and re.match(r'[ \t]*[+*/%=-]',rhs[len(expected):]):
                expected = rhs.splitlines()[0].strip()
            if expected.startswith(('(','[','{')) and re.match(r'[ \t]*(?:[+*/%=\[(-]|\.\w)',rhs[len(expected):]):
                continue
            # Don't turn a broken quoted literal or a longer expression into
            # evidence for just its first token.
            if expected[:1] in ("'", '"') and re.match(r"""[ \t]*(?:[\w'"+*/%\[(-]|\.\w)""", rhs[len(expected):]):
                continue
            if not expected or '>>>' in expected:
                continue
            op = ast.parse('f' + call, mode='eval').body
            if not isinstance(op, ast.Call) or not isinstance(op.func, ast.Name) or op.func.id != 'f':
                continue
            supplied = params[:len(op.args)] + [kw.arg for kw in op.keywords]
            if len(set(supplied)) != len(supplied) or not set(supplied) <= set(params):
                continue
            args = dict(defaults or {})
            args.update(zip(params, (literal(x) for x in op.args)))
            args.update((kw.arg, literal(kw.value)) for kw in op.keywords)
            if len(args) != len(params) or len(op.args) > len(params):
                continue
            expected = re.sub(r'(?i)^(true|false|none|[+-]?\d+(?:\.\d+)?)(?:[.!]| +(?:#.*|because .*|since .*|as .*|\(.*))$', r'\1', expected.strip())
            if expected.lower() in ('true', 'false', 'none'):
                expected = expected.title()
            out = expected_value(expected)
            obs = tuple(args[k] for k in params), out
            if obs not in cases:
                cases.append(obs)
        except (ValueError, KeyError, TypeError, SyntaxError, RecursionError, ArithmeticError):
            continue
    return cases[:12]


def infer_header(text,*,parsed_out=None):
    """Treat a literal Python assertion or doctest as a function request.

    The name and positional arity come from syntax only. Ignore nested calls,
    starred arguments and incomplete comparisons. Never execute a snippet.
    """
    for line in text.splitlines():
        example = re.match(r"^\s*(?:>>>|assert)\s+(.+)",line)
        if not example:
            continue
        try:
            expr = ast.parse(example[1],mode="eval").body
            if isinstance(expr,ast.Compare):
                if len(expr.ops)!=1 or not isinstance(expr.ops[0],ast.Eq):
                    continue
                expr = expr.left
            if (not isinstance(expr,ast.Call) or not isinstance(expr.func,ast.Name)
                    or expr.func.id.startswith("__") or expr.keywords or not 1<=len(expr.args)<=4):
                continue
            for arg in expr.args:
                literal(arg)
            params = ", ".join(f"arg{i}" for i in range(len(expr.args)))
            body = text.strip()
            if not body.startswith(('"""',"'''")):
                body = '"""\n' + body + '\n"""'
            stub = f"def {expr.func.id}({params}):\n" + textwrap.indent(body,"    ")
            parsed = parse_prompt(stub)
            if parsed and parsed[5]:
                if parsed_out is not None:
                    parsed_out.append(parsed)
                return stub
        except (ValueError,TypeError,SyntaxError,RecursionError):
            continue
    return text


def parse_prompt(text):
    if not text or len(text) > 24000:
        return None
    text = re.sub(chr(96)*3 + r'(?:python|py)?\s*(?=def\s)', '\n', text, flags=re.I)
    m = re.search(r'(?m)^[ \t]*def\s+([a-zA-Z_]\w*)\s*\(', text)
    if not m:
        return None
    src = textwrap.dedent(text[m.start():].split(chr(96) * 3)[0]).strip()
    if len(re.findall(r'(?m)^def\s+',src))>1:
        # A completed helper can precede a documented but unfinished function.
        try:
            module = ast.parse(src)
        except (SyntaxError,ValueError,RecursionError):
            return None
        def stub(fn):
            return (isinstance(fn,ast.FunctionDef) and ast.get_docstring(fn) is not None
                    and all(isinstance(s,ast.Pass) or
                            (isinstance(s,ast.Expr) and isinstance(s.value,ast.Constant)
                             and s.value.value is Ellipsis) for s in fn.body[1:]))
        targets = [fn for fn in module.body if stub(fn)]
        if len(targets)!=1:
            return None
        target = targets[0]
        src = '\n'.join(src.splitlines()[target.lineno-1:target.end_lineno])
    sig = re.search(r'^def\s+([a-zA-Z_]\w*)\s*\(([^()]{0,640})\)\s*(?:->\s*([^:\n]{1,160}))?\s*:', src)
    if not sig or sig[1].startswith('__'):
        return None
    node = ast.parse(sig[0] + '\n    pass\n').body[0]
    if node.args.vararg or node.args.kwarg or node.args.kwonlyargs:
        return None
    args = node.args.posonlyargs + node.args.args
    params = [a.arg for a in args]
    if not 1 <= len(params) <= 4 or len(set(params)) != len(params):
        return None
    defaults = [repr(literal(n)) for n in node.args.defaults]
    header = params[:len(params)-len(defaults)] + [a+'='+v for a, v in zip(params[len(params)-len(defaults):], defaults)]
    doc = src[sig.end():].strip()
    if doc[:3] in (chr(34)*3, chr(39)*3):
        doc = doc[3:].split(doc[:3],1)[0].strip()
    defaults_by_name = dict(zip(params[len(params)-len(defaults):], map(literal, node.args.defaults)))
    cases = parse_examples(doc, node.name, params, defaults_by_name)
    if len(cases)<12:
        # Independent sections may mix direct calls and named examples.
        pairs = re.findall(r'(?im)^[ \t]*input\s*:\s*([^\n]+)\n[ \t]*output\s*:\s*([^\n]+)', doc)
        for inputs, output in pairs[:12]:
            row = f'{node.name}({inputs}) == {output}'
            cases.extend(parse_examples(row, node.name, params, defaults_by_name)[:1])
    if len(cases)<12:
        # "For x=..., y=... the result should be ..." still has to parse
        # as one complete call with literal argument bindings.
        pairs = re.findall(r'(?im)^[ \t]*(?:for|given)[ \t]+(\w+[ \t]*=[^\n]+?)'
                           r'[, \t]+(?:the )?(?:result|output|answer) (?:should be|is) (.+)$', doc)
        for inputs, output in pairs[:12]:
            row = f'{node.name}({inputs}) == {output}'
            found = parse_examples(row,node.name,params,defaults_by_name)[:1]
            if not found and len(params)==1 and ',' in inputs:
                # A single named input may be followed by an explanation
                # before the result marker. Never splice an incomplete value.
                left,_,explanation = inputs.partition(',')
                if '=' not in explanation and explanation.strip()[:1].isalpha():
                    row = f'{node.name}({left}) == {output}'
                    found = parse_examples(row,node.name,params,defaults_by_name)[:1]
            cases.extend(found)
    if not cases:
        # Recover plain example tables, while requiring a literal on both sides.
        for line in doc.splitlines()[:64]:
            m = re.fullmatch(r"\s*(?:[•*-] )?(?:input\s*[:=]\s*)?(.+?)\s*(?:[-=]+>|[→⇒➜➝➞⟶⟹])\s*(.+?)\s*", line, re.I)
            if m:
                row = node.name
                row += "(" + m[1] + ") == " + m[2]
                cases.extend(parse_examples(row, node.name, params, defaults_by_name))
    cases = [case for i,case in enumerate(cases) if case not in cases[:i]][:12]
    desc = re.split(r'>>>|\b(?:for example|examples?|e\.g\.)\s*:?\s*\n|(?<!\w)' + re.escape(node.name) + r'\s*\(', doc, maxsplit=1, flags=re.I)[0]
    name = re.sub('([a-z])([A-Z])', r'\1 \2', node.name).replace('_', ' ').lower()
    cues = (name + ' ' + desc).lower().replace('_', ' ')
    types = [ast.unparse(a.annotation).lower() if a.annotation else '' for a in args]
    return node.name, params, header, types, cues, cases, (sig[3] or '').strip().lower()


def equal(x, y):
    if type(x) in (int, float) and type(y) in (int, float):
        return math.isclose(x, y, rel_tol=1e-7, abs_tol=1e-7)
    if type(x) != type(y):
        return False
    if type(x) in (list, tuple):
        return len(x) == len(y) and all(equal(a, b) for a, b in zip(x, y))
    return x == y


def limited(n, hi=4096):
    if type(n) is not int or n < 0 or n > hi:
        raise ValueError
    return n


def checked_product(values):
    if any(type(v) not in (int, float, bool) for v in values):
        raise ValueError
    return math.prod(values)


def prime(n):
    if type(n) != int or n > 10**9:
        raise ValueError
    return n >= 2 and all(n % d for d in range(2, math.isqrt(n)+1))


def words(s):
    return re.findall('[a-zA-Z]+', s)


def digits(n):
    return [int(d) for d in str(abs(n))]


def fallback_type(annotation):
    t = annotation.lower()
    if 'list' in t or 'sequence' in t or 'iterable' in t:
        return list
    return {'str': str, 'int': int, 'float': float, 'dict': dict, 'bool': bool, 'tuple': tuple}.get(t)


@lru_cache(maxsize=2048)
def rx(pattern):
    return re.compile(pattern, re.I)


@dataclass(frozen=True)
class Op:
    code: str
    fn: object
    cue: str
    weight: float = 3.0

    def apply(self, value):
        return self.fn(value)


class Search:
    """Rank exact witnesses by natural language support and expression length."""
    def __init__(self, parsed):
        self.name, self.params, self.header, self.types, self.text, self.cases, self.out_type = parsed
        self.name_words = re.sub('([a-z])([A-Z])', r'\1 \2', self.name).replace('_', ' ').lower()
        self.n = len(self.params)
        self.values = [xs for xs, _ in self.cases]
        self.target = [y for _, y in self.cases]
        self.best = None
        self.review = None
        self.construction = Construction()
        self.paths = {}
        self.relevance = {}
        if not self.values:
            for i, p in enumerate(self.params):
                if fallback_type(self.types[i]):
                    continue
                if p in ('s','text','string','word','sentence','txt','phrase') or (i == 0 and re.search(r'\b(?:input|given|a) string\b', self.text)):
                    self.types[i] = 'str'
                elif p in ('xs','lst','nums','arr','seq','items','numbers','words','strings','l') or (i == 0 and re.search(r'\b(?:input|given|a|the) (?:list|array)\b', self.text)):
                    self.types[i] = 'list'
                elif p in ('num','n','k','m','number','integer'):
                    self.types[i] = 'int'
            if not self.out_type:
                if re.search(r'\b(?:is |are |has |whether|returns? true|boolean|check if)', self.text):
                    self.out_type = 'bool'
                elif re.search(r'count|how many|number of |sum of |total of |length of ', self.text):
                    self.out_type = 'int'
                elif re.search(r'(?:list|array) of |(?:list|array)\b.*(?:filter|only)|(?:filter|only|return all).*(?:elements|items|numbers)',self.text):
                    self.out_type = 'list'
                elif self.types[0] == 'str' and self.score(r'\b(?:string|text|characters?)\b'):
                    self.out_type = 'str'


    def score(self, cue):
        if not cue:
            return 0
        if cue not in self.relevance:
            self.relevance[cue] = int(bool(rx(cue).search(self.text))) + 0.35 * int(bool(rx(cue).search(self.name_words)))
        return self.relevance[cue]

    def supports(self, i, *types):
        if self.cases:
            return all(type(xs[i]) in types for xs in self.values)
        inferred = fallback_type(self.types[i])
        return inferred in types or inferred is None

    def add(self, expr, fn, cues=(), weight=0, body=False):
        relevance = weight + sum(v * self.score(k) for k, v in cues)
        if not self.target and relevance < 3:
            return
        if not self.target and not body and self.out_type:
            expected = fallback_type(self.out_type)
            actual = None
            if expr.startswith(('[','list(','sorted(')):
                actual = list
            elif expr.startswith(("''.join(", "' '.join(", 'str(', 'a.upper(', 'a.lower(', 'a.strip(')):
                actual = str
            elif expr.startswith(('all(', 'any(')) or re.search(r'^\\w+ (?:==|!=|>|<|>=|<=) ', expr):
                actual = bool
            elif expr.startswith(('sum(', 'len(', 'int(')):
                actual = int
            if expected is not None and actual is not None and actual != expected and {expected,actual} != {int,float}:
                return
        if len(self.target) == 1 and relevance < 1:
            return
        complexity = len(expr) * 0.009 + expr.count('\n') * .035
        priority = relevance - complexity
        if self.best and self.best[0] and priority <= self.best[1]:
            if self.review is None or not self.review.explore():
                return
        try:
            exact = bool(self.target) and all(equal(fn(*args), out) for args, out in self.cases)
        except (ArithmeticError, ValueError, IndexError, TypeError, KeyError, AttributeError, StopIteration, RecursionError):
            exact = False
        if self.target and not exact:
            return
        score = exact, priority
        if self.review and exact:
            self.review.record(expr if body else 'return '+expr,fn,priority,'expression')
        if self.best is None or score > self.best[:2]:
            self.best = exact, priority, expr if body else 'return ' + expr

    def offer(self, pattern, expr, fn, weight=5, body=False):
        self.add(expr, fn, [(pattern, weight)], body=body)

    def generate(self):
        if self.n == 1:
            self.unary()
        if self.n >= 2:
            self.multi()
        if self.supports(0, list, tuple, str):
            self.sequence()
        if self.n == 1 and self.supports(0, int, float):
            self.numeric()
        if self.n == 1 and self.supports(0, str):
            self.string()
        # A short verified program with strong linguistic support takes precedence.
        if self.review and self.review.flow and self.review.checks and '0' not in self.review.checks:
            # A fully grounded, verified flow already outranks every unconstrained
            # composition. Keep short alternatives as disagreement probes.
            self.construction.complete_flow += 1
        elif self.cases and (self.best is None or self.best[1] < 4.2):
            try:
                Compose(self).search()
            except (ArithmeticError, ValueError, KeyError, TypeError, IndexError, RecursionError):
                pass
        if self.best is None:
            return None
        return self.render(self.best[2])

    def render(self, body):
        aliases = list('abcd'[:self.n])
        imports = []
        for mod in ('statistics', 'math', 'collections', 'itertools', 're', 'operator'):
            if re.search(r'\b' + mod + r'\.', body):
                imports.append('import ' + mod)
        defline = f'def {self.name}({", ".join(self.header)}):'
        steps = []
        if aliases != self.params:
            steps.append(', '.join(aliases) + ' = ' + ', '.join(self.params))
        steps.extend(imports)
        shadowed = sorted(x for x in self.params if hasattr(builtins, x) and re.search(r'\b' + x + r'\b', body))
        if shadowed:
            steps.append('from builtins import ' + ', '.join(shadowed))
        steps.append(body)
        src = defline + '\n' + textwrap.indent('\n'.join(steps), '    ')
        ast.parse(src)
        return src

    def unary(self):
        offer = self.offer
        for op in (
            Op('len(a)', len, r'\b(?:length|size|number of (?:elements|items|characters)|count elements)\b'),
            Op('sum(a)', sum, r'\bsum\b|total'),
            Op('math.prod(a)', checked_product, r'product|multiply'),
            Op('min(a)', min, r'smallest|minimum|\bmin\b|least'),
            Op('max(a)', max, r'largest|maximum|\bmax\b|biggest|greatest'),
            Op('sorted(a)', sorted, r'ascending|sort(?:ed)?\b'),
            Op('sorted(a, reverse=True)', lambda a: sorted(a, reverse=True), r'descending|decreasing'),
            Op('statistics.mean(a)', statistics.mean, r'\b(?:arithmetic )?mean\b|average'),
            Op('statistics.median(a)', statistics.median, r'median'),
            Op('statistics.mode(a)', statistics.mode, r'\bmode\b|most frequent|most common'),
            Op('len(set(a))', lambda a: len(set(a)), r'number of (?:distinct|unique|different)|count (?:distinct|unique|different)'),
            Op('len(a) == len(set(a))', lambda a: len(a) == len(set(a)), r'all (?:distinct|different|unique)|no duplicates'),
            Op('len(a) != len(set(a))', lambda a: len(a) != len(set(a)), r'contains? duplicates|has duplicates|repeated element'),
            Op('list(dict.fromkeys(a))', lambda a: list(dict.fromkeys(a)), r'dedup|without duplicates|remove duplicates|unique elements'),
            Op('sorted(set(a))', lambda a: sorted(set(a)), r'sorted (?:unique|distinct)|unique sorted'),
            Op('list(itertools.accumulate(a))', lambda a: list(itertools.accumulate(a)), r'prefix sum|running sum|cumulative sum'),
            Op('list(itertools.accumulate(a, max))', lambda a: list(itertools.accumulate(a, max)), r'(?:rolling|running|cumulative|prefix) max|largest so far|maximum so far'),
            Op('a == a[::-1]', lambda a: a == a[::-1], r'palindrom'),
            Op('a[::-1]', lambda a: a[::-1], r'reverse'),
            Op('a[0]', lambda a: a[0], r'first (?:element|character|item)'),
            Op('a[-1]', lambda a: a[-1], r'last (?:element|character|item)'),
            Op('a[1:]', lambda a: a[1:], r'without the first|remove (?:the )?first'),
            Op('a[:-1]', lambda a: a[:-1], r'without the last|remove (?:the )?last'),
            Op('a[::2]', lambda a: a[::2], r'even (?:positions|indices|indexes)|every other'),
            Op('a[1::2]', lambda a: a[1::2], r'odd (?:positions|indices|indexes)'),
            Op('all(a)', all, r'all (?:true|truthy)'),
            Op('any(a)', any, r'any (?:true|truthy)'),
            Op('dict(collections.Counter(a))', lambda a: dict(collections.Counter(a)), r'frequenc|occurrences|histogram'),
            Op('max(a) - min(a)', lambda a: max(a) - min(a), r'range|largest difference|difference between (?:the )?max'),
            Op('(sum(a), math.prod(a))', lambda a: (sum(a), checked_product(a)), r'sum and (?:the )?product|sum.{0,30}multiply'),
            Op('(min(a), max(a))', lambda a: (min(a), max(a)), r'min.*max|smallest.*largest'),
            Op('sorted(set(a))[1]', lambda a: sorted(set(a))[1], r'second smallest'),
            Op('sorted(set(a))[-2]', lambda a: sorted(set(a))[-2], r'second largest'),
            Op('next((x for x in a if a.count(x) == 1), None)', lambda a: next((x for x in a if a.count(x) == 1), None), r'first (?:non.repeating|unique)'),
            Op('max(a, key=len) if a else None', lambda a: max(a, key=len) if a else None, r'longest'),
            Op('min(a, key=len) if a else None', lambda a: min(a, key=len) if a else None, r'shortest'),
            Op('all(x <= y for x, y in zip(a, a[1:]))', lambda a: all(x <= y for x, y in zip(a, a[1:])), r'is sorted|non.decreasing|ascending order|increasing order'),
            Op('all(x < y for x, y in zip(a, a[1:]))', lambda a: all(x < y for x, y in zip(a, a[1:])), r'strictly increasing'),
            Op('all(x >= y for x, y in zip(a, a[1:]))', lambda a: all(x >= y for x, y in zip(a, a[1:])), r'non.increasing|decreasing order'),
            Op('all(x <= y for x, y in zip(a, a[1:])) or all(x >= y for x, y in zip(a, a[1:]))', lambda a: all(x <= y for x,y in zip(a,a[1:])) or all(x >= y for x,y in zip(a,a[1:])), r'monoton'),
            Op('[y - x for x, y in zip(a, a[1:])]', lambda a: [y - x for x, y in zip(a, a[1:])], r'consecutive differences|adjacent differences'),
            Op('[x for row in a for x in row]', lambda a: [x for row in a for x in row], r'flatten|concatenate lists'),
            Op('[list(row) for row in zip(*a)]', lambda a: [list(row) for row in zip(*a)], r'transpose'),
            Op("''.join(a)", ''.join, r'concatenat|join'),
            Op("' '.join(a)", ' '.join, r'join.*space|space.separated'),
            Op("', '.join(a)", ', '.join, r'comma.separated'),
            Op('any(x < 0 for x in itertools.accumulate(a))', lambda a: any(x < 0 for x in itertools.accumulate(a)), r'negative balance|balance.*negative|below zero|running sum.*negative'),
            Op('sum(abs(x - statistics.mean(a)) for x in a) / len(a)', lambda a: statistics.mean(abs(x-statistics.mean(a)) for x in a), r'mean absolute deviation|average absolute deviation'),
        ):
            if not self.supports(0, list, tuple, str, dict):
                continue
            offer(op.cue, op.code, op.fn)

    def sequence(self):
        if self.n > 2:
            return
        samples = [v for xs in self.values for v in xs[0]]
        nums = not samples or all(type(v) in (int, float) for v in samples)
        strs = not samples or all(type(v) == str for v in samples)
        int_data = not samples or all(type(v) == int for v in samples)
        seq = self.supports(0, list, tuple)
        if not samples:
            if not seq or 'str' in self.types[0] or self.score(r'\blist of (?:strings|words)|\bwords\b'):
                nums = int_data = False
            elif 'int' in self.types[0] or 'float' in self.types[0] or self.score(r'\b(?:numbers|integers|positive|negative|odd|even|zero|greater|smaller|squares?)\b'):
                strs = False
        # Predicates are chosen independently of mappers, then fed to a collector.
        predicates = [Op('', lambda x, *_: True, '', 0)]
        transforms = [Op('x', lambda x, *_: x, '', 0)]
        if self.n == 1:
            predicates += [
                Op('a.count(x) == 1', lambda x, a: a.count(x)==1, r'appear.*once|occur.*once|non.repeated|not repeated|all (?:copies|occurrences)'),
                Op('a.count(x) > 1', lambda x, a: a.count(x)>1, r'only repeated|more than once|appear.*multiple'),
                Op('isinstance(x, int)', lambda x, a: isinstance(x,int), r'only (?:the )?integers?|filter.*integers?|int values'),
                Op('isinstance(x, str)', lambda x, a: isinstance(x,str), r'only (?:the )?strings?|filter.*strings?'),
                Op('x is not None', lambda x, a: x is not None, r'(?:remove|exclude|drop).*none'),
            ]
            if nums:
                predicates.extend([
                    Op('x > 0', lambda x,a: x>0, r'\bpositive|greater than (?:zero|0)'),
                    Op('x >= 0', lambda x,a: x>=0, r'non.?negative|remove negative'),
                    Op('x < 0', lambda x,a: x<0, r'negative|below (?:zero|0)'),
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
                    Op('x ** 2', lambda x,a: x*x, r'square'),
                    Op('x ** 3', lambda x,a: x**3, r'cub(?:e|ic)'),
                    Op('abs(x)', lambda x,a: abs(x), r'absolute|magnitude|\babs\b'),
                    Op('math.ceil(x)', lambda x,a: math.ceil(x), r'ceil|round(?:ed)? up'),
                    Op('math.floor(x)', lambda x,a: math.floor(x), r'floor|round(?:ed)? down'),
                    Op('round(x)', lambda x,a: round(x), r'round'),
                    Op('str(x)', lambda x,a: str(x), r'to strings?|convert.*str'),
                ])
            if int_data:
                predicates.extend([
                    Op('x % 2 == 0', lambda x,a: x % 2 == 0, r'even|divisible by (?:2|two)'),
                    Op('x % 2 != 0', lambda x,a: x % 2 != 0, r'odd'),
                    Op('x >= 2 and all(x % d for d in range(2, math.isqrt(x)+1))', lambda x,a: prime(x), r'\bprimes?\b'),
                    Op('x >= 0 and math.isqrt(x) ** 2 == x', lambda x,a: x >= 0 and math.isqrt(x)**2==x, r'perfect square'),
                ])
                transforms.extend([
                    Op('sum(map(int, str(abs(x))))', lambda x,a: sum(digits(x)), r'sum of (?:the )?digits|digit sum'),
                    Op('bin(x).count("1")', lambda x,a: bin(x).count('1'), r'one bits|number of ones|set bits|binary'),
                ])
                for k in {int(v) for v in re.findall(r'(?:divisible by|multiple[s]? of)\s+([1-9]\d?)\b', self.text)}:
                    predicates.append(Op(f'x % {k} == 0', lambda x,a,k=k: x%k==0, 'divisible|multiple', 4))
            if strs:
                predicates.extend([
                    Op('x == x[::-1]', lambda x,a: x == x[::-1], r'palindrom'),
                    Op('x.isdigit()', lambda x,a: x.isdigit(), r'digit|numeric|numbers'),
                    Op('x.isalpha()', lambda x,a: x.isalpha(), r'alphabetic|only letters?|all letters?'),
                    Op('x.isupper()', lambda x,a: x.isupper(), r'upper.?case|capital', 4),
                    Op('x.islower()', lambda x,a: x.islower(), r'lower.?case', 4),
                    Op('x.lower() in "aeiou"', lambda x,a: x.lower() in 'aeiou', r'vowels?'),
                    Op('x.lower() not in "aeiou"', lambda x,a: x.lower() not in 'aeiou', r'remove.*vowel|without.*vowel|consonant'),
                    Op('x.strip()', lambda x,a: x.strip(), r'non.?empty|blank|white.?space'),
                    Op('len(x) % 2 == 0', lambda x,a: len(x)%2 == 0, r'even length|length is even'),
                    Op('len(x) % 2 == 1', lambda x,a: len(x)%2 == 1, r'odd length|length is odd'),
                ])
                transforms.extend([
                    Op('len(x)', lambda x,a: len(x), r'length|number of characters'),
                    Op('x.lower()', lambda x,a: x.lower(), r'lower.?case'),
                    Op('x.upper()', lambda x,a: x.upper(), r'upper.?case'),
                    Op('x[::-1]', lambda x,a: x[::-1], r'reverse'),
                    Op('x.strip()', lambda x,a: x.strip(), r'strip|trim|whitespace'),
                    Op('x[0]', lambda x,a: x[0], r'initial|first (?:letter|character)'),
                    Op('x[-1]', lambda x,a: x[-1], r'last (?:letter|character)'),
                    Op('int(x)', lambda x,a: int(x), r'to (?:numbers?|integers?)|convert.*int'),
                    Op('ord(x)', lambda x,a: ord(x), r'character code|ascii|ordinal'),
                ])
        elif self.n == 2:
            predicates += [
                Op('x == b', lambda x,a,b: x == b, r'occur|equal|count'),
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
                    Op('x < b', lambda x,a,b: x < b, r'less|smaller|below|lower'),
                    Op('x <= b', lambda x,a,b: x <= b, r'at most|no greater|less than or equal'),
                    Op('x > b', lambda x,a,b: x > b, r'larger|greater|above|higher|exceed'),
                    Op('x >= b', lambda x,a,b: x >= b, r'at least|no less|greater than or equal'),
                    Op('x % b == 0', lambda x,a,b: x % b == 0, r'divisible|multiple'),
                ])
                if self.supports(1, int, float):
                    transforms += [
                        Op('x + b', lambda x,a,b: x+b, r'add|increment|increase'),
                        Op('x - b', lambda x,a,b: x-b, r'subtract|decrease'),
                        Op('x * b', lambda x,a,b: x*b, r'multiply|scale|times'),
                        Op('x % b', lambda x,a,b: x%b, r'remainder|modulo'),
                    ]
        result_types = {type(y) for y in self.target}
        if not result_types and fallback_type(self.out_type):
            result_types = {fallback_type(self.out_type)}
        for pred in predicates:
            if pred.code and not self.score(pred.cue) and not self.target:
                continue
            for transform in transforms:
                if not pred.code and transform.code == 'x':
                    continue
                if self.n == 2 and not pred.code and 'b' not in transform.code:
                    continue
                if pred.code and transform.code != 'x' and not (self.score(transform.cue) or self.score(pred.cue)):
                    continue
                if not self.target and transform.code != 'x' and not self.score(transform.cue):
                    continue
                cues = [(k.cue, k.weight) for k in (pred, transform)]
                expr = transform.code + ' for x in a' + (' if ' + pred.code if pred.code else '')
                def pipeline(a, *args):
                    return [transform.fn(x, a, *args) for x in a if pred.fn(x, a, *args)]
                if not result_types or list in result_types:
                    self.add('[' + expr + ']', pipeline, cues + [(r'list|array|filter|only|elements?|every', 1)])
                    if self.score(r'sort') and (self.target or self.score(r'filter|map|keep|only|remove|each')):
                        self.add('sorted(' + expr + ')', lambda *args: sorted(pipeline(*args)), cues + [(r'sort', 2)])
                if not result_types or str in result_types:
                    self.add("''.join(" + expr + ')', lambda *args: ''.join(pipeline(*args)), cues + [(r'string|join|letters?|remove|characters?', 1.2)])
                if not result_types or int in result_types or float in result_types:
                    self.add('sum(' + expr + ')', lambda *args: sum(pipeline(*args)), cues + [(r'sum|total|add up', 3)])
                    if self.score(r'max|largest|highest'):
                        self.add('max(' + expr + ')', lambda *args: max(pipeline(*args)), cues + [(r'max|largest|highest', 3)])
                    if self.score(r'product|multiply') and nums:
                        self.add('math.prod(' + expr + ')', lambda *args: checked_product(pipeline(*args)), cues + [(r'product|multiply', 3)])
                if pred.code and transform.code == 'x':
                    expression = pred.code + ' for x in a'
                    if not result_types or int in result_types:
                        self.add('sum(1 for x in a if ' + pred.code + ')', lambda *args: len(pipeline(*args)), cues + [(r'count|number of|how many', 4)])
                    if not result_types or bool in result_types:
                        self.add('all(' + expression + ')', lambda a,*args: all(pred.fn(x,a,*args) for x in a), cues + [(r'\ball\b|every|each', 3)])
                        self.add('any(' + expression + ')', lambda a,*args: any(pred.fn(x,a,*args) for x in a), cues + [(r'\bany\b|at least|there is|exists?', 3)])
                if seq and not pred.code and transform.code != 'x' and self.n == 1 and self.score('sort|order'):
                    for descending, cue in ((False, r'ascending|increasing'), (True, r'descending|decreasing')):
                        desc = ', reverse=True' if descending else ''
                        self.add(f'sorted(a, key=lambda x: {transform.code}{desc})', lambda a: sorted(a, key=lambda v: transform.fn(v,a), reverse=descending), cues + [(r'sort', 5), (cue, 2)])
        if self.n == 1 and nums:
            self.offer(r'(?:normaliz|rescal|scale).*0.*1|unit interval', '[(x - min(a)) / (max(a) - min(a)) for x in a]', lambda a: [(x-min(a))/(max(a)-min(a)) for x in a])
            self.offer(r'even (?:positions|indices|indexes)', 'sum(a[::2])', lambda a: sum(a[::2]))
            self.offer(r'odd (?:positions|indices|indexes)', 'sum(a[1::2])', lambda a: sum(a[1::2]))
            self.offer(r'prefix|cumulative|running|rolling min', 'list(itertools.accumulate(a, min))', lambda a: list(itertools.accumulate(a, min)))
        if self.n == 2 and nums and self.supports(1, int, float):
            for comparator, op, cue in [('<', operator.lt, r'closer|less than|below'), ('<=', operator.le, r'within|at most|no more than'), ('==', operator.eq, r'equal|exactly')]:
                expr = f'any(abs(x - y) {comparator} b for x, y in itertools.combinations(a, 2))'
                self.add(expr, lambda a,b: any(op(abs(x-y), b) for x,y in itertools.combinations(a, 2)), [(cue, 4), (r'pair|two|distance|difference', 2)])
            self.offer(r'(?:two|pair).*sum|target sum', 'any(x + y == b for x, y in itertools.combinations(a, 2))', lambda a,b: any(x+y == b for x,y in itertools.combinations(a, 2)))

    def numeric(self):
        offer = self.offer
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
        if not self.supports(0, int):
            return
        if self.score(r'prime|factor|divisor'):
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
                self.add(f'[x for x in range(2, {end}) if all(x % d for d in range(2, math.isqrt(x) + 1))]',
                         lambda a: [x for x in range(2,limited(a)+plus) if prime(x)],
                         [(r'primes?\b', 4), (r'up to|inclusive' if plus else r'less than|below|smaller than', 2)])
        if self.score(r'fibo|tribo|recurr|sequence|series|previous|preceding|sum of (?:last|the last)'):
            self.recurrence()
        if self.score(r'join|space|separat|range|string'):
            for start in (0, 1):
                for offset in (0, 1):
                    for sep, cue in [(' ', 'space'), (', ', 'comma'), ('', 'concatenat')]:
                        end = 'a' if not offset else 'a + 1'
                        self.add(f'{sep!r}.join(map(str, range({start}, {end})))', lambda a: sep.join(map(str,range(start,limited(a)+offset))),
                                 [(cue, 2), ('join|separat|string', 3), (r'from 0|from zero' if start==0 else r'from 1|from one', 1), (r'inclusive' if offset else r'exclusive', 1)])
        if self.score(r'(?:even|odd).*digits?|digits?.*(?:even|odd)'):
            for p in (0, 1):
                for kind, op in [('count', len), ('sum', sum), ('product', math.prod)]:
                    spelling = {'count':'len', 'sum':'sum', 'product':'math.prod'}[kind]
                    expr = f'{spelling}([int(x) for x in str(abs(a)) if int(x) % 2 == {p}])'
                    self.add(expr, lambda a: op([x for x in digits(a) if x%2==p]), [('odd' if p else 'even', 3), (kind, 3), ('digit',1)])
            offer(r'even and odd|even.*odd digit', 'tuple(sum(1 for x in str(abs(a)) if int(x) % 2 == p) for p in (0, 1))', lambda a: tuple(sum(x%2==p for x in digits(a)) for p in (0,1)), 8)

    def recurrence(self):
        seeds = [(0,1), (1,1), (0,0,1), (0,1,1), (1,1,1)]
        initial = {}
        for i, v in re.findall(r'(?:\w+)\s*[\[(]\s*([0-5])\s*[\])]\s*=\s*(-?\d{1,4})\b', self.text):
            initial[int(i)] = int(v)
        for xs,out in self.cases:
            if type(out) == int and 0 <= xs[0] <= 5:
                initial[xs[0]] = out
        # Stop at the first gap. Later observations test the recurrence, and
        # must not be copied into its initial state.
        prefix = []
        while len(prefix) in initial:
            prefix.append(initial[len(prefix)])
        for width in range(2, len(prefix)+1):
            if any(args[0] >= width for args, _ in self.cases):
                seeds.insert(0, tuple(prefix[:width]))
        for seed in dict.fromkeys(seeds):
            k = len(seed)
            pattern = r'fibo' if k==2 else (r'tribo' if k==3 else rf'\b{k}\b')
            for output, offset in [('vals[a]',1), ('vals[:a]',0), ('vals[:a + 1]',1), ('vals[a - 1]',0)]:
                def recurrence(a):
                    limited(a,1000)
                    vals = list(seed)
                    for _ in range(k, a+offset):
                        vals.append(sum(vals[-k:]))
                    return vals[:a+offset] if ':' in output else vals[a+offset-1]
                body = f'vals = {list(seed)!r}\nfor _ in range({k}, a + {offset}):\n    vals.append(sum(vals[-{k}:]))\nreturn {output}'
                cue = r'first|list' if ':' in output else r'nth|n.th|term|element'
                self.add(body, recurrence, [(pattern,4), (r'previous|recurr|preceding',2), (cue,2)], weight=(2 if seed==seeds[0] else 0), body=True)

    def string(self):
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
            self.offer(cue, expr, fn)
        if self.score(r'palindrom'):
            self.offer(r'ignor|case.insensitive|alphanumeric', 'value = "".join(x for x in a.casefold() if x.isalnum())\nreturn value == value[::-1]', lambda a: (s:=''.join(x for x in a.casefold() if x.isalnum()))==s[::-1], 7, True)
            self.offer(r'append|extend|shortest|adding|make', 'for i in range(len(a) + 1):\n    if a[i:] == a[i:][::-1]:\n        return a + a[:i][::-1]', lambda a: next(a+a[:i][::-1] for i in range(len(a)+1) if a[i:]==a[i:][::-1]), 7, True)
        if self.score(r'paren|bracket|balanced|nesting|nested|matching'):
            self.brackets()
        if self.score(r'cipher|shift|rotat|encode|decode|alphabet'):
            for offset in (-1,1,-2,2,-3,3,13):
                def rotated(a):
                    return ''.join(chr((ord(x)-97+offset)%26+97) if 'a' <= x <= 'z' else x for x in a)
                code = f"''.join(chr((ord(x) - 97 + ({offset})) % 26 + 97) if 'a' <= x <= 'z' else x for x in a)"
                cue = r'decode|backward' if offset<0 else r'encode|forward'
                self.add(code, rotated, [(cue, 2), ('shift|cipher', 2), (rf'\b{abs(offset)}\b', 2)])
        if self.score(r'words?|digits?|characters?|letters?|upper|lower|vowel|consonant'):
            for rule, fn, cue in [
                ('x.isupper()', str.isupper, 'upper|capital'),
                ('x.islower()', str.islower, 'lower'),
                ('x.lower() in "aeiou"', lambda x:x.lower() in 'aeiou', 'vowel'),
                ('x.isalpha() and x.lower() not in "aeiou"', lambda x:x.isalpha() and x.lower() not in 'aeiou', 'consonant'),
                ('x.isdigit()', str.isdigit, 'digit'),
                ('x.isalpha()', str.isalpha, 'alphabet|letter'),
            ]:
                if not self.score(cue):
                    continue
                self.add('sum(ord(x) for x in a if ' + rule + ')', lambda a: sum(ord(x) for x in a if fn(x)), [(cue,3), ('ascii|code|ordinal',4)])
                self.add('sum(' + rule + ' for x in a)', lambda a: sum(fn(x) for x in a), [(cue,3), (r'count|number of',3)])
                self.add("''.join(x for x in a if not (" + rule + '))', lambda a: ''.join(x for x in a if not fn(x)), [(cue, 3), ('remove|exclude|without', 3)])
        for old, new in re.findall(r"""(?:replace|substitute)\s+(?:all\s+)?["']([^"'\n]{1,16})["']\s+(?:with|by)\s+["']([^"'\n]{0,16})["']""", self.text):
            self.offer('replace|substitute', f'a.replace({old!r}, {new!r})', lambda a: a.replace(old,new), 7)

    def brackets(self):
        pairs = [('(',')'), ('[',']'), ('<','>'), ('{','}')]
        for left, right in pairs:
            if not any(left in x[0] or right in x[0] for x in self.values) and self.values:
                continue
            def chunks(s):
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
            self.offer(r'balanced|valid|correct|matching', base, lambda a: chunks(a)[0], 6, True)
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
                self.offer(cue, code, lambda a: chunks(a)[mode], 7, True)
                if mode == 2:
                    self.offer('maximum depth|max depth', code.replace('return result','return max(result, default=0)'), lambda a: max(chunks(a)[2],default=0),7,True)

    def multi(self):
        offer = self.offer
        if self.n >= 3:
            args = ', '.join('abcd'[:self.n])
            if all(self.supports(i,int,float) for i in range(self.n)):
                for spelling, operation, cue in [('max',max,'largest|maximum|greatest'), ('min',min,'minimum|smallest|least'), ('statistics.median',statistics.median,'median|middle')]:
                    offer(cue, f'{spelling}([{args}])', lambda *xs: operation(xs))
                offer(r'sum|total', f'sum([{args}])', lambda *xs: sum(xs))
                offer(r'average|mean', f'statistics.mean([{args}])', lambda *xs: statistics.mean(xs))
                offer(r'product|multiply', f'math.prod([{args}])', lambda *xs: math.prod(xs))
                offer(r'distinct|different|unique', f'len(set([{args}])) == {self.n}', lambda *xs: len(set(xs))==len(xs))
                offer(r'are equal|identical|all the same', f'len(set([{args}])) == 1', lambda *xs: len(set(xs))==1)
                if self.n == 3:
                    offer('between|clamp|limit|bound', 'max(b, min(c, a))', lambda a,b,c:max(b,min(c,a)))
                    offer(r'between|range', 'b <= a <= c', lambda a,b,c:b <= a <= c)
                    offer(r'between|range', 'a <= b <= c', lambda a,b,c:a <= b <= c)
                    offer(r'sum.*(?:other|remaining)|sum.*two', 'a + b == c or b + c == a or a + c == b', lambda a,b,c:a+b==c or b+c==a or a+c==b)
                    offer(r'linear|multiply.*add', 'a * b + c', lambda a,b,c:a*b+c)
                    offer(r'modulo|remainder|power', 'pow(a, b, c)', lambda a,b,c:pow(a,limited(b,10**9),c))
                    offer(r'valid triangle|form a triangle', 'min(a,b,c) > 0 and a+b+c > 2*max(a,b,c)', lambda a,b,c:min(a,b,c)>0 and a+b+c>2*max(a,b,c))
                    offer(r'right.*triangle|pythagor', 'x, y, z = sorted((a, b, c))\nreturn x > 0 and x*x + y*y == z*z', lambda *xs:min(xs)>0 and sum(x*x for x in xs)==2*max(xs)**2, 7, True)
                    if self.score('area|heron'):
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
                            self.add(code, lambda *xs: area(*xs) if places is None else round(area(*xs),places),
                                     [('area|heron',6),(r'round|decimal' if places==2 else '', 2)], body=True)
                if self.n == 4:
                    offer(r'distance|euclidean', 'math.hypot(a-c, b-d)',lambda a,b,c,d:math.hypot(a-c,b-d))
                    offer(r'overlap|intersect', 'max(0, min(b,d)-max(a,c))',lambda a,b,c,d:max(0,min(b,d)-max(a,c)))
            if self.n==3 and self.supports(0,str):
                offer(r'replace|substitute', 'a.replace(b, c)', lambda a,b,c: a.replace(b,c))
                offer(r'slice|substring', 'a[b:c]', lambda a,b,c: a[b:c])
            if self.n==3 and self.supports(0,list,tuple):
                offer(r'between|within|range', '[x for x in a if b <= x <= c]', lambda a,b,c:[x for x in a if b<=x<=c])
            return
        if self.supports(0,int,float) and self.supports(1,int,float):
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
            if self.score(r'base|radix'):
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
            if self.score(r'between|interval|range|even|odd|prime|divisible'):
                for pred, test, cue in [('x % 2 == 0',lambda x:x%2==0,'even'), ('x % 2 != 0',lambda x:x%2!=0,'odd'), ('x >= 2 and all(x % d for d in range(2, math.isqrt(x)+1))',prime,'prime')]:
                    def filtered(a,b):
                        limited(abs(b-a), 2048)
                        return [x for x in range(min(a,b),max(a,b)+1) if test(x)]
                    basis = '[x for x in range(min(a, b), max(a, b) + 1) if ' + pred + ']'
                    self.add(basis, filtered, [(cue,4), ('between|range|interval',2)])
                    self.add('sum(' + basis + ')', lambda a,b:sum(filtered(a,b)), [(cue,4), ('sum',3)])
                    self.add('len(' + basis + ')', lambda a,b:len(filtered(a,b)), [(cue,4), ('count|number of',3)])
        if self.supports(0,list,tuple,str):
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
        if self.supports(0,list,tuple,str) and self.supports(1,list,tuple,str):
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
            if all(all(type(x) in (int,float) for x in a+b) for a,b in self.values if type(a)==type(b)) and self.supports(0,list) and self.supports(1,list):
                self.offer(r'dot product|inner product|scalar product','sum(x*y for x,y in zip(a,b))',lambda a,b:sum(operator.mul(float(x),float(y)) for x,y in zip(a,b)))
            if self.supports(0,str) and self.supports(1,str):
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
        if self.supports(0,list,tuple) and self.supports(1,str):
            self.offer('join|separat|delimiter', 'b.join(a)', lambda a,b:b.join(a))


def synth(text: str, *, planner=None, parsed=None) -> str | None:
    """Return a complete Python function, or None when the grammar has no answer."""
    try:
        if parsed is None:
            parsed = parse_prompt(text)
        if parsed:
            search = Search(parsed)
            if search.cases and hasattr(planner,'start_review'):
                planner.start_review(search)
            # A grounded domain is a constraint on every hypothesis, including
            # shortcuts the expression grammar could fit to a single example.
            if search.cases and hasattr(planner,"requirements"):
                requirements = planner.requirements(search)
                if requirements:
                    result = planner.relate(search,requirements)
                    return search.review.finish(planner,search,result) if search.review else result
            result = search.generate()
            if planner is not None and search.cases:
                if result is None:
                    result = planner(search)
                if hasattr(planner,"rank") and not (planner.trace and planner.trace["exact"]):
                    result = planner.rank(search,result)
                if result is None and hasattr(planner, "compose"):
                    result = planner.compose(search)
                if result is None and hasattr(planner, "relate"):
                    result = planner.relate(search)
            return search.review.finish(planner,search,result) if search.review else result
    except (ArithmeticError, ValueError, KeyError, TypeError, SyntaxError, IndexError, RecursionError):
        return None

# A typed, example-directed extension to the original short expressions.
# Each node contains a Python spelling and a separate, fixed evaluator.
# The evaluator consumes only inert literal arguments, never source.
@dataclass
class Witness:
    code: str
    fn: object
    observed: tuple
    reward: float
    used: frozenset
    depth: int
    parent: object = None
    cue: str = ''

    @property
    def priority(self):
        return self.reward - .72 * self.depth - .012 * len(self.code)


class Compose:
    """Enumerate typed compositions and project product targets into smaller goals.

    A sequence view can come from arguments, digits, text, rows, windows or
    prefixes. All views use the same filters, projections and reductions.
    A finite beam merges candidates with the same observations. A new program
    still has to reproduce each example via its own composed evaluator.
    """
    def __init__(self, owner):
        self.s = owner
        self.cases = tuple(owner.values)
        self.goal = tuple(owner.target)
        self.other = {}
        self.limit = 9500
        self.arity = owner.n
        self.score = owner.score
        self.best_verified = None
        self.stats = owner.construction
        self.regions = {}
        self.pivot = {}
        self.recipes = {}
        self.counts = None
        self.parts = {}
        # Invert a tuple or fixed-length list. Every coordinate becomes a new
        # synthesis goal, all sharing the same search through intermediates.
        t = type(self.goal[0])
        if (t in (tuple, list) and 2 <= len(self.goal[0]) <= 4
            and all(type(x) is t and len(x) == len(self.goal[0]) for x in self.goal)
            and (t is tuple or self.score(r'pair|both|respectively|two|first.+second|together'))):
            self.parts = {i: tuple(x[i] for x in self.goal) for i in range(len(self.goal[0]))}
        # Invert a two-way verbal result into a Boolean goal. Only use
        # explicit choices mentioned in the instruction, never arbitrary
        # constants from an expected output.
        self.verbal = ()
        if all(type(v) is str and v and len(v)<=16 and v.lower() in self.s.text for v in self.goal):
            choices = tuple(dict.fromkeys(self.goal))
            if len(choices) == 2 and len(self.goal)>=3:
                self.verbal = choices
        self.types = {type(y) for y in self.goal}
        if self.verbal:
            self.types.add(bool)
        self.types.update(type(x) for v in self.parts.values() for x in v)
        if self.types & {float, int}:
            self.types |= {float, int}
        self.simple = not self.parts and not self.verbal
        self.operands = tuple(re.compile(r'\b'+x+r'\b') for x in 'abcd'[1:self.arity])
        self.tails = tuple(args[1:] for args in self.cases)

    @staticmethod
    def safe(v):
        if isinstance(v, (list,tuple,str,dict)):
            return len(v) <= 2048
        if type(v) is int:
            return v.bit_length() <= 2048
        if type(v) is float:
            return math.isfinite(v)
        return v is None or type(v) is bool

    def make(self, parent, code, fn, cue='', cost=0., label='', weight=2.3, *, terminal=False):
        if self.limit <= 0:
            return
        self.limit -= 1
        stats = self.stats
        stats.attempted += 1
        label = label or cue or code
        if label in parent.used:
            stats.repeated += 1
            return
        expr = code.replace('@',parent.code)
        if len(expr)>370:
            return
        closed = terminal and self.simple
        if closed and self.operands and any(not op.search(expr) for op in self.operands):
            stats.missing_operand += 1
            return
        # A text span can supply support once per path. Cache its locations
        # within this request, never across different instructions.
        hits = self.regions.get(cue)
        if hits is None:
            hits = self.regions[cue] = (frozenset(('at',j) for m in rx(cue).finditer(self.s.text)
                for j in range(m.start(),m.end()) if self.s.text[j].isalnum()) if cue else frozenset())
        credit = self.score(cue)*min(1.8,weight) if hits and parent.used.isdisjoint(hits) else 0
        prior = parent.reward + credit - max(0.,cost)
        if parent.used and credit:
            prior -= .15 * parent.depth
        if closed and ((len(self.cases)==1 and prior<1) or
                       (self.best_verified and prior-.72*(parent.depth+1)-.012*len(expr)
                        <= self.best_verified.priority)):
            stats.dominated += 1
            return
        try:
            if closed:
                # Start each operator at its most recent counterexample. The
                # remaining evaluations are resumed only after this one fits.
                i = self.pivot.get(code,0)
                first = fn(parent.observed[i],*self.tails[i])
                if type(first) not in self.types:
                    stats.type_conflict += 1
                    return
                if not self.safe(first) or not equal(first,self.goal[i]):
                    stats.mismatch += 1
                    return
                if len(self.cases)>1:
                    stats.resumed += 1
                    values = [None]*len(self.cases)
                    values[i] = first
                    for j,o in enumerate(parent.observed):
                        if i==j:
                            continue
                        v = fn(o,*self.tails[j])
                        if not self.safe(v) or not equal(v,self.goal[j]):
                            self.pivot[code] = j
                            stats.mismatch += 1
                            return
                        values[j] = v
                    outputs = tuple(values)
                else:
                    outputs = (first,)
            else:
                outputs = tuple(fn(o,*tail) for o,tail in zip(parent.observed,self.tails))
                if any(not self.safe(o) for o in outputs):
                    return
        except (ArithmeticError, KeyError, TypeError, ValueError, IndexError, AttributeError,
                RecursionError, StopIteration, statistics.StatisticsError):
            return
        # An extra stage that changes none of the displayed values cannot
        # earn credit just because it echoes a word in the statement.
        if parent.depth and outputs==parent.observed and repr(outputs)==repr(parent.observed):
            stats.equivalent += 1
            return
        w = Witness(expr,lambda a,*xs: fn(parent.fn(a,*xs),*xs),outputs,
                    prior,parent.used | {label} | hits,parent.depth+1,parent,cue)
        self.consider(w)
        return w

    def consider(self,w):
        if type(w.observed[0]) not in self.types:
            return
        if self.verbal and type(w.observed[0]) is bool:
            for first,last in (self.verbal,self.verbal[::-1]):
                obs=tuple(first if x else last for x in w.observed)
                if equal(obs,self.goal):
                    fun=lambda *args,p=first,q=last:p if w.fn(*args) else q
                    self.record(Witness(f"{first!r} if {w.code} else {last!r}",
                                        fun,obs,w.reward,w.used,w.depth+1,w))
        if equal(w.observed,self.goal):
            self.record(w)
        for j,subgoal in self.parts.items():
            old = self.other.get(j)
            if (old is None or old.priority < w.priority) and equal(w.observed,subgoal):
                self.other[j] = w

    def record(self,w):
        if self.best_verified and w.priority <= self.best_verified.priority:
            return
        if len(self.cases)<2 and w.reward<1:
            return
        if self.arity>1 and not all(re.search(r'\b'+x+r'\b',w.code) for x in 'abcd'[1:self.arity]):
            return
        if not all(equal(w.fn(*args),expected) for args,expected in self.s.cases):
            return
        self.best_verified = w
        # Reuse the same final verification and rendering as the short grammar.
        self.s.add(w.code,w.fn,weight=w.reward-.72*w.depth+.4)
        if self.s.review:
            self.s.paths['return '+w.code] = derivation(w,self.s.text)

    def seeds(self):
        root = Witness('a',lambda a,*xs:a,tuple(x[0] for x in self.cases),0.,frozenset(),0)
        if self.arity > 2:
            if all(all(type(x) in (int,float) for x in v) for v in self.cases):
                args = ', '.join('abcd'[:self.arity])
                yield self.make(root,'['+args+']', lambda a,*xs:[a,*xs])
            return
        if self.s.supports(0,list,tuple,str):
            yield root
            if self.arity==2:
                if self.s.supports(1,list,tuple,str):
                    yield self.make(root,'list(zip(@, b))',lambda a,b:list(zip(a,b)),r'pair|zip|correspond')
                    if all(type(x[0]) is type(x[1]) for x in self.cases):
                        yield self.make(root,'(@ + b)',operator.add,r'combine|concatenat|together|merge')
                        if self.score('join|concatenat|either|both|order|combin'):
                            yield self.make(root,'(b + @)',lambda a,b:b+a,r'combine|concatenat|together|merge')
                if self.s.supports(1,int) and self.score('consecutive|size|block|window|groups?|chunk|length'):
                    def windows(u,k):
                        if not 1<=k<=128 or len(u)>256:
                            raise ValueError
                        return [u[i:i+k] for i in range(len(u)-k+1)]
                    yield self.make(root,'[@[i:i+b] for i in range(len(@)-b+1)]',windows,
                                    r'consecutive|size|block|window|groups?|chunk|length')
            if self.s.supports(0,str):
                yield self.make(root,'@.split()',lambda u,*_:u.split(),r'word|token|white.?space|split')
                yield self.make(root,'@.splitlines()',lambda u,*_:u.splitlines(),r'lines?')
                for sep in [',','-','_',';',':','/','.']:
                    if any(sep in arg[0] for arg in self.cases):
                        yield self.make(root,f'@.split({sep!r})',lambda u,*_,d=sep:u.split(d),r'words?|split|separat|fields?')
                if self.arity==2 and self.s.supports(1,str):
                    yield self.make(root,'@.split(b)',str.split,r'words?|split|separat|fields?')
                if self.score('letter|word|alpha|digit|number|integer|token|punctuation'):
                    for pattern in [r'[A-Za-z]+',r'\d+',r'[+-]?\d+',r'\w+']:
                        yield self.make(root,f're.findall({pattern!r}, @)',
                                        lambda u,*_,p=pattern:re.findall(p,u),r'words?|numbers?|digits?|integers?|tokens?')
            if self.score(r'pair|neighbor|consecutive|adjacent|distance|successive|difference|next'):
                yield self.make(root,'list(zip(@, @[1:]))',lambda a,*_:list(zip(a,a[1:])),
                                r'neighbor|consecutive|adjacent|successive|difference|next')
            if self.score(r'pairs? of (?:elements|numbers)|closest|farthest|any two|two elements') and all(len(v)<55 for v in root.observed):
                yield self.make(root,'list(itertools.combinations(@, 2))',
                                lambda a,*_:list(itertools.combinations(a,2)),r'pairs? of (?:elements|numbers)|closest|farthest|any two|two elements')
            if self.score(r'prefix|suffix|running|cumulative|so far|up to|previous|accumul'):
                yield self.make(root,'list(itertools.accumulate(@))',
                                lambda a,*_:list(itertools.accumulate(a)),r'running|cumulative|so far|accumul')
                if all(len(v)<128 for v in root.observed):
                    yield self.make(root,'[@[:i+1] for i in range(len(@))]',
                                    lambda u,*_:[u[:i+1] for i in range(len(u))],r'prefix|up to|so far')
                    yield self.make(root,'[@[i:] for i in range(len(@))]',
                                    lambda u,*_:[u[i:] for i in range(len(u))],r'suffix')
        if self.s.supports(0,int):
            yield self.make(root,'list(map(int, str(abs(@))))',lambda x,*_:digits(x),r'digit|decimal')
            yield self.make(root,'bin(abs(@))[2:]',lambda x,*_:bin(abs(x))[2:],r'bit|binary|base.?2')
            yield self.make(root,'str(abs(@))',lambda x,*_:str(abs(x)),r'digit|decimal')
            for start in [0,1]:
                for delta in [0,1]:
                    cue = r'inclusive|including|through|up to' if delta else r'less than|below|exclusive'
                    yield self.make(root,f'list(range({start}, @{" + 1" if delta else ""}))',
                                    lambda a,*_,s=start,d=delta:list(range(s,limited(a,256)+d)),cue)
            if self.arity==2 and self.s.supports(1,int):
                def interval(a,b):
                    limited(abs(b-a),256)
                    return list(range(min(a,b),max(a,b)+1))
                yield self.make(root,'list(range(min(@, b), max(@, b)+1))',interval,r'between|inclusive|range|interval')
        if self.s.supports(0,dict):
            for f in ['items','keys','values']:
                yield self.make(root,f'list(@.{f}())',lambda a,*_,field=f:list(getattr(a,field)()),f)

    def atomics(self,domain):
        """Features may be used in a map, a filter, a tie-break or a sort key."""
        if domain <= {float,int}:
            if domain=={int} and self.score(r'factor|divisor|prime'):
                def divisor_count(x):
                    return sum(x % n==0 for n in range(1,limited(x,4096)+1))
                yield 'sum(x%d==0 for d in range(1,x+1))',divisor_count,r'divisor|factor'
            yield 'abs(x)',abs,r'absolute|magnitude'
            yield 'x*x',lambda x:x*x,r'squar'
            yield 'x**3',lambda x:x**3,r'cub'
            yield 'math.floor(x)',math.floor,r'floor|round down'
            yield 'math.ceil(x)',math.ceil,r'ceil|round up'
            yield 'round(x)',round,r'round'
            yield 'str(x)',str,r'string|convert|text'
            yield '-x',operator.neg,r'negate|opposite sign|negation'
            if domain=={int}:
                yield 'sum(map(int, str(abs(x))))',lambda x:sum(digits(x)),r'digit.*sum|sum.*digit'
                yield 'len(str(abs(x)))',lambda x:len(str(abs(x))),r'digit|length'
                yield 'abs(x) % 10',lambda x:abs(x)%10,r'unit|last digit'
                yield 'int(str(abs(x))[0])',lambda x:int(str(abs(x))[0]),r'first digit|leading digit'
                yield 'bin(x).count("1")',lambda x:bin(x).count('1'),r'bits?\b|binary|number of ones'
                yield 'x % 2',lambda x:x%2,r'parity|odd|even'
        if domain <= {str,list,tuple}:
            yield 'len(x)',len,r'length|size|longest|shortest|number of(?!\s+(?:unique|distinct|different))'
            yield 'len(set(x))',lambda x:len(set(x)),r'unique|distinct|different'
            yield 'x[0]',operator.itemgetter(0),r'first|initial|start'
            yield 'x[-1]',operator.itemgetter(-1),r'last|final|end'
            yield 'x[::-1]',lambda x:x[::-1],r'reverse|backward'
            if domain=={str}:
                yield 'x.lower()',str.lower,r'lower|ignor(?:e|ing) case|case.insensitive'
                yield 'x.upper()',str.upper,r'upper|capital'
                yield 'x.strip()',str.strip,r'trim|space|strip'
                yield 'x.swapcase()',str.swapcase,r'swap|invert|toggle'
                yield 'ord(x)',ord,r'ascii|code|ordinal'
                yield 'int(x)',int,r'integer|digit|numbers?'
                yield 'x.split()',str.split,r'word|token'
                yield 'x.title()',str.title,r'title|capital'
                yield 'x.capitalize()',str.capitalize,r'capital|first letter'
                yield 'len(x.split())',lambda x:len(x.split()),r'word count|number of words'
                yield 'sum(y.isupper() for y in x)',lambda x:sum(y.isupper() for y in x),r'capital|uppercase'
                yield 'sum(y.isdigit() for y in x)',lambda x:sum(y.isdigit() for y in x),r'digit'
                yield 'sum(z in "aeiou" for z in x.lower())',lambda x:sum(z in 'aeiou' for z in x.lower()),r'vowel'
                yield '"".join(sorted(x))',lambda x:''.join(sorted(x)),r'sort|alphabet|anagram'
            if domain <= {list,tuple}:
                yield 'min(x)',min,r'min|smallest|least'
                yield 'max(x)',max,r'max|largest|highest'
                yield 'sum(x)',sum,r'sum|total|add'
                yield 'math.prod(x)',checked_product,r'product|multipl'
                yield 'statistics.mean(x)',statistics.mean,r'average|mean'
                yield 'sorted(x)',sorted,r'sort|order'
                yield 'x[1]-x[0]',lambda x:x[1]-x[0],r'difference|subtract|change'
                yield 'abs(x[0]-x[1])',lambda x:abs(x[0]-x[1]),r'distance|difference|gap|closest|farthest'

    def predicates(self,domain):
        if domain <= {int,float}:
            for what,op,cue in [
                    ('>',operator.gt,r'positive|larger|above|greater|more than'),
                    ('<',operator.lt,r'negative|smaller|below|less than'),
                    ('==',operator.eq,r'equal|exactly|zero'),
                    ('!=',operator.ne,r'except|non.?zero|exclude'),
                    ('>=',operator.ge,r'at least|no less|non.?negative'),
                    ('<=',operator.le,r'at most|no more|non.?positive')]:
                yield 'x '+what+' 0',lambda x,*_,f=op:f(x,0),cue
                if self.arity==2 and self.s.supports(1,int,float):
                    yield 'x '+what+' b',op,cue
                if self.score(cue):
                    for k in sorted({int(x) for x in re.findall(r'\b\d{1,2}\b',self.s.text) if int(x)})[:4]:
                        yield 'x '+what+' '+str(k), lambda x,*_,f=op,c=k:f(x,c),cue
            if domain == {int}:
                yield 'x%2 == 0',lambda x,*_:x%2==0,r'even|divisible by two'
                yield 'x%2 != 0',lambda x,*_:x%2!=0,r'odd'
                yield 'x>=2 and all(x%d for d in range(2, math.isqrt(x)+1))',lambda x,*_:prime(x),r'prime'
                yield 'x>=0 and math.isqrt(x)**2==x',lambda x,*_:x>=0 and math.isqrt(x)**2==x,r'perfect square'
                if self.arity==2 and self.s.supports(1,int):
                    yield 'x%b == 0',lambda x,b:x%b==0,r'divisible|multiple'
        if domain=={str}:
            yield 'x.isdigit()',lambda x,*_:x.isdigit(),r'number|digit'
            yield 'x.isalpha()',lambda x,*_:x.isalpha(),r'letter|alphabet'
            yield 'x.isupper()',lambda x,*_:x.isupper(),r'uppercase|upper.case|capital'
            yield 'x.islower()',lambda x,*_:x.islower(),r'lowercase|lower.case'
            yield 'x.lower() in "aeiou"',lambda x,*_:x.lower() in 'aeiou',r'vowel'
            yield 'x.lower() not in "aeiou"',lambda x,*_:x.lower() not in 'aeiou',r'consonant|without.*vowel'
            if self.arity==2 and self.s.supports(1,str):
                yield 'x.startswith(b)',lambda x,b:x.startswith(b),r'prefix|starts?'
                yield 'x.endswith(b)',lambda x,b:x.endswith(b),r'suffix|ends?'
                yield 'b in x',lambda x,b:b in x,r'contain|substring'
        if domain <= {str,tuple,list}:
            yield 'x==x[::-1]',lambda x,*_:x==x[::-1],r'palindrom'
            yield 'len(x)%2==0',lambda x,*_:len(x)%2==0,r'even'
            yield 'len(x)%2==1',lambda x,*_:len(x)%2==1,r'odd'
            if self.arity==2 and self.s.supports(1,int):
                yield 'len(x)>=b',lambda x,b:len(x)>=b,r'at least|length|size'
        if len(domain)>1:
            for t in [int,str,float]:
                yield f'type(x) is {t.__name__}',lambda x,*_,kind=t:type(x) is kind,t.__name__
        if self.arity==2:
            if self.s.supports(1,str,list,tuple):
                yield 'x in b',lambda x,b:x in b,r'in both|shared|common|intersection'
                yield 'x not in b',lambda x,b:x not in b,r'not in|except|remove|exclude|difference'
            yield 'x == b',lambda x,b:x==b,r'equal|match|occur'
            yield 'x != b',lambda x,b:x!=b,r'except|different|remove'

    def finish(self,w,domain):
        """Try operations whose output types unify with a goal."""
        def emit(spelling,func,cue='',weight=2.3):
            return self.make(w,spelling,lambda v,*_:func(v),cue,weight=weight,terminal=True)
        if self.types & {float,int}:
            emit('len(@)',len,r'length|number of|count|how many|size')
            emit('len(set(@))',lambda a:len(set(a)),r'distinct|different|unique')
            if domain <= {int,float,bool}:
                emit('sum(@)',sum,r'sum|add|total')
                emit('math.prod(@)',math.prod,r'product|multiply')
                emit('statistics.mean(@)',statistics.mean,r'average|mean')
                emit('statistics.median(@)',statistics.median,r'median|middle')
                emit('max(@)-min(@)',lambda x:max(x)-min(x),r'range|difference|distance')
        if bool in self.types:
            emit('@ == @[::-1]',lambda a:a==a[::-1],r'palindrom|symmetr')
            emit('len(set(@)) == 1',lambda a:len(set(a))==1,r'equal|same')
            emit('len(set(@)) == len(@)',lambda a:len(set(a))==len(a),r'distinct|different|unique')
        if int in self.types and self.score(r'index|position|indices|indexes'):
            for f,cue in [(max,r'max|greatest|biggest|highest|largest|most'), (min,r'min|smallest|lowest|least')]:
                if self.score(cue):
                    emit('@.index('+f.__name__+'(@)) if @ else -1',
                         lambda a,pick=f:a.index(pick(a)) if a else -1,cue)
        if self.types & domain:
            emit('@[0]',operator.itemgetter(0),r'first|start|initial')
            emit('@[-1]',operator.itemgetter(-1),r'last|end|final')
            emit('min(@, default=None)',lambda a:min(a,default=None),r'min|least|smallest|lowest')
            emit('max(@, default=None)',lambda a:max(a,default=None),r'max|greatest|largest|highest')
            emit('statistics.mode(@)',statistics.mode,r'frequent|common|mode')
            for i,cue in [(1,r'second|next'),(-2,r'second|penultimate')]:
                if self.score(cue):
                    for default in [None,-1]:
                        emit(f'@[{i}] if len(@)>1 else {default}',
                             lambda x,j=i,d=default:x[j] if len(x)>1 else d,cue)
        if tuple in self.types:
            emit('tuple(@)',tuple,r'tuple|pair')
        if str in self.types and domain <= {str,int}:
            convert = domain != {str}
            for sep in ('',' ',',',', ','-','_'):
                if sep and not any(isinstance(y,str) and sep in y for y in self.goal):
                    continue
                expr = 'map(str, @)' if convert else '@'
                emit(f'{sep!r}.join({expr})',lambda a,d=sep:d.join(map(str,a)),
                     r'join|concatenat|separat|space|words?')
            if self.arity==2 and self.s.supports(1,str):
                self.make(w,'b.join(map(str, @))',lambda a,b:b.join(map(str,a)),r'separat|join|delimiter',terminal=True)
        if dict in self.types:
            emit('dict(collections.Counter(@))',lambda a:dict(collections.Counter(a)),r'frequen|histogram|occur|count')
            emit('dict(@)',dict,r'key|pair|dictionary')

    @staticmethod
    def structural():
        # Order and structural changes can be followed by arbitrary transforms.
        for code,f,cue in [
            ('sorted(@)',sorted,r'sort|ascending|increasing|order|alphabet'),
            ('sorted(@, reverse=True)',lambda a:sorted(a,reverse=True),r'decreas|descending|largest first'),
            ('list(dict.fromkeys(@))',lambda a:list(dict.fromkeys(a)),r'distinct|unique|duplicate|different'),
            ('@[::-1]',lambda a:a[::-1],r'reverse|backward'),
            ('@[::2]',lambda a:a[::2],r'even.*(?:position|indice|index)|every other'),
            ('@[1::2]',lambda a:a[1::2],r'odd.*(?:position|indice|index)'),
            ('[x for x in @ if @.count(x)==1]',lambda a:[x for x in a if a.count(x)==1],r'once|unique|non.repeating'),
            ('[x for x in @ if @.count(x)>1]',lambda a:[x for x in a if a.count(x)>1],r'repeat|duplicate|more than once')]:
            yield code,f,cue

    def extents(self):
        cardinal = {'one':1, 'two':2, 'three':3, 'four':4, 'five':5, 'six':6,
                    'seven':7, 'eight':8, 'nine':9, 'ten':10}
        for match in re.finditer(r'\b(first|last|top|bottom) (\d{1,2}|'+ '|'.join(cardinal)+r')\b',self.s.text):
            count = cardinal.get(match[2]) or int(match[2])
            if not 1<=count<=99:
                continue
            yield match[0],match[1] in ('last','bottom'),count

    def expand(self,w,domain):
        # All prefixes of the same type and depth class share a grammar.
        restricted = w.depth>=2 or len(self.cases)<2
        key = frozenset(domain),restricted
        if key not in self.recipes:
            def enabled(rows):
                return tuple(r for r in rows if not restricted or self.score(r[2]))
            self.recipes[key] = (enabled(self.structural()),enabled(self.predicates(domain)),
                                 enabled(self.atomics(domain)))
        structural,predicates,atomics = self.recipes[key]
        def emit(code,f,cue='',cost=0.):
            return self.make(w,code,lambda a,*_:f(a),cue,cost)
        for code,f,cue in structural:
            if ('.count' not in code or max(map(len,w.observed))<=128):
                yield emit(code,f,cue)
        if domain <= {list,tuple}:
            yield emit('[y for x in @ for y in x]',lambda a:[y for x in a for y in x],r'flatten|nested|matrix')
            yield emit('[list(x) for x in zip(*@)]',lambda a:[list(x) for x in zip(*a)],r'column|transpose|matrix')
        if self.counts is None:
            self.counts = tuple(self.extents())
        for text,last,count in self.counts:
            if last:
                yield emit(f'@[-{count}:]',lambda v,n=count:v[-n:],text)
            else:
                yield emit(f'@[:{count}]',lambda v,n=count:v[:n],text)
        if self.arity==2 and self.s.supports(1,int):
            yield self.make(w,'@[:b]',lambda a,b:a[:b],r'first|top|smallest|prefix')
            yield self.make(w,'@[-b:]',lambda a,b:a[-b:],r'last|largest|suffix')
        for code,test,cue in predicates:
            yield self.make(w,'[x for x in @ if '+code+']',
                            lambda a,*xs,f=test:[x for x in a if f(x,*xs)],cue)
            if self.types & {list,int} and self.score('index|position|indices|indexes'):
                yield self.make(w,'[i for i,x in enumerate(@) if '+code+']',
                                lambda a,*xs,f=test:[i for i,x in enumerate(a) if f(x,*xs)],cue)
            if bool in self.types:
                for fn,quantifier in [(any,r'any|exist|some|at least|one'),(all,r'all|every|each')]:
                    self.make(w,fn.__name__+'('+code+' for x in @)',
                              lambda a,*xs,f=test,q=fn:q(f(x,*xs) for x in a),
                              cue, cost=-self.score(quantifier)*1.5,terminal=True)
        for code,f,cue in atomics:
            # A compound key can compare or order the *original* elements,
            # without losing them when a projection is many-to-one.
            if self.score(r'order|sort|highest|lowest|smallest|largest|longest|shortest|maximum|minimum|most|least|greatest|closest|farthest') and self.score(cue):
                for kind,criterion in [(min,r'min|least|smallest|lowest|shortest|closest'),(max,r'max|greatest|largest|biggest|highest|longest|most|farthest')]:
                    if self.score(criterion):
                        sel = kind.__name__+'(@, key=lambda x: '+code+', default=None)'
                        def select(a,key=f,pick=kind):
                            return pick(a,key=key,default=None)
                        emit(sel,select,cue,-self.score(criterion))
                        if self.score('index|indices|position'):
                            emit('@.index('+sel+')',lambda a,pick=select:a.index(pick(a)),cue,-2)
                if self.score('order|sort') and not w.code.startswith('sorted('):
                    for desc in (False,True):
                        suffix=', reverse=True' if desc else ''
                        if self.score(r'tie|same|equal|secondary|then|alphabetic'):
                            for order,tie in [('x',lambda x:x),('-x',operator.neg)]:
                                yield emit('sorted(@, key=lambda x: ('+code+', '+order+')'+suffix+')',
                                           lambda a,key=f,extra=tie,d=desc:sorted(a,key=lambda x:(key(x),extra(x)),reverse=d),
                                           cue,.1)
                        yield emit('sorted(@, key=lambda x: '+code+suffix+')',
                                   lambda a,key=f,d=desc:sorted(a,key=key,reverse=d),
                                   cue,-1.8)
            yield emit('['+code+' for x in @]',lambda a,key=f:[key(x) for x in a],cue)

    def search(self):
        if sum(len(repr(a)) for a in self.cases)>7500:
            return
        seen = set()
        frontier = {}
        admit(frontier,seen,self.seeds(),self.stats)
        for depth in range(5):
            if not frontier:
                break
            beam = sorted(frontier.items(),key=lambda kv:kv[1].priority,reverse=True)[:32]
            seen.update(key for key,_ in beam)
            frontier = {}
            # Reconsider the reserve against the best verified program so far.
            # A tuple component or a verbal answer needs its own score bound.
            width = self.s.review.beam if self.s.review and self.s.review.beam else 4
            self.stats.reserved += max(0,len(beam)-width)
            for rank,(_,w) in enumerate(beam):
                if self.limit<=0:
                    break
                if rank>=width:
                    if self.simple and not promising(w,5-depth,self.best_verified):
                        self.stats.bound_pruned += 1
                        continue
                    self.stats.reopened += 1
                domain = {type(x) for v in w.observed for x in v}
                if not domain:
                    continue
                if depth==4 and self.types=={list} and list not in domain:
                    self.stats.type_conflict += 1
                    continue
                self.finish(w,domain)
                if depth<4:
                    admit(frontier,seen,self.expand(w,domain),self.stats)
        if self.parts and self.parts.keys()==self.other.keys():
            components=tuple(self.other[j] for j in range(len(self.parts)))
            form=type(self.goal[0])
            l,r=('(',')') if form is tuple else ('[',']')
            code=l+', '.join(x.code for x in components)+r
            fn=lambda *xs:form(p.fn(*xs) for p in components)
            outputs=tuple(fn(*x) for x in self.cases)
            if equal(outputs,self.goal):
                self.record(Witness(code,fn,outputs,sum(p.reward for p in components),
                                    frozenset(),sum(p.depth for p in components)))
