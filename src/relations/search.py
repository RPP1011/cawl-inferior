"""Plan over types and learned phrases. No target values reach this module."""
from dataclasses import dataclass, replace

from relations.algebra import (OPS, ROWS, FLAG, NUMBER, UNKNOWN, Program, Step,
                              Type, element, seq, source_type)
from relations.grammar import tokens
from flow.binder import vocabulary
from rulelab.composition import apply, arguments, chains
from flow.expression import Binding, Expr, Flow
from relations.goals import read_goal, violations


@dataclass(frozen=True)
class Candidate:
    program: Flow
    support: float
    evidence: tuple
    types: tuple
    missing: tuple = ()
    binding: str = ''

    def describe(self):
        return dict(steps=' / '.join(self.program.labels),support=self.support,
                    **({'binding':self.binding} if self.binding else {}),
                    phrases=list(self.evidence),types=list(map(str,self.types)),
                    missing=list(self.missing))


def sources(inputs,path):
    if len(inputs)==1:
        yield 'input',inputs[0],path,''
        return
    aligned = source_type('align',inputs)
    if aligned:
        yield 'align',aligned,path,''
        # Lift a sequence transformation over columns before aligning rows.
        if len(path)>1:
            op = path[0].name
            columns = tuple(OPS[op].infer(t) for t in inputs)
            if all(t and t.kind=='sequence' for t in columns):
                yield 'align',source_type('align',columns),path[1:],op
    yield 'stack',source_type('stack',inputs),path,''


_UNREAD = object()


def group_candidates(requirements,inputs,target):
    """Vary only the unbound domain. Keep the same predicate tree in every branch."""
    args = arguments(inputs)
    test,action = requirements.condition,requirements.action
    for group in requirements.choices or (requirements.domain,):
        if not group:
            continue
        source = group.bind(args)
        note = Binding(str(group),group.layout,' '.join(requirements.evidence))
        x = replace(source,binding=note)
        if test:
            x = apply(x,test,'keep')
        if action and action!='select':
            op = 'size' if action=='count' else action
            x = apply(x,op,binding=Binding('reduce '+op,op,action))
        if target.accepts(x.type):
            flow = Flow(x,tuple(inputs))
            yield Candidate(flow,1.,requirements.evidence,tuple(n.type for n in x.walk() if n.binding),
                            requirements.unresolved,group.layout if requirements.choices else '')


def candidates(text,inputs,goal,grammar=None,limit=48,*,audit=False,requirements=_UNREAD,constructions=None):
    """Only type information and request language are available before verification."""
    grammar = grammar or vocabulary()
    if not inputs or len(inputs)>16:
        return []
    # A caller that has already checked the domain can explicitly pass None.
    if requirements is _UNREAD:
        requirements = read_goal(text,inputs,goal,grammar,constructions=constructions)
    if requirements and requirements.comparison:
        if requirements.unresolved and not audit:
            return []
        return [Candidate(requirements.comparison.bind(inputs),1.,requirements.evidence,
                          (*inputs,FLAG),requirements.unresolved)]
    found = {}
    if requirements:
        plans = list(group_candidates(requirements,inputs,goal))
        if not audit or requirements.choices:
            return [p for p in plans if audit or not p.missing] if len(plans)<=limit else []
        found.update((p.program,p) for p in plans)
    bindings = requirements.bindings if requirements else ()
    consumed = {i for b in bindings for i in range(b.start,b.stop)}
    for path,value in grammar.paths(text,consumed=consumed,operators=OPS):
        evidence = tuple(r.phrase for r in path)
        for source,t,tail,prepare in sources(inputs,path):
            for steps,types,by_key in chains(t,tail,goal):
                program = Program(source,steps,prepare,by_key)
                # Prefer fewer implicit operations for the same lexical coverage.
                cost = .05*sum(s.mode!='whole' for s in steps) + .1*bool(prepare)
                if source=='stack' and source_type('align',inputs):
                    cost += .1
                # Use demonstration domains to disambiguate overloaded words.
                for reading,step,before in zip(tail,steps,types):
                    domain = element(before) if step.mode!='whole' else before
                    seen = grammar.domains[reading.name,reading.phrase]
                    # A homogeneous row can carry the same evidence as a list
                    # of observations, regardless of how it was constructed.
                    if any(t.accepts(domain) or (t.kind=='sequence' and domain.kind=='record'
                           and all(element(t).accepts(v) for v in domain.fields)) for t in seen):
                        cost -= .15
                missing = violations(program,tail,types,grammar,requirements)
                support = round(value-cost,4)
                if program not in found or found[program].support < support:
                    found[program] = Candidate(program.bind(inputs),support,evidence,types,missing)
    if not requirements and len(inputs)>1 and goal.kind=='record':
        fields = [r for r in grammar.read(tokens(text)) if r.name in ('first','second','third','last')]
        if len(fields)==len(goal.fields) and len(fields)>1:
            record = Type('record',tuple(inputs))
            selected = tuple(OPS[r.name].infer(record) for r in fields)
            if all(selected) and goal.accepts(Type('record',selected)):
                source = Expr('record',tuple(Expr('argument',declared=t,value=i) for i,t in enumerate(inputs)))
                program = Flow(Expr('record',tuple(Expr(r.name,(source,)) for r in fields)),
                               tuple(inputs),('project fields',*(r.name for r in fields)))
                found[program] = Candidate(program,len(fields),tuple(r.phrase for r in fields),
                                            (record,Type('record',selected)))
    ordered = sorted((c for c in found.values() if audit or not c.missing),
                     key=lambda p:(bool(p.missing),-p.support))
    # Never declare a unique winner by splitting an equal-score group.
    if len(ordered)>limit:
        cutoff = ordered[limit]
        return [p for p in ordered[:limit]
                if bool(p.missing)!=bool(cutoff.missing) or p.support>cutoff.support]
    return ordered
