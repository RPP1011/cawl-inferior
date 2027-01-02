"""Keep competing exact programs and ask for informative, unlabeled inputs."""
import ast
import json
from copy import deepcopy
from dataclasses import dataclass
from itertools import islice

from rulelab.verification import equal, assess
from rulelab.flow.expression import Flow
from rulelab.relational.algebra import bounded
from world_data import Table


def variants(x):
    """Small type-preserving edits. No oracle or benchmark inputs."""
    if type(x) is int:
        yield from (1,2,0,-1,3,4,7,10)
    elif type(x) is str:
        yield from ('ab','a b','a','bb','A  b','b,a','a-b','')
    elif type(x) in (list,tuple):
        if x and all(type(i) in (int,float) for i in x):
            for seq in ([2,-1],[1,-2],[-1,2],[2,2],[1,0,1],[3,-2,-2],[0],[-3,2,4],[9,10,100],[]):
                yield type(x)(seq)
        elif x and all(type(i) is str for i in x):
            for seq in (['a','bb'],['aa','b','a'],['Z','z'],['ab','ab'],[''],[]):
                yield type(x)(seq)
        if 1<len(x)<=8:
            yield x[::-1]
            yield x[1:]+x[:1]
            yield x[:1]+x


def questions(values):
    if not values or len(repr(values[0]))>600:
        return ()
    args = values[0]
    # Do not inherit large numeric bounds from multi-argument observations.
    if any(type(x) in (int,float) and abs(x)>128 for x in args):
        return ()
    rows = []
    for column,x in enumerate(args):
        for v in islice(variants(x),12 if len(args)==1 else 5):
            probe = (*args[:column],v,*args[column+1:])
            if probe not in values and probe not in rows:
                rows.append(probe)
    return tuple(rows[:12])


@dataclass
class Hypothesis:
    program: Flow
    stage: str
    support: float
    predictions: tuple
    binding: str = ''

    @property
    def body(self):
        return self.program.body()


UNKNOWN = object()
ERRORS = (ArithmeticError,ValueError,IndexError,KeyError,TypeError,AttributeError,
          StopIteration,RecursionError)


def predict(fn,args):
    try:
        value = fn(*deepcopy(args))
        if bounded(value) and len(repr(value))<=200:
            return value
    except ERRORS:
        pass
    return UNKNOWN


def structure(body):
    """Recognize equivalent parentheses and formatting, without running source."""
    try:
        return ast.dump(ast.parse(body))
    except (SyntaxError,ValueError,RecursionError):
        return None


