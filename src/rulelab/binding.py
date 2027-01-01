"""Shared typed readings for execution and synthesis. No example values enter here."""
from dataclasses import dataclass
from flow import binder
from flow.expression import Flow
from relations.algebra import Type
from relations.goals import Goal, read_goal
from relations.grammar import Grammar, tokens, trained
from relations.search import Candidate, candidates
from world_construction import encode


def grammar_for(notebook, *, grouping=False):
    # Stream predicates such as "integer" may be type nouns in grouping questions.
    base = trained() if grouping else binder.vocabulary()
    return base.for_session(notebook)


@dataclass(frozen=True)
class Interpretation:
    intent: str
    inputs: tuple
    target: Type
    grammar: Grammar
    requirements: Goal | None
    flow: Flow | None
    taught: tuple
    encoding: dict
    variable: str = ''
    branches: tuple = ()

    def describe(self):
        route = 'relation' if self.requirements else 'flow' if self.flow or self.variable else 'search'
        return dict(route=route, inputs=list(map(str,self.inputs)), target=str(self.target),
                    **({'variable':self.variable,'choices':[c.binding for c in self.branches]}
                       if self.variable else {}),
                    taught=list(self.taught),
                    expression=self.flow.root.describe()[:512] if self.flow else None)

    def alternatives(self):
        if self.variable:
            return self.branches
        plans = candidates(self.intent,self.inputs,self.target,self.grammar,
                           requirements=self.requirements,audit=True)
        if not self.taught or self.requirements:
            return plans
        # A shorter path cannot silently discard an explicit session lesson.
        return [p for p in plans if set(self.taught).issubset(p.evidence)]


def bind(notebook,intent,inputs,target,*,params=(),constructions=None,allow_flow=True):
    """Read domain constraints first. They apply even when no Flow can be built."""
    goal = read_goal(intent,inputs,target,grammar_for(notebook,grouping=True),
                     constructions=constructions)
    grammar = grammar_for(notebook)
    encoding = encode(intent,params,inputs,target,goal)
    flow = None
    variable,branches = '',()
    if goal and goal.choices:
        variable = 'layout'
        branches = tuple(candidates(intent,inputs,target,grammar,requirements=goal,audit=True))
    elif not goal and allow_flow:
        try:
            flows = binder.compile_flows(intent,inputs,target,params,grammar=grammar,audit=encoding)
        except binder.OrderLimit:
            variable = 'order'
            encoding['route'] = 'order limit'
        else:
            if len(flows)==1:
                flow, = flows
            elif flows:
                variable = 'order'
                encoding['route'] = 'competing flows'
                branches = tuple(Candidate(f,1.,tuple(c.phrase for c in f.readings if c.phrase),
                                           (*inputs,f.root.type),binding=f.root.describe()[:512])
                                 for f in flows)
    taught = ()
    if grammar.taught:
        readings = flow.readings if flow else grammar.read(tokens(intent)[:160])
        taught = tuple(dict.fromkeys(r.phrase for r in readings
                                     if tuple(r.phrase.split()) in grammar.taught))
    return Interpretation(intent,tuple(inputs),target,grammar,goal,flow,taught,encoding,variable,branches)
