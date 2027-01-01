"""Read Python requests as inert data and render a selected program."""
from __future__ import annotations
import ast
import builtins
import operator
import re
import textwrap
from functools import lru_cache
from io import StringIO
import tokenize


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


def name_words(name):
    return re.sub('([a-z])([A-Z])', r'\1 \2', name).replace('_', ' ').lower()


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
    desc = re.split(r'>>>|\b(?:for example|examples?|e\.g\.)\s*:?\s*\n|(?<!\w)(?:assert\s+)?' + re.escape(node.name) + r'\s*\(', doc, maxsplit=1, flags=re.I)[0]
    name = name_words(node.name)
    cues = (name + ' ' + desc).lower().replace('_', ' ')
    types = [ast.unparse(a.annotation).lower() if a.annotation else '' for a in args]
    return node.name, params, header, types, cues, cases, (sig[3] or '').strip().lower()


@lru_cache(maxsize=512)
def slots(spelling,arity):
    """Bind local names in internal templates. Quoted strings stay data."""
    names = 'abcd'[:arity]
    lines = spelling.replace('@','@@').splitlines(keepends=True)
    tokens = tokenize.generate_tokens(StringIO(''.join(lines)).readline)
    for token in reversed(list(tokens)):
        if token.type==tokenize.NAME and token.string in names and len(token.string)==1:
            row,col = token.start
            line = lines[row-1]
            lines[row-1] = line[:col]+'@'+str(names.index(token.string))+line[col+1:]
    return ''.join(lines)


def render(problem, body):
    return function(problem.name,problem.params,problem.header,body)


def function(name,params,header,body):
    aliases = list('abcdefghijklmnop'[:len(params)])
    imports = []
    for mod in ('statistics', 'math', 'collections', 'itertools', 're', 'operator', 'functools'):
        if re.search(r'\b' + mod + r'\.', body):
            imports.append('import ' + mod)
    defline = f'def {name}({", ".join(header)}):'
    steps = []
    if aliases != list(params):
        steps.append(', '.join(aliases) + ' = ' + ', '.join(params))
    steps.extend(imports)
    shadowed = sorted(x for x in params if hasattr(builtins, x) and re.search(r'\b' + x + r'\b', body))
    if shadowed:
        steps.append('from builtins import ' + ', '.join(shadowed))
    steps.append(body)
    src = defline + '\n' + textwrap.indent('\n'.join(steps), '    ')
    ast.parse(src)
    return src