class Review:
    """Keep exact programs available for review and replay."""
    def __init__(self,search,*,passes=0,law=None,beam=None):
        self.probes = questions(search.values)
        self.passes,self.law = passes,law
        self.beam = beam
        if passes:
            from rulelab.discovery.loop import consequences
            self.derived = consequences(search.cases,law)
            examples = tuple(x for x,y,parent in self.derived or ())
            self.probes = examples + tuple(x for x in self.probes if x not in examples)
        self.items = {}
        self.extra = 0
        self.flow = self.complete = None
        self.evidence = {}
        self.history = []
        self.checks = ''
        self.encoding = {}

    def verify(self,search,flow,*,omissions=True):
        """Only a complete derivation may displace an earlier answer.

        Also evaluate leave-one-step-out hypotheses to make an omitted
        obligation visible, even when it is invisible on the given examples.
        """
        self.flow = flow
        alternatives = flow.alternatives() if omissions else ()
        for missing,plan in [(None,flow),*alternatives]:
            body = plan.body()
            checks = assess(plan.run,search.cases,
                            history=self.history if missing is None else None)['checks']
            if missing is None:
                self.checks = checks
            if '0' in checks:
                continue
            self.evidence[structure(body)] = missing or ''
            if body not in self.items:
                self.record(plan,0.,'omission' if missing else 'derivation')
            if not missing:
                self.complete = body

        if omissions and self.complete:
            # Keep contrasting observations for review without restarting
            # unrestricted Python synthesis for an already verified reading.
            from rulelab.composition import contrasts
            for rival in contrasts(flow):
                body = rival.body()
                if body not in self.items and all(equal(predict(rival.run,a),y) for a,y in search.cases):
                    self.record(rival,0.,'contrast')

    def explore(self):
        self.extra += 1
        return self.extra<=192 and len(self.items)<24

    def record(self,program,support,stage,*,binding=''):
        body = program.body()
        old = self.items.get(body)
        if old and old.support>=support:
            return
        predictions = tuple(predict(program.run,x) for x in self.probes)
        self.items[body] = Hypothesis(program,stage,support,predictions,binding)
        if len(self.items)>32:
            drop = min(self.items,key=lambda b:(b==getattr(self,'complete',None),
                                                self.items[b].stage!='expression',
                                                self.items[b].support))
            del self.items[drop]

    def distinguish(self,items,active=None):
        return distinction(self.probes,items,active)[1]

    def coverage(self,planner,search,path=()):
        from world_vocabulary import definitions, inspect
        from world_phrases import report as phrase_report
        readings = self.encoding.get('readings',[])
        text = search.text.removeprefix(search.name_words+' ')
        matched = bool(self.checks and '0' not in self.checks)
        report = inspect(planner.world,text,search.params,readings=readings,flow=self.flow,
                         matched=matched,path=path)
        report.update(phrase_report(planner.world,text,search.params,unknown_words=report['unknown'],flow=self.flow,
                                    matched=matched,attempted='readings' in self.encoding))
        meanings = definitions(report,text)
        coverage = report.pop('rows')
        intent = {k:v for k,v in self.encoding.items() if k!='readings'}
        self.encoding.update(report)
        return intent,readings,coverage,meanings

    def finish(self,planner,search,answer):
        original = answer
        preferred = self.items.get(answer.body()) if answer else None
        certified = self.flow and self.checks and '0' not in self.checks
        if certified and (not preferred or self.evidence.get(structure(preferred.body))!=''):
            preferred = self.items[self.complete]
            answer = preferred.program
        elif preferred and self.evidence.get(structure(preferred.body)):
            # A known omission matched while the full interpretation failed.
            # Keep the disagreement inspectable instead of certifying the shortcut.
            preferred = answer = None
        items = sorted(self.items.values(),key=lambda item:-item.support)
        if not preferred and not self.flow and planner.trace and not planner.trace.get('variable'):
            intent,readings,coverage,meanings = self.coverage(planner,search)
            planner.world = planner.world.stage(tables={
                'synthesis_meanings':None,
                'synthesis_senses':Table.observe('synthesis_senses',meanings,'WordNet 3.0'),
                'synthesis_intent':Table.observe('synthesis_intent',[intent],'python/review'),
                'synthesis_phrases':Table.observe('synthesis_phrases',self.encoding['phrases'],'python/review'),
                'synthesis_words':Table.observe('synthesis_words',coverage,'python/review'),
                'synthesis_readings':Table.observe('synthesis_readings',readings,'python/review')})
            planner.trace.update(encoding=self.encoding,revision=planner.world.revision)
            return answer
        if preferred:
            items.remove(preferred)
            items.insert(0,preferred)
        items = items[:16]
        rows = [dict(candidate=i,origin=item.stage,body=item.body[:480],
                     expression=item.program.root.describe()[:512],
                     **({'binding':item.binding} if item.binding else {}),
                     support=round(item.support,4),selected=item is preferred,matched=len(search.cases),
                     missing=self.evidence.get(structure(item.body),'unverified') if self.flow else '')
                for i,item in enumerate(items)]
        loop = None
        if self.passes and items:
            from rulelab.discovery.loop import refine
            loop = refine(items,self)
            for row in rows:
                row['live'] = row['candidate'] in loop['live']
                if self.beam:
                    row.update(loop['disposition'][row['candidate']])
            if loop['stop']=='inconsistent contract' or (preferred and not rows[0]['live']):
                # Do not promote an unverified rival. A replacement must be the
                # only survivor and have passed every labeled challenge.
                preferred = None
                if not self.flow and loop['stop']!='inconsistent contract' and len(loop['live'])==1:
                    index, = loop['live']
                    if all(v is not UNKNOWN and equal(v,example[1])
                           for v,example in zip(items[index].predictions,self.derived)):
                        preferred = items[index]
                answer = preferred.program if preferred else None
                for row in rows:
                    row['selected'] = items[row['candidate']] is preferred
                loop['revised'] = True
        disagreements = self.distinguish(items,loop.get('active') if loop else None)
        path = search.paths.get(preferred.body,[]) if preferred else []
        intent,readings,coverage,meanings = self.coverage(planner,search,path)
        records = dict(synthesis_hypotheses=rows,synthesis_disagreements=disagreements,
                       synthesis_intent=[intent],synthesis_readings=readings,
                       synthesis_words=coverage,synthesis_phrases=self.encoding['phrases'],
                       synthesis_obligations=self.flow.obligations() if self.flow else [],
                       synthesis_construction=[search.construction.summary()],
                       synthesis_derivation=path,
                       synthesis_states=self.history)
        if not planner.trace:
            plans = [dict(candidate=r['candidate'],steps=r['expression'],expression=r['expression'],
                          support=r['support'],matched=r['matched'],checks='1'*r['matched'])
                     for r in rows]
            records.update(synthesis_goals=[],synthesis_plans=plans,synthesis_examples=[
                dict(case=i,inputs=repr(x)[:256],expected=repr(y)[:256])
                for i,(x,y) in enumerate(search.cases)])
        elif variable:=planner.trace.get('variable'):
            goal = dict(planner.trace.get('requirements',{}),variable=variable)
            if preferred and preferred.binding:
                goal.update({variable:preferred.binding},unresolved='')
            else:
                goal.setdefault('unresolved',variable)
                # A short literal assertion can answer the question in a later
                # turn. Publish a signature only if every prior example and the
                # instruction survive the world table's display bounds intact.
                signature = json.dumps([search.params,search.header,search.types,search.out_type])
                if (disagreements and not self.passes and len(search.cases)<12 and len(signature)<=512
                        and len(search.name)<=512
                        and search.text.removeprefix(search.name_words+' ').strip()==intent['instruction']
                        and all(max(len(repr(x)),len(repr(y)))<=256 for x,y in search.cases)):
                    goal.update(function=search.name,signature=signature)
            records['synthesis_goals'] = [goal]
        world = planner.world.stage(tables={
            **{key:Table.observe(key,values,'python/review') for key,values in records.items()},
            'synthesis_meanings':None,
            'synthesis_senses':Table.observe('synthesis_senses',meanings,'WordNet 3.0'),
            'synthesis_rounds':Table.observe('synthesis_rounds',loop['rounds'],'python/loop') if loop else None,
            'synthesis_votes':Table.observe('synthesis_votes',loop['votes'],'python/loop') if loop else None})
        trace = planner.trace or dict(function=search.name,examples=len(search.cases),
                                      exact=len(rows),policy='expressions')
        trace.update(revision=world.revision,review=dict(hypotheses=rows,
                     disagreement=disagreements,probe_count=len(self.probes)))
        trace['construction'] = records['synthesis_construction'][0]
        trace['encoding'] = self.encoding
        if records['synthesis_derivation']:
            trace['derivation'] = records['synthesis_derivation']
        if self.flow:
            trace['review'].update(obligations=records['synthesis_obligations'],
                                   checks=self.checks,changed=original!=answer)
        if loop:
            trace['loop'] = loop
        if loop and loop.get('revised'):
            trace.pop('chosen',None)
            trace.update(policy='loop',finalists=loop['live'] if preferred else [])
            if preferred:
                trace['chosen'] = dict(candidate=loop['live'][0],steps=preferred.body)
            else:
                trace['reason'] = 'Conflicting or insufficient contract evidence.'
        elif certified and not trace.get('variable') and trace.get('policy')!='relations':
            if 'chosen' in trace:
                trace['earlier_choice'] = trace.pop('chosen')
            trace.update(policy='obligations',exact=len(rows),finalists=[0],
                         chosen=dict(steps=' / '.join(self.flow.labels),checks=self.checks))
        elif original and not answer:
            trace.pop('chosen',None)
            trace.update(policy='obligations',finalists=[],reason='Only an incomplete plan matched.')
        if not preferred and not self.flow and not trace.get('variable'):
            # The chat router still needs to try its non-program fallback.
            # Publish the unsuccessful search only once that choice is made.
            planner.diagnostic = (world,trace)
        else:
            planner.world,planner.trace = world,trace
        return answer


