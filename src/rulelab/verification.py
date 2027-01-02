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


def table_cases(examples,inputs,target):
    """Validate independent labels against the existing signature after binding."""
    from rulelab.relational.algebra import shape, bounded
    if not isinstance(examples,list) or not 1<=len(examples)<=12 or len(repr(examples))>10000:
        raise ValueError('Provide one to twelve small labeled examples.')
    cases = []
    for row in examples:
        if (not isinstance(row,dict) or set(row)!={'args','expected'}
                or not isinstance(row['args'],list) or len(row['args'])!=len(inputs)):
            raise ValueError('Supply one example column per input field and an expected output.')
        args,y = tuple(row['args']),row['expected']
        if (not bounded(args) or not bounded(y) or not target.accepts(shape(y))
                or y is None or any(not isinstance(x,list) or not t.accepts(shape(x))
                                     for t,x in zip(inputs,args))):
            raise ValueError('Example types must match the observed columns and requested result.')
        cases.append((args,y))
    return cases


def compare(branches,columns,cases,variable):
    """Only a unique supported interpretation may answer a labeled query."""
    from rulelab.discovery.review import table_probe
    rows,active = [],[]
    for i,c in enumerate(branches):
        observation = assess(c.program.run,[(columns,UNLABELED)],variable=variable,branch=c)
        evidence = assess(c.program.run,cases,variable=variable,branch=c) if cases else observation
        row = dict(c.describe(),candidate=i,observed=observation['predictions'],**evidence)
        rows.append(row)
        if row['status'] not in ('incomplete','contradicted'):
            active.append(i)
    response = dict(trace=rows,finalists=active)
    if len(active)==1 and rows[active[0]]['status']=='supported':
        return active[0],response
    if 1<len(active)<=16:
        probe = table_probe(columns,cases,branches,active)
        if probe:
            response['probe'] = probe
    return None,response
