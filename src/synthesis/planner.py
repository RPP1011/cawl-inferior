"""Plan transformations on example values when the short Python grammar abstains.

Every operation has a fixed evaluator over inert data. A world query selects a
unique best plan that matched *all* observations before Python is rendered.
"""
from itertools import islice

from compositional_code import equal
from operator_policy import trained
from synthesis.terms import Proposal, decompose
from synthesis.pairs import candidates as pair_plans
from synthesis.views import terminals, views
from world_data import Table

STRIDES = ("two|second", "three|third", "four|fourth", "five|fifth",
           "six|sixth", "seven|seventh", "eight|eighth")


def compositions(search):
    for label, term in decompose(search):
        yield Proposal((label, term.code), 'return '+term.code, term.run, term.support)
    yield from pair_plans(search)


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
    def __init__(self,world,*,ranking="learned",passes=0,law=None,beam=None):
        self.world = world
        self.trace = None
        self.diagnostic = None
        self.ranking = ranking
        self.passes,self.law = passes,law
        self.beam = beam

    def start_review(self,search):
        from synthesis.review import Review
        if sum(len(repr(case)) for case in search.cases)<=10000:
            search.review = Review(search,passes=self.passes,law=self.law,beam=self.beam)

    def compose(self, search):
        """Last resort for unsolved goals. Preserve ambiguous earlier matches."""
        if self.trace and self.trace["exact"]:
            return None
        return self.bounded(search, compositions)

    @staticmethod
    def signature(search):
        from relations.algebra import common, shape
        inputs = tuple(common(map(shape,col)) for col in zip(*search.values))
        goal = common(map(shape,search.target))
        # Treat identifiers as opaque. A name may accidentally express a
        # different operation from the description supplied by the caller.
        intent = search.text.removeprefix(search.name_words+' ')
        return intent,inputs,goal

    def requirements(self, search):
        from relations.goals import read_goal
        from world_construction import encode
        signature = self.signature(search)
        goal = read_goal(*signature,self.world.relation_grammar(grouping=True),
                         constructions=self.world.constructions)
        if search.review:
            intent,inputs,result = signature
            search.review.encoding = encode(intent,search.params,inputs,result,goal)
        if not goal and search.review:
            from flow.binder import compile_flow
            flow = compile_flow(*signature,search.params,audit=search.review.encoding,
                                grammar=self.world.relation_grammar())
            if flow:
                search.review.verify(search,flow)
                search.review.encoding['route'] = ('contradicted flow' if '0' in search.review.checks
                                                   else 'matched flow')
        return goal

    def relate(self, search, requirements=None):
        """Use output types for planning. Keep target values for verification."""
        if sum(len(repr(item)) for item in search.cases)>10000:
            if requirements:
                return self.check(search,[],relations=[],requirements=requirements)
            return None
        options = self.world.relation_plans(*self.signature(search),
                                            requirements=requirements,audit=True)
        if not options and not requirements:
            return None
        plans = [Proposal(c.program.labels,'return '+c.program.python('abcd'[:search.n]),
                          c.program.run,c.support) for c in options]
        # An earlier unresolved choice remains inspectable on a failed refinement.
        earlier = self.world,self.trace
        source = self.check(search,plans,relations=options,requirements=requirements)
        if not source and earlier[1] and earlier[1]['exact']:
            self.world,self.trace = earlier
        return source

    def __call__(self,search):
        return self.bounded(search, proposals)

    def bounded(self, search, generate):
        if sum(len(repr(item)) for item in search.cases) > 10000:
            return None
        candidates = {}
        for index,plan in enumerate(islice(generate(search),129)):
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

    def check(self,search,candidates,*,ranked=None,incumbent=None,relations=None,requirements=None):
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
            if relations:
                rows[-1]['phrases'] = ' / '.join(relations[i].evidence)[:512]
                rows[-1]['types'] = ' -> '.join(map(str,relations[i].types))[:512]
                rows[-1]['semantic'] = not relations[i].missing
                rows[-1]['missing'] = ', '.join(relations[i].missing)[:512]
            if (search.review and rows[-1]['matched']==len(search.cases)
                    and rows[-1].get('semantic',True)):
                stage = 'relations' if relations else 'ranking' if ranked else 'world'
                search.review.record(plan.body,plan.evaluate,plan.support,stage)
        tables = {name:Table.observe(name,records,"python/synthesis")
                  for name,records in (("synthesis_examples",examples), ("synthesis_plans",rows))}
        tables['synthesis_goals'] = (Table.observe('synthesis_goals',[requirements.describe()],
                                                  'python/synthesis') if requirements else None)
        tables.update(synthesis_hypotheses=None,synthesis_disagreements=None,
                      synthesis_obligations=None,synthesis_states=None,
                      synthesis_rounds=None,synthesis_votes=None,
                      synthesis_intent=None,synthesis_readings=None,synthesis_words=None,synthesis_phrases=None,
                      synthesis_derivation=None,synthesis_construction=Table.observe(
                          'synthesis_construction',[search.construction.summary()],'python/synthesis'))
        world = self.world.stage(tables=tables)
        count = world.compute({"op":"count","from":"synthesis_examples"})["answer"]
        eligible = [["matched","=",count]]
        if relations is not None:
            eligible.append(["semantic","=",True])
        def query(op,field,where):
            return world.compute({"from":"synthesis_plans","op":op,"field":field,"where":where})
        best = query("max","support",eligible)["answer"]
        if best is not None:
            eligible.append(["support","=",best])
        selection = query("select","candidate",eligible)
        matches = selection["answer"]
        trace = dict(revision=world.revision, function=search.name, examples=count,
                     construction=search.construction.summary(),
                     considered=len(rows), exact=sum(r["matched"]==count for r in rows),
                     finalists=matches, selection=selection["graph"])
        source = None
        if relations is not None:
            trace['policy'] = 'relations'
            trace['rejected_matches'] = [r for r in rows if r['matched']==count and not r['semantic']]
        if requirements:
            trace['requirements'] = requirements.describe()
            if requirements.bindings:
                trace['grounding'] = requirements.trace()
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
