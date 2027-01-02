"""Shared typed readings for execution and synthesis. No example values enter here."""
from dataclasses import dataclass
from rulelab.flow import binder
from rulelab.flow.expression import Flow
from rulelab.relational.algebra import Type
from rulelab.relational.goals import Goal, read_goal
from rulelab.relational.grammar import Grammar, tokens
from rulelab.relational.search import Candidate, candidates
from rulelab.construction import encode


def grammar_for(notebook,inputs=None,lessons=None):
    grammar = binder.vocabulary().for_session(notebook)
    if lessons:
        from rulelab.relational.induction import confirmed
        grammar = confirmed(grammar,lessons,inputs)
    return grammar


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
    meanings: tuple = ()
    trials: tuple = ()

    def needs_examples(self):
        return bool(self.meanings and not self.variable and not self.confirmed
                    and any(m.source=='synonym' and len(m.anchors)<2
                            and not any(a in m.phrase.split() for a in m.anchors)
                            for m in self.meanings[0]))

    @property
    def confirmed(self):
        return bool(self.meanings and all(self.grammar.confirmed.get(m.phrase)==m
                                          for group in self.meanings for m in group))

    def describe(self):
        route = 'relation' if self.requirements else 'flow' if self.flow or self.variable else 'search'
        return dict(route=route, inputs=list(map(str,self.inputs)), target=str(self.target),
                    **({'variable':self.variable,'choices':[c.binding for c in self.branches]}
                       if self.variable else {}),
                    **({'meanings':list(self.trials)} if self.trials else {}),
                    taught=list(self.taught),
                    expression=self.flow.root.describe()[:512] if self.flow else None)

    def alternatives(self):
        if self.variable or self.encoding['route'] in ('missing operand','incomplete arithmetic'):
            return self.branches
        plans = candidates(self.intent,self.inputs,self.target,self.grammar,
                           requirements=self.requirements,audit=True)
        if not self.taught or self.requirements:
            return plans
        # A shorter path cannot silently discard an explicit session lesson.
        return [p for p in plans if set(self.taught).issubset(p.evidence)]


def bind(notebook,intent,inputs,target,*,params=(),constructions=None,allow_flow=True,lessons=None):
    """Read domain constraints first. They apply even when no Flow can be built."""
    grammar = grammar_for(notebook,inputs,lessons)
    goal = read_goal(intent,inputs,target,grammar,constructions=constructions,params=params)
    encoding = encode(intent,params,inputs,target,goal)
    flow = None
    variable,branches = '',()
    meanings,trials = (),()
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
            if len(flows)<=1 and encoding.get('unread') and encoding['route']=='unbound flow':
                from rulelab.relational.lexical import resolve
                candidates_by_sense,trials = resolve(intent,inputs,target,params,grammar)
                if flows:
                    candidates_by_sense = [r for r in candidates_by_sense
                                           if r[0].root.describe()==flows[0].root.describe()]
                if candidates_by_sense:
                    flows,meanings,audits = zip(*candidates_by_sense)
                    encoding.update(audits[0])
                    if len(flows)>1:
                        readings = encoding['readings']
                        for other in audits[1:]:
                            for row in other['readings']:
                                if row not in readings:
                                    readings.append(row)
                        readings.sort(key=lambda row:row['start'])
            if len(flows)==1:
                flow, = flows
            elif flows:
                variable = 'meaning' if len(set(meanings))>1 else 'order'
                encoding['route'] = 'competing flows'
                branches = tuple(Candidate(f,1.,tuple(c.phrase for c in f.readings if c.phrase),
                                           (*inputs,f.root.type),binding=f.root.describe()[:512])
                                 for f in flows)
    if flow and grammar.confirmed and not meanings:
        verified = tuple(dict.fromkeys(grammar.confirmed[r.phrase] for r in flow.readings
                                       if r.phrase in grammar.confirmed))
        meanings = (verified,) if verified else ()
        trials = tuple(m.row('confirmed') for m in verified)
    taught = ()
    if grammar.taught:
        readings = flow.readings if flow else grammar.read(tokens(intent)[:160])
        taught = tuple(dict.fromkeys(r.phrase for r in readings
                                     if tuple(r.phrase.split()) in grammar.taught))
    return Interpretation(intent,tuple(inputs),target,grammar,goal,flow,taught,encoding,variable,branches,meanings,tuple(trials))
