"""The lexical model measures a pair. Flow makes the judgment from those measurements."""
import re
from rulelab.composition import literal
from rulelab.language.derivation import Inputs, op, every, some


def decision(a,b,m,relation):
    from concepts.relations import measure, excluded, words, OMIT, stem, sig
    evidence = measure(a,b,m)
    inputs = Inputs()
    read = inputs.observe
    balance = read('balance',evidence['balance'])
    reverse = read('reverse',evidence['reverse'])
    swapped = read('switched',evidence['switched'])
    passive = read('passive_change',evidence['passive_change'])
    negative = read('negation',bool(evidence['negation']))
    def at_least(x,n):
        return op('>=',x,read('threshold',n))
    zero,one,two = map(literal,range(3))
    if relation=='entailment':
        cov = read('coverage',evidence['coverage'])
        incompatible = read('excluded',excluded(a,b))
        conflict = some(every(at_least(cov,.65),at_least(balance,.55)),at_least(balance,.71))
        reordered = some(swapped,every(at_least(reverse,1.2),op('not',passive)))
        aligned = some(every(passive,at_least(cov,.62),op('>',balance,read('threshold',.6))),
                       at_least(cov,.84),every(at_least(cov,.75),at_least(balance,.765)))
        root = op('if',incompatible,one,
                  op('if',negative,op('if',conflict,two,one),
                     op('if',reordered,one,op('if',aligned,zero,one))))
    elif relation=='equivalence':
        anchors = {stem(t) for t in re.findall(r'\b(?:[A-Z][\w]+|\d+)\b',a) if t.lower() not in OMIT}
        x,y = ([w for w in sig(s) if w in anchors] for s in (a,b))
        diff = op('+',reverse,op('if',swapped,one,zero))
        discount = every(passive,read('by','by' in words(a+' '+b)))
        diff = op('*',diff,op('if',discount,read('passive weight',.55),one))
        changed = read('anchor order',x!=y and len(set(x)&set(y))>=2 and set(x)==set(y))
        reassign = every(changed,op('>',diff,read('threshold',.12)))
        diff = op('+',diff,op('if',reassign,read('order weight',.35),zero))
        replaced = read('anchor replacement',len(x)>=2 and bool(set(x)-set(y)) and bool(set(y)-set(x)))
        risk = op('+',op('+',diff,op('if',replaced,read('replacement weight',.46),zero)),
                  op('if',negative,two,zero))
        score = op('-',balance,op('*',read('risk weight',.30),risk))
        root = op('record',op('if',at_least(score,.765),one,zero),score,risk)
    else:
        raise ValueError('Unsupported comparison.')
    return inputs.finish(root,'label'),evidence


def compare(world,a,b,m,relation):
    program,evidence = decision(a,b,m,relation)
    result,proof = program.execute(world)
    if relation=='equivalence':
        result,score,risk = result
        evidence.update(score=round(score,5),risk=risk)
    return dict(source='semantic',answer=result,evidence=evidence,derivation=proof)
