"""Compare aligned token changes using observable lexical properties."""
import re
import unicodedata

from rulelab.composition import item, literal
from rulelab.language.derivation import Inputs, every, op, some


def substitutions(a,b):
    pairs = op('align',a,b)
    pair = item(pairs)
    changed = op('not',op('==',op('first',pair),op('last',pair)))
    return op('size',op('filter',pairs,changed))


def lexical_edit(original,choices):
    """A wordplay proxy. Only a unique single-word, sense-changing edit qualifies.
    Dictionary evidence can support lexical contrast but cannot establish humor.
    """
    from reason import senses
    inputs = Inputs()
    def words(text):
        return re.findall(r"[\w'-]+",text.casefold())
    base = words(original)
    source = inputs.observe('source tokens',base)
    def evidence(w):
        rows = senses(w)
        categories = sorted({r[1] for r in rows})
        roots = sorted({r[0] for r in rows})
        return (inputs.observe('parts of speech: '+w,categories or ['unattested']),
                inputs.observe('lemmas: '+w,roots or ['unattested']))
    valid = []
    for choice in choices:
        terms = words(choice)
        candidate = inputs.observe('edited tokens',terms)
        differences = [(a,b) for a,b in zip(base,terms) if a!=b]
        checks = [op('==',op('size',source),op('size',candidate)),
                  op('==',substitutions(source,candidate),literal(1))]
        if len(differences)==1 and len(base)==len(terms):
            left,right = map(evidence,differences[0])
            def overlap(xs,ys):
                return op('any',op('map',xs,op('contains',ys,item(xs))))
            checks.extend([op('not',op('contains',left[0],literal('unattested'))),
                           overlap(left[0],right[0]),op('not',overlap(left[1],right[1]))])
        valid.append(every(*checks))
    return inputs.finish(op('flags',*valid),'unique')


def alignment(source,target,choices):
    """Check digit preservation and nearby spelling changes in anchored names."""
    inputs = Inputs()
    def names(text):
        # Treat accents as orthographic variants. Shared names anchor the comparison.
        plain = ''.join(c for c in unicodedata.normalize('NFKD',text) if not unicodedata.combining(c))
        return {w for w in re.findall(r'\b[A-Z][A-Za-z]{3,}\b',plain)}
    def numbers(text):
        return re.findall(r'\b\d+(?:\.\d+)?\b',text.replace(',','.'))
    a,b = map(names,(source,target))
    shared = sorted(a&b)
    candidates = [(x,y) for x in sorted(a-b) for y in sorted(b-a) if len(x)==len(y)]
    if len(candidates)>40:
        raise ValueError('Too many possible alignments.')
    x,y = numbers(source),numbers(target)
    numeric = op('not',op('==',inputs.observe('source numbers',x or ['']),
                          inputs.observe('target numbers',y or [''])))
    changes = []
    for left,right in candidates:
        diff = substitutions(inputs.observe('source name',left),inputs.observe('target name',right))
        changes.append(op('==',diff,literal(1)))
    if shared and changes:
        anchor = inputs.observe('common names',shared)
        changed = every(op('>',op('size',anchor),literal(0)),some(*changes))
    else:
        changed = op('>',literal(0),literal(0))
    flags = []
    for choice in choices:
        label = inputs.observe('attribute',choice.casefold())
        def denotes(*terms):
            return some(*(op('==',label,literal(t)) for t in terms))
        flags.append(some(every(numeric,denotes('numbers','numerical values','quantities')),
                          every(changed,denotes('names','proper names','named entities'))))
    return inputs.finish(op('flags',*flags),'unique')
