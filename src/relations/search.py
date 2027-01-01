"""Plan over types and learned phrases. No target values reach this module."""
from dataclasses import dataclass

from relations.algebra import (OPS, ROWS, FLAG, NUMBER, UNKNOWN, Program, Step,
                              Type, element, seq, source_type)
from relations.grammar import tokens
from flow.binder import vocabulary
from relations.goals import read_goal, violations


@dataclass(frozen=True)
class Projection:
    """A record constructed from ordered references to input fields."""
    names: tuple

    @property
    def labels(self):
        return ('project fields',*self.names)

    def run(self,*args):
        return tuple(OPS[name].apply(args) for name in self.names)

    def python(self, names):
        return '('+', '.join(OPS[key].apply(names) for key in self.names)+')'


@dataclass(frozen=True)
class Candidate:
    program: object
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


def needs(step,goal):
    """Solve the output constraint first, then pass requirements to the prefix."""
    if step.mode=='map':
        if goal.kind not in ('sequence','unknown'):
            return None
        child = needs(Step(step.name),element(goal))
        return None if child is None else ('rows',child)
    if step.mode=='keep':
        return ('rows',('item',element(goal))) if goal.kind in ('sequence','unknown') else None
    op = OPS[step.name]
    if isinstance(op.result,Type) and not goal.accepts(op.result):
        return None
    if step.name in ('high','low'):
        return ('elements',goal)
    if step.name in ('any','all'):
        if not goal.accepts(FLAG):
            return None
        return ('elements',FLAG)
    if step.name in ('sum','mean','product') and not goal.accepts(NUMBER):
        return None
    return ('domain',op.inputs)


def fits(requirement, t):
    if requirement is None:
        return False
    if t==UNKNOWN:
        return True
    role, value = requirement
    if role=='item':
        return value.accepts(t)
    if role=='domain':
        return t.kind in value
    if role=='elements':
        return value.accepts(element(t))
    return t.kind in ROWS and fits(value,element(t))


def sources(inputs,path,requirements=None):
    if requirements and requirements.domain:
        source = requirements.domain
        yield source,source_type(source,inputs),path,''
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


def chains(t,path,goal):
    """Generate only type-compatible prefixes for a requested result."""
    last = path[-1].name
    for mode in ('whole','map','keep'):
        end = Step(last,mode)
        required = needs(end,goal)
        if required is None:
            continue
        frontier = [((),(t,))]
        for reading in path[:-1]:
            expanded = []
            for steps,types in frontier:
                for way in ('whole','map','keep'):
                    step = Step(reading.name,way)
                    output = step.infer(types[-1])
                    if output is not None:
                        expanded.append((steps+(step,),types+(output,)))
            frontier = expanded
        for steps,types in frontier:
            # Counting after a map ignores every mapped value. Counting
            # filtered rows is already represented by summing a flag map.
            if last=='size' and mode=='whole' and steps and steps[-1].mode in ('map','keep'):
                continue
            if last in ('agree','distinct') and steps and steps[-1]==Step('classes',mode):
                continue
            if not fits(required,types[-1]):
                continue
            output = end.infer(types[-1])
            if output is not None and goal.accepts(output):
                yield steps+(end,),types+(output,),False
    # Selecting an original record by a projected key has a different result
    # type from reducing the keys themselves.
    if len(path)<2 or last not in ('low','high','ascending','descending') or t.kind not in ROWS:
        return
    result = element(t) if last in ('low','high') else seq(element(t))
    if not goal.accepts(result):
        return
    steps = tuple(Step(r.name,'map') for r in path[:-1])
    types = [t]
    for step in steps:
        intermediate = step.infer(types[-1])
        if intermediate is None:
            return
        types.append(intermediate)
    yield steps+(Step(last),),(*types,result),True


_UNREAD = object()


def group_candidates(requirements,inputs,target):
    """Bind an open domain without discarding any consuming operation.

    Repeated operations can have different roles, e.g. sum inside the
    predicate and sum over flags. A single occurrence chart cannot express
    that distinction after deduplicating its operation names.
    """
    steps = requirements.steps()
    for source in requirements.choices or (requirements.domain,):
        program = Program(source,steps)
        types = [source_type(source,inputs)]
        for step in steps:
            output = step.infer(types[-1])
            if output is None:
                break
            types.append(output)
        else:
            if target.accepts(types[-1]):
                yield Candidate(program,1.,requirements.evidence,tuple(types),
                                requirements.missing(program),
                                source.layout if requirements.choices else '')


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
        return [Candidate(requirements.comparison,1.,requirements.evidence,
                          (*inputs,FLAG),requirements.unresolved)]
    if requirements and (requirements.choices or (requirements.domain and requirements.projection)):
        plans = [p for p in group_candidates(requirements,inputs,goal) if audit or not p.missing]
        return plans if len(plans)<=limit else []
    bindings = requirements.bindings if requirements else ()
    consumed = {i for b in bindings for i in range(b.start,b.stop)}
    found = {}
    # The requested output may already be the domain itself. In that case a
    # zero-step projection still has to satisfy every declared constraint.
    if requirements and requirements.domain:
        domain = requirements.domain
        rows = source_type(domain,inputs)
        if goal.accepts(rows):
            program = Program(domain,())
            found[program] = Candidate(program,1.,requirements.evidence,(rows,),
                                       requirements.missing(program))
    for path,value in grammar.paths(text,consumed=consumed,operators=OPS):
        evidence = tuple(r.phrase for r in path)
        for source,t,tail,prepare in sources(inputs,path,requirements):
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
                candidate = Candidate(program,round(value-cost,4),evidence,types,missing)
                if program not in found or found[program].support < candidate.support:
                    found[program] = candidate
    if not requirements and len(inputs)>1 and goal.kind=='record':
        fields = [r for r in grammar.read(tokens(text)) if r.name in ('first','second','third','last')]
        if len(fields)==len(goal.fields) and len(fields)>1:
            record = Type('record',tuple(inputs))
            selected = tuple(OPS[r.name].infer(record) for r in fields)
            if all(selected) and goal.accepts(Type('record',selected)):
                program = Projection(tuple(r.name for r in fields))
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
