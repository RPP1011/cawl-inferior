"""Obligations on a relation, independent of example results or source syntax."""
from dataclasses import dataclass

from relation_algebra import FLAG, NUMBER, SERIES, Step, element, seq
from relation_domains import Grouping
from relation_grammar import tokens, trained


@dataclass(frozen=True)
class Goal:
    domain: Grouping | None
    predicate: str
    action: str
    evidence: tuple
    unresolved: tuple

    def describe(self):
        group = self.domain
        extent = group.extent if group else None
        return dict(source=group.column+1 if group else 0,
                    layout=group.layout if group else 'unknown',
                    width=group.width if group else 0,
                    binding='length hypothesis on input '+str(extent+1) if extent is not None else '',
                    predicate=self.predicate, action=self.action,
                    phrases=' / '.join(self.evidence)[:512],
                    unresolved=', '.join(self.unresolved))

    def missing(self, program):
        """Reject plans that compute the answer over a different population."""
        reasons = list(self.unresolved)
        if self.domain is None or program.source != self.domain:
            reasons.append('group domain')
        steps = program.steps
        expected = ()
        if self.predicate:
            mode = 'keep' if self.action=='select' else 'map'
            expected = (Step(self.predicate,mode),)
            if steps[:1]!=expected:
                reasons.append('predicate '+self.predicate)
        if self.action and self.action!='select':
            reduce = self.action
            if reduce=='count':
                reduce = 'sum' if self.predicate else 'size'
            expected += (Step(reduce),)
        if self.action and (steps!=expected or program.by_key or program.prepare):
            reasons.append('action '+self.action)
        return tuple(reasons)


def read_goal(text, inputs, result, grammar=None):
    """Bind explicit layout + arity. Bare nouns like 'pair' have other roles."""
    grammar = grammar or trained()
    words = tokens(text)[:160]
    features = [(word,grammar.group_words[word]) for word in words if word in grammar.group_words]
    widths = {v for _,(k,v) in features if k=='width'}
    layouts = {v for _,(k,v) in features if k=='layout'}
    if not widths or not layouts:
        return None
    unresolved = []
    domain = None
    columns = [i for i,t in enumerate(inputs) if t.kind in SERIES]
    extents = [i for i,t in enumerate(inputs) if t==NUMBER]
    if len(widths)!=1 or len(layouts)!=1:
        unresolved.append('ambiguous grouping')
    elif len(columns)!=1 or len(extents)>1 or len(inputs)!=1+len(extents):
        unresolved.append('ambiguous input roles')
    else:
        domain = Grouping(next(iter(layouts)),next(iter(widths)),columns[0],
                          extents[0] if extents else None)
    readings = list(grammar.read(words))
    names = {r.name for r in readings}
    predicates = names & {'agree','distinct'}
    if len(predicates)>1:
        unresolved.append('conflicting predicates')
    predicate = next(iter(predicates)) if len(predicates)==1 else ''
    covered = set().union(*(r.positions for r in readings))
    if any(w in ('not','except','without') and i not in covered for i,w in enumerate(words)):
        unresolved.append('unbound negation')
    if not predicate and set(words) & {'where','whose','satisfying','with','having'}:
        unresolved.append('unknown predicate')
    if 'unique' in names and 'distinct' not in names:
        unresolved.append('unbound deduplication')
    if names - {'size','sum','any','all','agree','distinct','unique'}:
        unresolved.append('unsupported operation')
    if any(r.name=='sum' and grammar.domains[r.name,r.phrase]!={seq(FLAG)}
           for r in readings):
        unresolved.append('unsupported aggregation')
    action = ''
    if 'size' in names and result.accepts(NUMBER):
        action = 'count'
    elif predicate and result.accepts(FLAG) and len(names & {'any','all'})==1:
        action = next(iter(names & {'any','all'}))
    elif result.kind=='sequence' and not names & {'size','sum','any'}:
        action = 'select'
    else:
        unresolved.append('unknown action')
    phrases = tuple(dict.fromkeys([w for w,_ in features]+[r.phrase for r in readings]))
    return Goal(domain,predicate,action,phrases,tuple(unresolved))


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