def distinction(probes,items,active=None):
    """Choose an unlabeled witness for disagreement, shared by code and tables."""
    best = None
    for index,args in enumerate(probes):
        # Undefined calls never count as opposing votes.
        votes = [(i,item.predictions[index]) for i,item in enumerate(items)
                 if (active is None or i in active) and item.predictions[index] is not UNKNOWN]
        if len(votes)<2 or (active is None and votes[0][0]!=0):
            continue
        split = sum(not equal(a,b) for j,(_,a) in enumerate(votes) for _,b in votes[j+1:])
        rivals = [i for i,v in votes if not equal(v,votes[0][1])]
        if rivals:
            rival = min(rivals)
            utility = (-rival,split)
            if best is None or utility>best[0]:
                best = utility,args,votes
    if not best:
        return None,[]
    _,args,votes = best
    return args,[dict(candidate=i,inputs=repr(args)[:450],prediction=repr(v),labeled=False,
                 **({'binding':items[i].binding} if items[i].binding else {}))
            for i,v in votes]


def table_probe(columns,cases,branches,active):
    """Test live interpretations on the same bounded variations of the given columns."""
    probes = questions([tuple(columns),*(tuple(args) for args,_ in cases)])
    items = []
    for i,c in enumerate(branches):
        predictions = tuple(predict(c.program.run,x) for x in probes) if i in active else ()
        items.append(Hypothesis(c.program,'relations',c.support,predictions,c.binding))
    args,votes = distinction(probes,items,active)
    if votes:
        return dict(args=list(args),labeled=False,predictions=votes)
