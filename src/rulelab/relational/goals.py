"""Obligations on a relation, independent of example results or source syntax."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations
import re

from rulelab.flow.binder import vocabulary, whole_check
from rulelab.flow.expression import Expr

from rulelab.relational.algebra import FLAG, NUMBER, SERIES, Step, Type, element, seq
from rulelab.relational.constructions import AXES, Comparison, learned
from rulelab.relational.domains import Grouping, LAYOUTS
from rulelab.relational.grammar import tokens


@dataclass(frozen=True)
class Goal:
    domain: Grouping | None
    predicate: str
    action: str
    evidence: tuple
    unresolved: tuple
    bindings: tuple = ()
    comparison: Comparison | None = None
    condition: Expr | None = None
    choices: tuple = ()

    def trace(self):
        return [b.describe() for b in self.bindings]

    def describe(self):
        if self.comparison:
            return dict(action=self.action,steps=' / '.join(self.comparison.labels),
                        phrases=' / '.join(self.evidence)[:512],
                        unresolved=', '.join(self.unresolved))
        group = self.choices[0] if self.choices else self.domain
        extent = group.extent if group else None
        operand = self.condition.children[0] if self.condition else None
        return dict(source=group.column+1 if group else 0,
                    layout=self.domain.layout if self.domain else 'unknown',
                    width=group.width if group else 0,
                    binding='length hypothesis on input '+str(extent+1) if extent is not None else '',
                    predicate=self.predicate, action=self.action,
                    **({'projection':operand.op} if operand and operand.op!='item' else {}),
                    phrases=' / '.join(self.evidence)[:512],
                    unresolved=', '.join((*self.unresolved,'layout') if self.choices else self.unresolved))


@lru_cache(maxsize=12)
def infer_layout(axis, invariant):
    """Compare candidate generators to equivalence classes on fresh symbols.

    Require one representative per class and full coverage. If the operator
    never identifies different arrangements, it supplies no positional cue.
    """
    compatible = set(LAYOUTS)
    for width in (2,3):
        symbols = 'abcde'[:width+2]
        rows = list(permutations(symbols,width))
        def normalize(row):
            return tuple(axis.run(list(row)))
        if len({normalize(row) for row in rows})==len(rows):
            return None
        key = normalize if invariant else tuple
        expected = {key(row) for row in rows}
        for layout in tuple(compatible):
            actual = Grouping(layout,width).run((symbols,))
            if len(actual)!=len(expected) or {key(row) for row in actual}!=expected:
                compatible.remove(layout)
    return next(iter(compatible)) if len(compatible)==1 else None


def read_goal(text, inputs, result, grammar=None, *, constructions=None, params=()):
    """Keep a quantified group's width even if its layout is not specified."""
    grammar = grammar or vocabulary()
    text = text.casefold()
    offsets = list(re.finditer(r'[^\W_]+',text))[:160]
    words = tuple(m[0] for m in offsets)
    bindings = (constructions or learned()).bind(words)
    phrases = tuple(' '.join(words[b.start:b.stop]) for b in bindings)
    consumed = {i for b in bindings for i in range(b.start,b.stop)}
    words = tuple('' if i in consumed else w for i,w in enumerate(words))
    unresolved = []
    if any(len({b.invariant for b in bindings if b.axis==axis})>1 for axis in AXES):
        unresolved.append('conflicting comparison instructions')
    features = [(word,grammar.group_words[word]) for word in words if word in grammar.group_words]
    widths = {v for _,(k,v) in features if k=='width'}
    layouts = {v for _,(k,v) in features if k=='layout'}
    if not bindings and not widths:
        return None
    readings = [r for r in grammar.read(words) if r.name!='integer']
    if len(words)==160:
        unresolved.append('truncated instruction')
    names = {r.name for r in readings}
    # A group noun can describe an existing record. Require an instruction
    # to quantify groups before inferring a missing positional relationship.
    count = any(r.name=='size' and 'sum' in grammar.lexicon[tokens(r.phrase)] for r in readings)
    quantified = (result==NUMBER and count) or (result==FLAG and names & {'any','all'})
    if not layouts and not bindings and not quantified:
        return None
    covered = set().union(*(r.positions for r in readings))
    if any(w in ('not','never','except','without') and i not in covered for i,w in enumerate(words)):
        unresolved.append('unbound negation')
    if bindings and not widths and len(inputs)==2 and result==FLAG:
        if {r.name for r in readings}!={'agree'}:
            unresolved.append('need a whole-sequence equality goal')
        steps = tuple(axis for axis in AXES if any(b.axis==axis and b.invariant for b in bindings))
        for t in inputs:
            if t.kind!='sequence' or any(b.axis.infer(t) is None for b in bindings):
                unresolved.append('incompatible comparison inputs')
                break
        return Goal(None,'','compare',phrases,tuple(unresolved),bindings,Comparison(steps))
    if not widths:
        return None
    for b in bindings:
        layout = infer_layout(b.axis,b.invariant)
        if layout:
            layouts.add(layout)
        else:
            unresolved.append('unknown grouping effect')
    domain,choices = None,()
    columns = [i for i,t in enumerate(inputs) if t.kind in SERIES]
    scalars = [i for i,t in enumerate(inputs) if t==NUMBER]
    head = next(i for i,w in enumerate(words) if grammar.group_words.get(w,('',))[0]=='width')
    # The count word also names a reduction over flags. Keep it out of the
    # item clause, where a second occurrence of sum can be a real operand.
    outer = {'any','all'}
    clause = [r for r in readings if r.name not in outer and
              not (r.name in ('sum','size') and 'sum' in grammar.lexicon[tokens(r.phrase)]
                   and grammar.domains['sum',r.phrase]=={seq(FLAG)})]
    condition = None
    if len(widths)!=1 or len(layouts)>1:
        unresolved.append('ambiguous grouping')
    elif len(columns)!=1 or len(scalars)>1 or len(inputs)!=1+len(scalars):
        unresolved.append('ambiguous input roles')
    else:
        width,column = next(iter(widths)),columns[0]
        scalar = scalars[0] if scalars else None
        if clause:
            row = Expr('item',declared=Type('record',(element(inputs[column]),)*width))
            roles = tuple(params[i] for i in (column,scalar) if i is not None and i<len(params))
            try:
                end = len(words)
                while end and (not words[end-1] or words[end-1] in grammar.group_words):
                    end -= 1
                condition = whole_check(words,offsets,text,clause,end,row,roles,
                                        grammar,scalar=scalar)
            except ValueError:
                pass
            if condition and any(n.op=='argument' for n in condition.walk()):
                scalar = None
        if layouts:
            domain = Grouping(next(iter(layouts)),width,column,scalar)
        elif not bindings:
            choices = tuple(Grouping(layout,width,column,scalar) for layout in LAYOUTS)
    predicate = condition.op if condition else ''
    if not predicate and (clause or set(words) & {'where','whose','satisfying','with','having'}
                          or 'that' in words[head+1:]):
        unresolved.append('unknown predicate')
    action = ''
    if count and result.accepts(NUMBER):
        action = 'count'
    elif predicate and result.accepts(FLAG) and len(names & outer)==1:
        action = next(iter(names & outer))
    elif result.kind=='sequence' and not count and 'any' not in names:
        action = 'select'
    else:
        unresolved.append('unknown action')
    phrases = tuple(dict.fromkeys([w for w,_ in features]+[r.phrase for r in readings]+list(phrases)))
    return Goal(domain,predicate,action,phrases,tuple(unresolved),bindings,
                condition=condition,choices=choices)


def violations(program, path, types, grammar, goal):
    """Test data dependence and the demonstrated domain of count-like sums."""
    # Only the branch built over the bound domain can discharge the goal.
    reasons = [*goal.unresolved,'group domain'] if goal else []
    if program.source=='stack' and program.steps==(Step('size'),):
        reasons.append('fixed argument count')
    for reading,step,before in zip(path,program.steps,types):
        if reading.name=='sum' and grammar.domains[reading.name,reading.phrase]=={seq(FLAG)}:
            domain = element(before) if step.mode!='whole' else before
            if element(domain)!=FLAG:
                reasons.append('requires flags')
    return tuple(dict.fromkeys(reasons))
