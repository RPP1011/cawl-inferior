"""Check consequences of a binding. Only labeled observations can eliminate a reading."""
from rulelab.discovery.support import equal


UNLABELED = object()


def assess(evaluate,cases,*,variable='',branch=None):
    checks,predictions = [],[]
    for args,expected in cases:
        try:
            value = evaluate(*args)
            check = '?' if expected is UNLABELED else '1' if equal(value,expected) else '0'
            if variable:
                predictions.append(repr(value)[:160])
        except (ArithmeticError,ValueError,IndexError,TypeError,KeyError):
            # A partial operation or a budget limit supplies no counterexample.
            check = '?' if variable else '0'
            if variable:
                predictions.append('?')
        checks.append(check)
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
