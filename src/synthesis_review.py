"""Keep competing exact programs and ask for informative, unlabeled inputs."""
from copy import deepcopy
from dataclasses import dataclass
from itertools import islice

from compositional_code import equal
from relation_algebra import bounded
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
    body: str
    stage: str
    support: float
    predictions: tuple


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


class Review:
    """Record a frontier without keeping late-bound grammar closures alive."""
    def __init__(self,search):
        self.probes = questions(search.values)
        self.items = {}
        self.extra = 0

    def explore(self):
        self.extra += 1
        return self.extra<=192 and len(self.items)<24

    def record(self,body,fn,support,stage):
        old = self.items.get(body)
        if old and old.support>=support:
            return
        # Some grammar productions close over a loop variable. Call the fixed
        # evaluator now, while it still corresponds to the offered spelling.
        predictions = tuple(predict(fn,x) for x in self.probes)
        self.items[body] = Hypothesis(body,stage,support,predictions)
        if len(self.items)>32:
            drop = min(self.items,key=lambda b:self.items[b].support)
            del self.items[drop]

    def distinguish(self,items):
        best = None
        for index,args in enumerate(self.probes):
            # Undefined calls never count as opposing votes.
            votes = [(i,item.predictions[index]) for i,item in enumerate(items)
                     if item.predictions[index] is not UNKNOWN]
            if len(votes)<2 or votes[0][0]!=0:
                continue
            split = sum(not equal(a,b) for j,(_,a) in enumerate(votes) for _,b in votes[j+1:])
            if split:
                rival = min(i for i,v in votes if not equal(v,votes[0][1]))
                utility = (-rival,split)
                if best is None or utility>best[0]:
                    best = utility,args,votes
        if not best:
            return []
        _,args,votes = best
        return [dict(candidate=i,inputs=repr(args)[:450],prediction=repr(v),labeled=False)
                for i,v in votes]

    def finish(self,planner,search,answer):
        items = sorted(self.items.values(),key=lambda item:-item.support)
        if not answer or not items:
            return answer
        preferred = next((item for item in items if search.render(item.body)==answer),None)
        if preferred is None:
            return answer
        items.remove(preferred)
        items = [preferred]+items[:15]
        rows = [dict(candidate=i,origin=item.stage,body=item.body[:480],
                     support=round(item.support,4),selected=(i==0),matched=len(search.cases))
                for i,item in enumerate(items)]
        disagreements = self.distinguish(items)
        records = dict(synthesis_hypotheses=rows,synthesis_disagreements=disagreements)
        world = planner.world.stage(tables={
            key:Table.observe(key,values,'python/review') for key,values in records.items()})
        trace = planner.trace or dict(function=search.name,examples=len(search.cases),
                                      exact=len(rows),policy='expressions')
        trace.update(revision=world.revision,review=dict(hypotheses=rows,
                     disagreement=disagreements,probe_count=len(self.probes)))
        planner.world,planner.trace = world,trace
        return answer
