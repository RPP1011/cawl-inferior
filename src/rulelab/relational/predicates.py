"""Induce small typed predicates from contrasting numeric observations."""
from itertools import combinations
from math import comb

from rulelab.composition import arguments, literal
from rulelab.flow.expression import Expr, Flow
from rulelab.relational.algebra import FLAG, NUMBER, Operation
from rulelab.relational.induction import Hypothesis, induce


def combine(op,terms):
    return terms[0] if len(terms)==1 else Expr(op,(Expr('flags',tuple(terms)),))


def predicate(examples,checks):
    """Search conjunctions of one- or two-test clauses. A check can veto but never choose."""
    rows = [x for x,_ in examples]
    if not rows or not 1<=len(rows[0])<=8 or len(rows)>64:
        raise ValueError('Missing or excessive predicate observations.')
    inputs = (NUMBER,)*len(rows[0])
    if any(len(x)!=len(inputs) or any(type(v) is not int for v in x) or type(y) is not bool
           for x,y in (*examples,*checks)):
        raise ValueError('Expected integer observations and Boolean labels.')
    yes = {i for i,(_,y) in enumerate(examples) if y}
    no = set(range(len(rows)))-yes
    if not yes or not no:
        raise ValueError('Need positive and negative demonstrations.')

    # Thresholds only at observed splits. Evaluate atoms with Flow, then use
    # row sets to prune partial expressions before constructing full trees.
    atoms = []
    for arg,column in zip(arguments(inputs),zip(*rows)):
        for cut in sorted(set(column))[:-1]:
            for op in ('<=','>'):
                test = Expr(op,(arg,literal(cut)))
                atoms.append((test,{i for i,x in enumerate(rows) if test.evaluate(x)}))
    if len(atoms)>128:
        raise ValueError('Too many candidate thresholds.')
    clauses = []
    for width in (1,2):
        for group in combinations(atoms,width):
            tests,hits = zip(*group)
            valid = set.union(*hits)
            if yes<=valid and no-valid and not (width==2 and any(yes<=h for h in hits)):
                clauses.append((combine('any',tests),no-valid,width))

    # Keep distinct expressions even if they agree on every training row.
    # RuleLab rejects tied shortest explanations rather than using check labels.
    options = {}
    best = float('inf')
    for size in range(1,4):
        if size>best:
            break
        if comb(len(clauses),size)>100000:
            raise ValueError('Predicate search exceeds budget.')
        for group in combinations(clauses,size):
            tests,rejected,widths = zip(*group)
            cost = sum(widths)
            if cost>best or set.union(*rejected)!=no:
                continue
            if cost<best:
                best = cost
                options.clear()
            flow = Flow(combine('all',tests),inputs)
            op = Operation(('record',),FLAG,lambda x,f=flow:f.run(*x),'')
            options[flow.root.describe()] = Hypothesis(op,cost,flow)
            if len(options)>256:
                raise ValueError('Too many consistent predicates.')
    status,key,_ = induce(examples,checks,options=options)
    if status!='verified':
        raise ValueError('Predicate induction '+status+'.')
    return options[key].definition
