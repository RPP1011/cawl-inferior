"""Plan transformations on example values when the short Python grammar abstains.

Every operation has a fixed evaluator over inert data. A world query selects a
unique best plan that matched *all* observations before Python is rendered.
"""
from dataclasses import dataclass
from itertools import islice

from compositional_code import equal
from operator_policy import trained
from synthesis_terms import decompose
from synthesis_views import terminals, views
from world_data import Table

STRIDES = ("two|second", "three|third", "four|fourth", "five|fifth",
           "six|sixth", "seven|seventh", "eight|eighth")


@dataclass(frozen=True)
class Proposal:
    steps: tuple
    body: str
    evaluate: object
    support: float


def reorder(search):
    """Infer a strided projection, permutation and scatter back to original positions."""
    if search.n != 1 or not search.supports(0, list) or not search.score('sort|order|revers'):
        return
    if not all(type(y) is list and len(x)==len(y) for (x,),y in search.cases):
        return
    if all(equal(x,y) for (x,),y in search.cases):
        return
    for stride,words in enumerate(STRIDES,2):
        period = search.score(rf'\b(?:{stride}|{words})\b')
        for offset in range(stride):
            parity = search.score('odd' if offset else 'even') if stride==2 else 0
            position = f'{offset}::{stride}'
            for method, cue, permute in (
                    ('sorted', 'sort|ascending|increasing', sorted),
                    ('descending', 'descending|decreasing', lambda xs: sorted(xs, reverse=True)),
                    ('reversed', 'revers', lambda xs: xs[::-1])):
                support = search.score(cue)
                if not support:
                    continue
                def scatter(a, start=offset, step=stride, op=permute):
                    out = a.copy()
                    out[start::step] = op(a[start::step])
                    return out
                expr = (f'sorted(a[{position}], reverse=True)' if method=='descending'
                        else f'{method}(a[{position}])')
                body = f'out = a.copy()\nout[{position}] = {expr}\nreturn out'
                yield Proposal((f'slice {position}',method,'scatter'),body,scatter,support+period+parity)


def locate(search,view):
    """Project a filtered extremum and its first position in the original sequence."""
    if not (view.tracks_input and search.supports(0,list) and search.score('index|position|indice')
            and all(type(y) is list and len(y) in (0,2) for y in search.target)):
        return
    for fn,cue in ((min,'smallest|lowest|minimum|least'),(max,'largest|highest|maximum|greatest')):
        if not search.score(cue):
            continue
        name = fn.__name__
        for reverse in (False,True):
            fields = 'a.index(value), value' if reverse else 'value, a.index(value)'
            body = (f'values = {view.code}\nif not values:\n    return []\n'
                    f'value = {name}(values)\nreturn [{fields}]')
            def pair(a,pick=fn,swap=reverse):
                xs = view.evaluate(a)
                if not xs:
                    return []
                value = pick(xs)
                result = [value,a.index(value)]
                return result[::-1] if swap else result
            yield Proposal((*view.steps,name,fields),body,pair,view.support+search.score(cue))


def proposals(search):
    yield from reorder(search)
    for view in views(search):
        yield from locate(search,view)
        for label,expr,finish,score in terminals(search,view):
            body = f'values = {view.code}\nreturn {expr}'
            def run(*args,source=view.evaluate,op=finish):
                return op(source(*args))
            yield Proposal((*view.steps,label),body,run,view.support+score)


class Planner:
    def __init__(self,world,*,ranking="learned"):
        self.world = world
        self.trace = None
        self.ranking = ranking

    def compose(self, search):
        """Last resort for unsolved goals. Preserve ambiguous earlier matches."""
        if self.trace and self.trace["exact"]:
            return None
        if sum(len(repr(x)) for x in search.cases) > 10000:
            return None
        plans = {}
        for index, (label, term) in enumerate(islice(decompose(search), 129)):
            plans[term.code] = Proposal((label, term.code), 'return '+term.code,
                                        term.run, term.support)
            if index == 128:
                return None
        if plans:
            return self.check(search, list(plans.values()))

    def __call__(self,search):
        if sum(len(repr(item)) for item in search.cases) > 10000:
            return None
        candidates = {}
        for index,plan in enumerate(islice(proposals(search),129)):
            if index==128:
                return None
            candidates[plan.body] = plan
        return self.check(search,list(candidates.values())) if candidates else None

    def rank(self,search,incumbent):
        """An existing answer can only be displaced by a majority first choice
        that independently verifies every example. The same gate applies in
        the uniform ablation. A failed refinement keeps the existing answer.
        """
        if self.ranking=="disabled" or sum(len(repr(x)) for x in search.cases)>10000:
            return incumbent
        model = self.world.operator_policy or trained()
        ranked = model.rank(search,uniform=self.ranking=="uniform")
        if not ranked or (incumbent and ranked[0].probability<=0.5):
            return incumbent
        plans = [Proposal(r.program.steps,r.program.body(),r.program.execute,r.score)
                 for r in ranked]
        return self.check(search,plans,ranked=ranked,incumbent=incumbent) or incumbent

    def check(self,search,candidates,*,ranked=None,incumbent=None):
        examples = [dict(case=i, inputs=repr(args)[:256], expected=repr(target)[:256])
                    for i,(args,target) in enumerate(search.cases)]
        rows = []
        for i,plan in enumerate(candidates):
            checks = []
            for args,expected in search.cases:
                try:
                    match = equal(plan.evaluate(*args), expected)
                except (ArithmeticError,ValueError,IndexError,TypeError):
                    match = False
                checks.append("1" if match else "0")
            rows.append(dict(candidate=i, steps=" / ".join(plan.steps), matched=checks.count("1"),
                             checks="".join(checks), support=round(plan.support,4)))
            if ranked:
                rows[-1]["probability"] = round(ranked[i].probability,6)
        tables = {name:Table.observe(name,records,"python/synthesis")
                  for name,records in (("synthesis_examples",examples), ("synthesis_plans",rows))}
        world = self.world.stage(tables=tables)
        count = world.compute({"op":"count","from":"synthesis_examples"})["answer"]
        eligible = [["matched","=",count]]
        def query(op,field,where):
            return world.compute({"from":"synthesis_plans","op":op,"field":field,"where":where})
        best = query("max","support",eligible)["answer"]
        if best is not None:
            eligible.append(["support","=",best])
        selection = query("select","candidate",eligible)
        matches = selection["answer"]
        trace = dict(revision=world.revision, function=search.name, examples=count,
                     considered=len(rows), exact=sum(r["matched"]==count for r in rows),
                     finalists=matches, selection=selection["graph"])
        source = None
        if ranked:
            trace.update(policy=self.ranking, incumbent=bool(incumbent),
                         first_choice=rows[0], signals=ranked[0].explain())
        if len(matches)==1 and (not incumbent or matches[0]==0):
            index = matches[0]
            plan = candidates[index]
            source = search.render(plan.body)
            trace["chosen"] = rows[index]
            if ranked:
                trace["signals"] = ranked[index].explain()
        elif incumbent:
            trace["retained"] = True
        self.world, self.trace = world, trace
        return source
