"""Obligations on a relation, independent of example results or source syntax."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations

from relations.algebra import FLAG, NUMBER, OPS, ROWS, SERIES, Step, element, seq
from relations.constructions import AXES, Comparison, learned
from relations.domains import Grouping, LAYOUTS
from relations.grammar import tokens, trained


@dataclass(frozen=True)
class Goal:
    domain: Grouping | None
    predicate: str
    action: str
    evidence: tuple
    unresolved: tuple
    bindings: tuple = ()
    comparison: Comparison | None = None
    projection: str = ''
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
        return dict(source=group.column+1 if group else 0,
                    layout=self.domain.layout if self.domain else 'unknown',
                    width=group.width if group else 0,
                    binding='length hypothesis on input '+str(extent+1) if extent is not None else '',
                    predicate=self.predicate, action=self.action,
                    **({'projection':self.projection} if self.projection else {}),
                    phrases=' / '.join(self.evidence)[:512],
                    unresolved=', '.join((*self.unresolved,'layout') if self.choices else self.unresolved))

    def steps(self):
        """Lower the same obligations used to reject incomplete candidate paths."""
        steps = (Step(self.projection,'map'),) if self.projection else ()
        if self.predicate:
            mode = 'keep' if self.action=='select' else 'map'
            steps += (Step(self.predicate,mode),)
        if self.action and self.action!='select':
            op = self.action
            if op=='count':
                op = 'sum' if self.predicate else 'size'
            steps += (Step(op),)
        return steps

    def missing(self, program):
        """Reject plans that compute the answer over a different population."""
        reasons = list(self.unresolved)
        if program.source != self.domain and program.source not in self.choices:
            reasons.append('group domain')
        steps = program.steps
        expected = self.steps()
        if self.projection and steps[:1]!=expected[:1]:
            reasons.append('projection '+self.projection)
        n = 1+bool(self.projection)
        if self.predicate and steps[:n]!=expected[:n]:
            reasons.append('predicate '+self.predicate)
        if self.action and (steps!=expected or program.by_key or program.prepare):
            reasons.append('action '+self.action)
        return tuple(reasons)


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


def read_goal(text, inputs, result, grammar=None, *, constructions=None):
    """Keep a quantified group's width even if its layout is not specified."""
    grammar = grammar or trained()
    words = tokens(text)[:160]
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
    readings = list(grammar.read(words))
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
    domain = None
    choices = ()
    columns = [i for i,t in enumerate(inputs) if t.kind in SERIES]
    extents = [i for i,t in enumerate(inputs) if t==NUMBER]
    if len(widths)!=1 or len(layouts)>1:
        unresolved.append('ambiguous grouping')
    elif len(columns)!=1 or len(extents)>1 or len(inputs)!=1+len(extents):
        unresolved.append('ambiguous input roles')
    else:
        roles = next(iter(widths)),columns[0],extents[0] if extents else None
        if layouts:
            domain = Grouping(next(iter(layouts)),*roles)
        elif not bindings:
            choices = tuple(Grouping(layout,*roles) for layout in LAYOUTS)
    # A row may itself satisfy a predicate, or a numeric reduction of it
    # may be the predicate's operand. Count words also denote a sum over
    # flags. That sense cannot introduce a numeric reduction of the row.
    reductions = {r.name for r in readings if r.name in OPS and OPS[r.name].inputs==ROWS
                  and OPS[r.name].infer(seq(NUMBER))==NUMBER
                  and grammar.domains[r.name,r.phrase]!={seq(FLAG)}}
    tests = {name for name in names if name in OPS and OPS[name].infer(NUMBER)==FLAG}
    projection = ''
    predicates = names & {'agree','distinct'}
    if reductions and tests:
        if len(reductions)==1:
            projection, = reductions
        else:
            unresolved.append('ambiguous group projection')
        predicates |= tests
    if len(predicates)>1:
        unresolved.append('conflicting predicates')
    predicate = next(iter(predicates)) if len(predicates)==1 else ''
    head = next(i for i,w in enumerate(words) if grammar.group_words.get(w,('',))[0]=='width')
    if not predicate and (set(words) & {'where','whose','satisfying','with','having'}
                          or 'that' in words[head+1:]):
        unresolved.append('unknown predicate')
    if 'unique' in names and 'distinct' not in names:
        unresolved.append('unbound deduplication')
    if names - {'size','sum','any','all','agree','distinct','unique',projection,predicate}:
        unresolved.append('unsupported operation')
    if reductions - {projection}:
        unresolved.append('unsupported aggregation')
    action = ''
    if 'size' in names and result.accepts(NUMBER):
        action = 'count'
    elif predicate and result.accepts(FLAG) and len(names & {'any','all'})==1:
        action = next(iter(names & {'any','all'}))
    elif result.kind=='sequence' and not names & {'size','sum','any'}:
        action = 'select'
        if projection:
            unresolved.append('cannot select original rows after projection')
    else:
        unresolved.append('unknown action')
    phrases = tuple(dict.fromkeys([w for w,_ in features]+[r.phrase for r in readings]+list(phrases)))
    return Goal(domain,predicate,action,phrases,tuple(unresolved),bindings,
                projection=projection,choices=choices)


def violations(program, path, types, grammar, goal):
    """Test data dependence and the demonstrated domain of count-like sums."""
    reasons = list(goal.missing(program)) if goal else []
    if program.source=='stack' and program.steps==(Step('size'),):
        reasons.append('fixed argument count')
    for reading,step,before in zip(path,program.steps,types):
        if reading.name=='sum' and grammar.domains[reading.name,reading.phrase]=={seq(FLAG)}:
            domain = element(before) if step.mode!='whole' else before
            if element(domain)!=FLAG:
                reasons.append('requires flags')
    return tuple(dict.fromkeys(reasons))
