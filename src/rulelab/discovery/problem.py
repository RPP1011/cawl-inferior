"""Inputs, observations and the current best expression for one query."""
from __future__ import annotations
import re
from rulelab.construction import Construction
from rulelab.discovery.support import equal, fallback_type, rx
from rulelab.python import name_words, render


class Problem:
    """Rank exact witnesses by natural language support and expression length."""
    def __init__(self, parsed):
        self.name, self.params, self.header, self.types, self.text, self.cases, self.out_type = parsed
        self.name_words = name_words(self.name)
        self.n = len(self.params)
        self.values = [xs for xs, _ in self.cases]
        self.target = [y for _, y in self.cases]
        self.best = self.best_program = None
        self.review = None
        self.construction = Construction()
        self.paths = {}
        self.relevance = {}
        if not self.values:
            for i, p in enumerate(self.params):
                if fallback_type(self.types[i]):
                    continue
                if p in ('s','text','string','word','sentence','txt','phrase') or (i == 0 and re.search(r'\b(?:input|given|a) string\b', self.text)):
                    self.types[i] = 'str'
                elif p in ('xs','lst','nums','arr','seq','items','numbers','words','strings','l') or (i == 0 and re.search(r'\b(?:input|given|a|the) (?:list|array)\b', self.text)):
                    self.types[i] = 'list'
                elif p in ('num','n','k','m','number','integer'):
                    self.types[i] = 'int'
            if not self.out_type:
                if re.search(r'\b(?:is |are |has |whether|returns? true|boolean|check if)', self.text):
                    self.out_type = 'bool'
                elif re.search(r'count|how many|number of |sum of |total of |length of ', self.text):
                    self.out_type = 'int'
                elif re.search(r'(?:list|array) of |(?:list|array)\b.*(?:filter|only)|(?:filter|only|return all).*(?:elements|items|numbers)',self.text):
                    self.out_type = 'list'
                elif self.types[0] == 'str' and self.score(r'\b(?:string|text|characters?)\b'):
                    self.out_type = 'str'


    def score(self, cue):
        if not cue:
            return 0
        if cue not in self.relevance:
            self.relevance[cue] = int(bool(rx(cue).search(self.text))) + 0.35 * int(bool(rx(cue).search(self.name_words)))
        return self.relevance[cue]

    def supports(self, i, *types):
        if self.cases:
            return all(type(xs[i]) in types for xs in self.values)
        inferred = fallback_type(self.types[i])
        return inferred in types or inferred is None

    def propose(self,flow,cues=(),weight=0):
        self.add(flow.python('abcd'),flow.run,cues,weight,program=flow)

    def add(self, expr, fn, cues=(), weight=0, body=False, *, program=None):
        relevance = weight + sum(v * self.score(k) for k, v in cues)
        if not self.target and relevance < 3:
            return
        if not self.target and not body and self.out_type:
            expected = fallback_type(self.out_type)
            actual = None
            if expr.startswith(('[','list(','sorted(')):
                actual = list
            elif expr.startswith(("''.join(", "' '.join(", 'str(', 'a.upper(', 'a.lower(', 'a.strip(')):
                actual = str
            elif expr.startswith(('all(', 'any(')) or re.search(r'^\\w+ (?:==|!=|>|<|>=|<=) ', expr):
                actual = bool
            elif expr.startswith(('sum(', 'len(', 'int(')):
                actual = int
            if expected is not None and actual is not None and actual != expected and {expected,actual} != {int,float}:
                return
        if len(self.target) == 1 and relevance < 1:
            return
        complexity = len(expr) * 0.009 + expr.count('\n') * .035
        priority = relevance - complexity
        if self.best and self.best[0] and priority <= self.best[1]:
            if self.review is None or not self.review.explore():
                return
        try:
            exact = bool(self.target) and all(equal(fn(*args), out) for args, out in self.cases)
        except (ArithmeticError, ValueError, IndexError, TypeError, KeyError, AttributeError, StopIteration, RecursionError):
            exact = False
        if self.target and not exact:
            return
        score = exact, priority
        if self.review and exact:
            self.review.record(expr if body else 'return '+expr,fn,priority,'expression')
        if self.best is None or score > self.best[:2]:
            self.best = exact, priority, expr if body else 'return ' + expr
            self.best_program = program

    def offer(self, pattern, expr, fn, weight=5, body=False):
        self.add(expr, fn, [(pattern, weight)], body=body)

    def render(self,body):
        return render(self,body)
