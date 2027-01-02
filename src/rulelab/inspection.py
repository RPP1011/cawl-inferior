"""Request-local observations and interventions at learned decision sites.

Inspection never supplies an answer. Replays remove one learned operation while
keeping the training set, precedence and all other programs fixed.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy
from dataclasses import dataclass, field

from rulelab.rewrite import mark


current = ContextVar('rulelab_inspection',default=None)


@dataclass
class Audit:
    without: str | None
    record: bool
    catalog: list = field(default_factory=list)
    examples: list = field(default_factory=list)
    applications: list = field(default_factory=list)
    overflow: bool = False

    def observe(self,rule,pattern,expression,lessons,inputs,output,*,priority=None,**details):
        if not self.record:
            return
        if len(self.applications)>=512:
            self.overflow = True
            return
        if not any(row['rule']==rule for row in self.catalog):
            evidence = [dict(rule=rule,**row) for row in lessons]
            self.examples.extend(evidence)
            self.catalog.append(dict(rule=rule,family=rule.partition('.')[0],pattern=pattern,
                                     expression=expression,priority=priority,
                                     support=sum(r['split']=='examples' for r in evidence)))
        decision = ('accepted' if output else 'rejected') if type(output) is bool else 'applied'
        self.applications.append(dict(rule=rule,input=inputs,output=output,decision=decision,**details))


@contextmanager
def inspect_rules(without=None,*,record=True):
    audit = Audit(without,record)
    token = current.set(audit)
    try:
        yield audit
    finally:
        current.reset(token)


def rule_id(family,pattern):
    return '.'.join([family,*(str(t).replace(' ','_') for t in pattern)])


def demonstrations(grammar,pattern):
    """Distinguish direct ballots from longer examples using this operation."""
    for source,words,target in grammar.lessons:
        trace = []
        grammar.predict(words,trace=trace)
        if any(step['pattern']==pattern for step in trace):
            # A silent article reduces as an empty tuple, but was not a
            # lexical argument when Grammar collected its direct ballots.
            direct = len(words)==len(pattern) and all(
                w in grammar.lex if isinstance(t,int) else w==t for w,t in zip(words,pattern))
            yield dict(source=source,split='examples' if direct else 'composition',
                       input=' '.join(words),target=' '.join(target))


def projection(audit,family,grammar,pattern,words,emits,*,key=None):
    slots = ' '.join(mark([t]) if isinstance(t,int) else t for t in pattern)
    audit.observe(key or rule_id(family,pattern),slots,mark(grammar.programs[pattern]),
                  demonstrations(grammar,pattern),' '.join(words),' '.join(emits),
                  priority=grammar.priority[pattern])


def reduce(family,grammar,slots,words,labels=None,trace=None):
    """Use Grammar.reduce's own trace, decoding any positional emissions."""
    audit = current.get()
    if audit is None:
        return grammar.reduce(slots,trace=trace)
    if audit.without and audit.without.startswith(family+'.'):
        grammar = copy(grammar)
        grammar.programs = {k:v for k,v in grammar.programs.items() if rule_id(family,k)!=audit.without}
    if not audit.record:
        return grammar.reduce(slots,trace=trace)
    steps = []
    result = grammar.reduce(slots,trace=steps)
    if trace is not None:
        trace.extend(steps)
    for step in steps:
        emits = step['emits']
        if labels is not None:
            emits = [labels[i] for i in emits]
        projection(audit,family,grammar,step['pattern'],words,emits)
    return result
