"""Plan from typed instructions. Observations and Python are consumers of the same reading."""
from rulelab.relational.algebra import Type, shape
from rulelab.binding import bind


class Planner:
    """A session's planning policy. Python candidate search is local to a single goal."""

    def bind(self, world, intent, inputs, target, *, params=(), allow_flow=True):
        return bind(world.notebook,intent,inputs,target,params=params,
                         constructions=world.constructions,allow_flow=allow_flow)

    def relation(self, world, spec):
        columns,response = world.relation_inputs(spec)
        if columns is None:
            return response
        reading = self.bind(world,spec['intent'],tuple(map(shape,columns)),Type(spec['goal']))
        return world.evaluate_relation(spec,columns,response,reading)

    def synthesize(self, search, backend):
        if not search.cases:
            return search.generate()
        backend.start_review(search)
        review = search.review
        reading = self.bind(backend.world,*backend.signature(search),params=search.params,
                            allow_flow=review is not None)
        if review:
            review.encoding = reading.encoding.copy()
        if reading.flow:
            review.verify(search,reading.flow)
            review.encoding['route'] = ('contradicted flow' if '0' in review.checks
                                        else 'matched flow')
        if reading.flow and review.complete:
            search.construction.complete_flow += 1
            result = search.render(review.complete)
        elif reading.requirements or reading.variable:
            # A grounded domain constrains every hypothesis, including shortcuts.
            result = backend.relate(search,reading)
        elif reading.taught:
            # A session instruction takes precedence over a coincidental example fit.
            # A taught Flow is already verified. Review will publish or reject it.
            result = None if reading.flow else backend.relate(search,reading)
        else:
            result = self.search(search,backend,reading)
        if review:
            if result and backend.selected and backend.trace.get('policy')=='relations':
                review.verify(search,backend.selected,omissions=False)
            result = review.finish(backend,search,result)
        trace = backend.diagnostic[1] if backend.diagnostic else backend.trace
        if trace is not None:
            trace['rulelab'] = reading.describe()
            if result:
                for program in (backend.selected,search.best_program):
                    if program and result==search.render('return '+program.python('abcd')):
                        trace['rulelab']['expression'] = program.root.describe()[:512]
                        break
            if reading.flow and '0' in review.checks:
                trace['conflict'] = dict(failed_examples=[i for i,v in enumerate(review.checks) if v=='0'],
                                         fallback=bool(result))
                if reading.taught:
                    trace['reason'] = 'The taught expression conflicts with the supplied examples.'
        return result

    @staticmethod
    def search(search,backend,reading):
        """Retain the existing bounded search when no explicit lesson forces a path."""
        result = search.generate()
        if result is None:
            result = backend(search)
        if not (backend.trace and backend.trace["exact"]):
            result = backend.rank(search,result)
        if result is None:
            result = backend.compose(search)
        if result is None:
            result = backend.relate(search,reading)
        return result
