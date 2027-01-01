"""Render the checked expression with fixed identifiers and validated constants."""
from rulelab.flow.expression import COMPARISONS
from rulelab.relational.algebra import NUMBER, seq

TESTS = dict(negative='x < 0',positive='x > 0',even='x % 2 === 0',
             odd='x % 2 !== 0',integer='Number.isSafeInteger(x)',
             digits='String(Math.abs(x)).length')
SCANS = dict(running_sum='prev + x',running_product='prev * x',
             running_high='Math.max(prev, x)',running_low='Math.min(prev, x)')
MAPS = dict(abs='Math.abs(x)',square='x * x',cube='x * x * x')
REDUCE = dict(size='values.length',sum='values.reduce(add, 0)',
              product='values.reduce((a, b) => safe(a * b), 1)',
              high='Math.max(...values)',low='Math.min(...values)',
              mean='values.reduce(add, 0) / values.length',
              any='values.some(Boolean)',all='values.every(Boolean)')


def javascript(node):
    """Each scan owns its state and each branch reads its own operands."""
    op = node.op
    if node.program:
        raise ValueError('No JavaScript rendering for a derived numeric program.')
    if op=='argument':
        return ('xs','n')[node.value]
    if op=='literal':
        return str(node.value)
    if op=='item':
        return 'x'
    args = [javascript(c) for c in node.children]
    source = args[0]
    if op=='flags':
        return '['+', '.join(args)+']'
    if op in COMPARISONS:
        return '('+source+' '+('===' if op=='==' else op)+' '+args[1]+')'
    if op=='not':
        return '!('+source+')'
    if op=='collect':
        return source
    if op in ('map','filter'):
        return f'{source}.{op}(x => {args[1]})'
    if op in TESTS:
        return TESTS[op] if source=='x' else f'((x) => {TESTS[op]})({source})'
    if op in MAPS:
        return f'((x) => safe({MAPS[op]}))({source})'
    if op in SCANS:
        return ('((values) => { let prev; return values.map((x, i) => '
                f'i ? (prev = safe({SCANS[op]})) : (prev = x)); }})({source})')
    guard = ''
    if op in ('take','tail'):
        n = args[1]
        if n=='n':
            guard = 'if (n < 0) throw new RangeError("Negative limit"); '
        expr = f'values.slice(0, {n})' if op=='take' else f'{n} ? values.slice(-{n}) : []'
    elif op in REDUCE:
        if op in ('mean','high','low'):
            guard = 'if (!values.length) throw new RangeError("Empty reduction"); '
        if op=='product':
            guard = 'if (values.length > 128) throw new RangeError("Product too long"); '
        expr = REDUCE[op]
    else:
        raise ValueError('Unsupported JavaScript operation.')
    return f'((values) => {{ {guard}return {expr}; }})({source})'


def render(flow,language):
    dynamic = len(flow.inputs)==2
    if language=='python':
        names = 'abcdefghijklmnop'[:len(flow.inputs)]
        expr = flow.python(names)
        imports = ''.join(f'    import {m}\n' for m in ('math','statistics','operator','itertools','collections','functools')
                          if m+'.' in expr)
        return 'def apply('+', '.join(names)+'):\n'+imports+'    return '+expr
    if language!='javascript':
        raise ValueError('Unknown output language.')
    if len(flow.inputs)!=1 and flow.inputs[1:]!=(NUMBER,):
        raise ValueError('Unsupported JavaScript signature.')
    if not seq(NUMBER).accepts(flow.inputs[0]):
        raise ValueError('JavaScript rendering requires integer observations.')
    lines = ['function apply('+('xs, n' if dynamic else 'xs')+') {',
             '  function safe(x) {',
             '    if (!Number.isSafeInteger(x)) throw new RangeError("Expected a safe integer");',
             '    return x;',
             '  }',
             '  if (!Array.isArray(xs) || xs.length > 2048) throw new RangeError("Expected a bounded array");',
             '  xs = Array.from(xs, safe);']
    if dynamic:
        lines.append('  safe(n);')
    expr = javascript(flow.root)
    if 'reduce(add,' in expr:
        lines.append('  const add = (a, b) => safe(a + b);')
    return '\n'.join(lines+['  return '+expr+';', '}'])
