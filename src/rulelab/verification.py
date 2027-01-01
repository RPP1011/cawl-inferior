"""Check consequences of a binding. Only labeled observations can eliminate a reading."""
import math


def equal(x, y):
    if type(x) in (int, float) and type(y) in (int, float):
        return math.isclose(x, y, rel_tol=1e-7, abs_tol=1e-7)
    if type(x) != type(y):
        return False
    if type(x) in (list, tuple):
        return len(x) == len(y) and all(equal(a, b) for a, b in zip(x, y))
    return x == y


UNLABELED = object()


def assess(evaluate,cases,*,variable='',branch=None,history=None,prune=False):
    checks,predictions = [],[]
    for i,(args,expected) in enumerate(cases):
        states = [] if history is not None else None
        try:
            value = evaluate(*args) if states is None else evaluate(*args,history=states)
            check = '?' if expected is UNLABELED else '1' if equal(value,expected) else '0'
            if variable:
                predictions.append(repr(value)[:160])
        except (ArithmeticError,ValueError,IndexError,TypeError,KeyError,AttributeError,StopIteration,RecursionError):
            # A partial operation or a budget limit supplies no counterexample.
            check = '?' if variable else '0'
            if variable:
                predictions.append('?')
        if states:
            history.extend(dict(case=i,**row) for row in states[:64-len(history)])
        checks.append(check)
        if prune and not variable and check=='0':
            break
    evidence = dict(checks=''.join(checks),matched=checks.count('1'))
    if not variable:
        return evidence
    if branch.missing:
        status = 'incomplete'
    elif '0' in checks:
        status = 'contradicted'
    elif not checks or '?' in checks:
        status = 'unresolved'
    else:
        status = 'supported'
    return dict(evidence,variable=variable,binding=branch.binding,status=status,
                predictions=' | '.join(predictions)[:512])
