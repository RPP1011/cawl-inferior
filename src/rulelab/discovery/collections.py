"""Sequence reductions."""
from __future__ import annotations
import itertools
import statistics
from rulelab.discovery.support import checked_product, Op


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
    for op in (
        Op('statistics.median(a)', statistics.median, r'median'),
        Op('statistics.mode(a)', statistics.mode, r'\bmode\b|most frequent|most common'),
        Op('len(set(a))', lambda a: len(set(a)), r'number of (?:distinct|unique|different)|count (?:distinct|unique|different)'),
        Op('len(a) == len(set(a))', lambda a: len(a) == len(set(a)), r'all (?:distinct|different|unique)|no duplicates'),
        Op('len(a) != len(set(a))', lambda a: len(a) != len(set(a)), r'contains? duplicates|has duplicates|repeated element'),
        Op('sorted(set(a))', lambda a: sorted(set(a)), r'sorted (?:unique|distinct)|unique sorted'),
        Op('a == a[::-1]', lambda a: a == a[::-1], r'palindrom'),
        Op('a[1:]', lambda a: a[1:], r'without the first|remove (?:the )?first'),
        Op('a[:-1]', lambda a: a[:-1], r'without the last|remove (?:the )?last'),
        Op('a[::2]', lambda a: a[::2], r'even (?:positions|indices|indexes)|every other'),
        Op('a[1::2]', lambda a: a[1::2], r'odd (?:positions|indices|indexes)'),
        Op('all(a)', all, r'all (?:true|truthy)'),
        Op('any(a)', any, r'any (?:true|truthy)'),
        Op('max(a) - min(a)', lambda a: max(a) - min(a), r'range|largest difference|difference between (?:the )?max'),
        Op('(sum(a), math.prod(a))', lambda a: (sum(a), checked_product(a)), r'sum and (?:the )?product|sum.{0,30}multiply'),
        Op('(min(a), max(a))', lambda a: (min(a), max(a)), r'min.*max|smallest.*largest'),
        Op('sorted(set(a))[1]', lambda a: sorted(set(a))[1], r'second smallest'),
        Op('sorted(set(a))[-2]', lambda a: sorted(set(a))[-2], r'second largest'),
        Op('next((x for x in a if a.count(x) == 1), None)', lambda a: next((x for x in a if a.count(x) == 1), None), r'first (?:non.repeating|unique)'),
        Op('max(a, key=len) if a else None', lambda a: max(a, key=len) if a else None, r'longest'),
        Op('min(a, key=len) if a else None', lambda a: min(a, key=len) if a else None, r'shortest'),
        Op('all(x <= y for x, y in zip(a, a[1:]))', lambda a: all(x <= y for x, y in zip(a, a[1:])), r'is sorted|non.decreasing|ascending order|increasing order'),
        Op('all(x < y for x, y in zip(a, a[1:]))', lambda a: all(x < y for x, y in zip(a, a[1:])), r'strictly increasing'),
        Op('all(x >= y for x, y in zip(a, a[1:]))', lambda a: all(x >= y for x, y in zip(a, a[1:])), r'non.increasing|decreasing order'),
        Op('all(x <= y for x, y in zip(a, a[1:])) or all(x >= y for x, y in zip(a, a[1:]))', lambda a: all(x <= y for x,y in zip(a,a[1:])) or all(x >= y for x,y in zip(a,a[1:])), r'monoton'),
        Op('[y - x for x, y in zip(a, a[1:])]', lambda a: [y - x for x, y in zip(a, a[1:])], r'consecutive differences|adjacent differences'),
        Op('[list(row) for row in zip(*a)]', lambda a: [list(row) for row in zip(*a)], r'transpose'),
        Op("' '.join(a)", ' '.join, r'join.*space|space.separated'),
        Op("', '.join(a)", ', '.join, r'comma.separated'),
        Op('any(x < 0 for x in itertools.accumulate(a))', lambda a: any(x < 0 for x in itertools.accumulate(a)), r'negative balance|balance.*negative|below zero|running sum.*negative'),
        Op('sum(abs(x - statistics.mean(a)) for x in a) / len(a)', lambda a: statistics.mean(abs(x-statistics.mean(a)) for x in a), r'mean absolute deviation|average absolute deviation'),
    ):
        offer(op.cue, op.code, op.fn)
