"""Sequence reductions."""
from __future__ import annotations
import statistics
from rulelab.composition import apply, compose, item, literal, pipeline
from rulelab.discovery.support import Op
from rulelab.flow.expression import Expr
from rulelab.relational.domains import Grouping


def distinct(a):
    return Expr('==',(apply(a,'size'),compose(a,('unique','size'))))


def by_size(a,op):
    return Expr('if',(apply(apply(a,'size'),'positive'),apply(a,'size','by '+op),Expr('missing')))


def first_unique(a):
    test = Expr('==',(Expr('count',(a,item(a))),literal(1)))
    return apply(apply(a,test,'keep'),'first_or_missing')


def neighbors(a,op):
    rows = Grouping('windows',2).bind((a,))
    x,y = apply(item(rows),'first'),apply(item(rows),'second')
    if op=='-':
        return apply(rows,Expr(op,(y,x)),'map')
    return pipeline(rows,transform=Expr(op,(x,y)),finish='all')


def unary(problem):
    offer = problem.offer
    if not problem.supports(0,list,tuple,str,dict):
        return
    for operation,cue in (
            ('size', r'\b(?:length|size|number of (?:elements|items|characters)|count elements)\b'),
            ('sum', r'\bsum\b|total'),
            ('product', r'product|multiply'),
            ('low', r'smallest|minimum|\bmin\b|least'),
            ('high', r'largest|maximum|\bmax\b|biggest|greatest'),
            ('ascending', r'ascending|sort(?:ed)?\b'),
            ('descending', r'descending|decreasing'),
            ('mean', r'\b(?:arithmetic )?mean\b|average'),
            ('unique', r'dedup|without duplicates|remove duplicates|unique elements'),
            ('running_sum', r'prefix sum|running sum|cumulative sum'),
            ('running_high', r'(?:rolling|running|cumulative|prefix) max|largest so far|maximum so far'),
            ('reverse', r'reverse'),
            ('first', r'first (?:element|character|item)'),
            ('last', r'last (?:element|character|item)'),
            ('groups', r'frequenc|occurrences|histogram'),
            ('flatten', r'flatten|concatenate lists'),
            ('join', r'concatenat|join'),
        ):
        problem.operation(operation,cue)
    problem.build(r'median', lambda a:apply(a,'median'))
    problem.build(r'number of (?:distinct|unique|different)|count (?:distinct|unique|different)', lambda a:compose(a,('unique','size')))
    problem.build(r'all (?:distinct|different|unique)|no duplicates', distinct)
    problem.build(r'contains? duplicates|has duplicates|repeated element', lambda a:apply(distinct(a),'not'))
    problem.build(r'sorted (?:unique|distinct)|unique sorted', lambda a:compose(a,('unique','ascending')))
    problem.build(r'palindrom', lambda a:Expr('==',(a,apply(a,'reverse'))))
    problem.build(r'without the first|remove (?:the )?first', lambda a:Expr('after',(a,literal(1))))
    problem.build(r'without the last|remove (?:the )?last', lambda a:Expr('before',(a,literal(-1))))
    problem.build(r'range|largest difference|difference between (?:the )?max', lambda a:Expr('-',(apply(a,'high'),apply(a,'low'))))
    problem.build(r'sum and (?:the )?product|sum.{0,30}multiply', lambda a:Expr('record',(apply(a,'sum'),apply(a,'product'))))
    problem.build(r'min.*max|smallest.*largest', lambda a:Expr('record',(apply(a,'low'),apply(a,'high'))))
    problem.build(r'second smallest', lambda a:compose(a,('unique','ascending','second')))
    problem.build(r'second largest', lambda a:compose(a,('unique','descending','second')))
    problem.build(r'first (?:non.repeating|unique)', first_unique)
    problem.build(r'longest', lambda a:by_size(a,'high'))
    problem.build(r'shortest', lambda a:by_size(a,'low'))
    problem.build(r'is sorted|non.decreasing|ascending order|increasing order', lambda a:neighbors(a,'<='))
    problem.build(r'strictly increasing', lambda a:neighbors(a,'<'))
    problem.build(r'non.increasing|decreasing order', lambda a:neighbors(a,'>='))
    problem.build(r'monoton', lambda a:Expr('any',(Expr('flags',(neighbors(a,'<='),neighbors(a,'>='))),)))
    problem.build(r'consecutive differences|adjacent differences', lambda a:neighbors(a,'-'))
    problem.build(r'join.*space|space.separated', lambda a:Expr('join_by',(a,literal(' '))))
    problem.build(r'comma.separated', lambda a:Expr('join_by',(a,literal(', '))))
    problem.build(r'negative balance|balance.*negative|below zero|running sum.*negative', lambda a:pipeline(apply(a,'running_sum'),predicate='negative',finish='any'))
    problem.build(r'mean absolute deviation|average absolute deviation', lambda a:pipeline(apply(a,'mean','center'),transform='abs',finish='mean'))
    for op in (
        Op('statistics.mode(a)', statistics.mode, r'\bmode\b|most frequent|most common'),
        Op('a[::2]', lambda a: a[::2], r'even (?:positions|indices|indexes)|every other'),
        Op('a[1::2]', lambda a: a[1::2], r'odd (?:positions|indices|indexes)'),
        Op('all(a)', all, r'all (?:true|truthy)'),
        Op('any(a)', any, r'any (?:true|truthy)'),
        Op('[list(row) for row in zip(*a)]', lambda a: [list(row) for row in zip(*a)], r'transpose'),
    ):
        offer(op.cue, op.code, op.fn)
