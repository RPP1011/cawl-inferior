"""Inputs, observations and the current best expression for one query."""
from __future__ import annotations
import re
from rulelab.construction import Construction
from rulelab.composition import apply, arguments, primitive, signature
from rulelab.flow.expression import Expr, Flow
from rulelab.proposal import Proposal
from rulelab.relational.algebra import NUMBER, TEXT, FLAG, UNKNOWN, Type, seq
from rulelab.discovery.support import fallback_type, rx
from rulelab.python import name_words, render, slots


class Problem:
    """Rank exact witnesses by natural language support and expression length."""
    def __init__(self, parsed):
        self.name, self.params, self.header, self.types, self.text, self.cases, self.out_type = parsed
        self.name_words = name_words(self.name)
        self.n = len(self.params)
        self.values = [xs for xs, _ in self.cases]
        self.target = [y for _, y in self.cases]
        self.best = None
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


        annotations = {str:TEXT, int:NUMBER, float:NUMBER, bool:FLAG, list:seq(),
                       tuple:Type('record'), dict:Type('mapping')}
        self.inputs = signature(self.values) or tuple(
            annotations.get(fallback_type(t),UNKNOWN) for t in self.types)
        self.args = arguments(self.inputs)

    @property
    def best_program(self):
        return self.best.program if self.best else None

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

    def operation(self,op,cue):
        """Use the ordinary composer for an operation on the input or a column."""
        try:
            if self.n == 1:
                root = self.args[0]
                for step in (op if isinstance(op,tuple) else (op,)):
                    root = apply(root,step)
            else:
                root = Expr(op,self.args)
        except ValueError:
            return
        self.propose(Flow(root,self.inputs,op if isinstance(op,tuple) else (op,)),[(cue,5)])

    def offer(self, pattern, expr, fn, weight=5, body=False):
        self.leaf(expr,fn,[(pattern,weight)],body=body)

    def leaf(self,expr,fn,cues,weight=0,body=False):
        """Supply a local operation. A fixed rule cannot return a solution."""
        label = expr.splitlines()[0][:96]
        root = primitive(label,self.args,slots(expr,self.n),fn,statements=body)
        self.propose(Flow(root,self.inputs,(label,)),cues,weight)

    def propose(self,flow,cues=(),weight=0):
        relevance = weight + sum(v * self.score(k) for k, v in cues)
        if not self.target and relevance < 3:
            return
        expr = flow.python('abcd')
        body = flow.root.primitive and flow.root.primitive.statements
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
        if self.best and self.target and priority <= self.best.support:
            if self.review is None or not self.review.explore():
                return
        plan = Proposal(flow,priority)
        if self.cases and plan.verify(self.cases,prune=True)['matched']!=len(self.cases):
            return
        if self.review and self.cases:
            self.review.record(flow,priority,'expression')
        if self.best is None or priority > self.best.support:
            self.best = plan
        return True

    def render(self,body):
        return render(self,body)
