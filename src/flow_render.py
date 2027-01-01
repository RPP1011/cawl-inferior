"""Render the same numeric flow with fixed identifiers and validated constants."""
from relation_flow import BOUNDS


TESTS = dict(negative='x < 0',positive='x > 0',even='x % 2 === 0',
             odd='x % 2 !== 0',integer='Number.isSafeInteger(x)',
             digits='String(Math.abs(x)).length')
SCANS = dict(running_sum='prev + x',running_product='prev * x',
             running_high='Math.max(prev, x)',running_low='Math.min(prev, x)')
MAPS = dict(abs='Math.abs(x)',square='x * x',cube='x * x * x')
REDUCE = dict(collect='values',size='values.length',sum='values.reduce(add, 0)',
              product='values.reduce((a, b) => safe(a * b), 1)',
              high='Math.max(...values)',low='Math.min(...values)',
              mean='values.reduce(add, 0) / values.length',
              any='values.some(Boolean)',all='values.every(Boolean)')


def constant(n):
    if type(n) is not int or not 0<=n<=9999:
        raise ValueError('Expected a bounded integer constant.')
    return str(n)


def render(flow,language):
    dynamic = any((c.role=='scope' or c.bound) and c.limit is None for c in flow.clauses)
    if language=='python':
        expr = flow.python('ab')
        imports = ''.join(f'    import {m}\n' for m in ('math','statistics','operator','itertools')
                          if m+'.' in expr)
        return 'def apply('+('a, b' if dynamic else 'a')+'):\n'+imports+'    return '+expr
    if language!='javascript':
        raise ValueError('Unknown output language.')
    if any(c.program for c in flow.clauses):
        raise ValueError('No JavaScript rendering for a derived numeric program.')
    lines = ['function apply('+('xs, n' if dynamic else 'xs')+') {',
             '  function safe(x) {',
             '    if (!Number.isSafeInteger(x)) throw new RangeError("Expected a safe integer");',
             '    return x;',
             '  }',
             '  if (!Array.isArray(xs) || xs.length > 2048) throw new RangeError("Expected a bounded array");',
             '  let values = Array.from(xs, safe);']
    for c in flow.clauses[:-1]:
        if c.role=='scope':
            n = constant(c.limit) if c.limit is not None else 'n'
            if c.limit is None:
                lines.append('  if (safe(n) < 0) throw new RangeError("Negative limit");')
            slice_expr = (f'values.slice(0, {n})' if c.op=='first'
                          else f'{n} ? values.slice(-{n}) : []')
            lines.append(f'  values = {slice_expr};')
        elif c.role=='state':
            lines += ['  let prev;', '  values = values.map((x, i) => {',
                      f'    prev = i ? safe({SCANS[c.op]}) : x;',
                      '    return prev;', '  });']
    tests = []
    for c in flow.clauses[:-1]:
        if c.role=='test':
            term = 'x' if c.op=='identity' else TESTS[c.op]
            if c.bound:
                op = BOUNDS[c.bound][0]
                term += ' '+('===' if op=='==' else op)+' '+('n' if c.limit is None else constant(c.limit))
            tests.append(('!' if c.negate else '')+'('+term+')')
    op = flow.clauses[-1].op
    if tests:
        method = 'map' if op in ('any','all') else 'filter'
        lines.append(f'  values = values.{method}(x => '+ ' && '.join(tests)+');')
    elif op in ('any','all'):
        lines.append('  values = values.map(() => true);')
    for c in flow.clauses[:-1]:
        if c.role=='map':
            lines.append(f'  values = values.map(x => safe({MAPS[c.op]}));')
    if op in ('mean','high','low'):
        lines.append('  if (!values.length) throw new RangeError("Empty reduction");')
    if op=='product':
        lines.append('  if (values.length > 128) throw new RangeError("Product too long");')
    if op in ('mean','sum'):
        lines.append('  const add = (a, b) => safe(a + b);')
    return '\n'.join(lines+['  return '+REDUCE[op]+';', '}'])
