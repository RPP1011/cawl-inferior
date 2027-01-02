"""Plan from typed instructions. Observations and Python are consumers of the same reading."""
from dataclasses import replace
from itertools import islice

from rulelab.binding import bind
from rulelab.relational.algebra import Type, common, shape

from rulelab.discovery import arguments, collections, numeric, sequence, strings
from rulelab.discovery.beam import Beam
from rulelab.discovery.problem import Problem
from rulelab.discovery.proposals import compositions, proposals
from rulelab.discovery.ranking import trained
from rulelab.proposal import Proposal
from rulelab.python import parse_prompt
from world_data import Table


def synth(text, *, planner=None, parsed=None):
    return (planner or Planner()).solve_text(text,parsed)


class Planner:
    """Bind and verify competing programs on a staged world, one query at a time."""
    def __init__(self,world=None,*,ranking="learned",passes=0,law=None,beam=None):
        if world is None:
            from shared_world import SharedWorld
            world = SharedWorld()
        self.world = world
        self.structured = False
        self.trace = None
        self.diagnostic = self.selected = None
        self.ranking = ranking
        self.passes,self.law = passes,law
        self.beam = beam

    def solve_text(self,text,parsed=None):
        self.structured = False
        self.trace = self.diagnostic = self.selected = None
        try:
            if not parsed:
                from rulelab.interpreter import python_request
                request = python_request(text)
                if request:
                    text,parsed = request
            parsed = parsed or parse_prompt(text)
            if parsed:
                self.structured = True
                return self.synthesize(Problem(parsed))
        except (ArithmeticError,ValueError,KeyError,TypeError,SyntaxError,IndexError,RecursionError):
            return None

    def python_help(self,text,*,raw=False):
        """A failed synthesis request must never fall through to a stock example."""
        from rulelab.examples import example
        from rulelab.interpreter import python_request
        if python_request(text):
            return self.solve_text(text)
        self.selected = self.trace = self.diagnostic = None
        return example(self,text+'\nRaw code' if raw else text)

    def bind(self, intent, inputs, target, *, params=(), allow_flow=True):
        return bind(self.world.notebook,intent,inputs,target,params=params,
                    constructions=self.world.constructions,allow_flow=allow_flow,lessons=self.world.word_lessons)

    def interpret(self,request):
        from rulelab.language.reading import bind
        return bind(self.world,request)

    def resolve(self,reading,chat):
        from rulelab.language.reading import resolve
        return resolve(self.world,reading,chat)

    def relation(self, spec):
        columns,response = self.world.relation_inputs(spec)
        if columns is None:
            return response
        reading = self.bind(spec['intent'],tuple(map(shape,columns)),Type(spec['goal']))
        return self.evaluate_relation(spec,columns,response,reading)

    def evaluate_relation(self,spec,columns,response,interpretation):
        """Execute the already bound operation on the observed columns."""
        import json
        from rulelab.verification import compare, table_cases
        from rulelab.relational.search import Candidate
        requirements = interpretation.requirements
        target = interpretation.target
        cases = table_cases(spec['examples'],interpretation.inputs,target) if 'examples' in spec else []
        response['rulelab'] = interpretation.describe()
        if requirements:
            response['requirements'] = requirements.describe()
            if requirements.bindings:
                response['grounding'] = requirements.trace()
        flow = interpretation.flow
        if interpretation.encoding.get('unread') and not requirements:
            # The table name and column names can account for unknown nouns.
            # With no labeled examples we cannot justify dropping other gaps.
            from rulelab.relational.grammar import tokens
            labels = set(tokens(' '.join((spec['from'],*spec['fields']))))
            missing = set(interpretation.encoding['unread'].split())-labels
            if missing:
                response['rulelab']['unresolved'] = sorted(missing)
                return dict(response,reason='Incomplete interpretation of the request.')
        if interpretation.needs_examples() and not cases:
            return dict(response,reason='The dictionary reading needs a labeled example.')
        if flow:
            options = [Candidate(flow,1.,tuple(c.phrase for c in flow.clauses if c.phrase),
                                 (*interpretation.inputs,flow.root.type),binding=flow.root.describe()[:512])]
        else:
            options = interpretation.alternatives()
        variable = interpretation.variable
        valid = [c for c in options if not c.missing]
        if not variable and not cases and len(valid)>1 and valid[0].support==valid[1].support:
            variable = 'interpretation'
            options = [c for c in valid if c.support==valid[0].support]
        if cases or variable:
            index,details = compare(options,columns,cases,variable or 'interpretation')
            response.update(details)
            flow = options[index].program if index is not None else None
            if cases and interpretation.trials:
                from rulelab.relational.induction import record
                self.world = record(self.world,interpretation,cases,flow,response,relation=True)
            if flow is None:
                reason = ('No interpretation fits the examples.' if cases and not details['finalists']
                          else 'Unresolved '+(variable or 'interpretation')+'.')
                return dict(response,reason=reason)
            chosen = response['trace'][index]
        elif flow:
            chosen = dict(steps=' / '.join(flow.labels),phrases=list(options[0].evidence))
            if len(flow.clauses)==1 and len(flow.root.children)==1 and flow.root.children[0].op=='argument':
                chosen['steps'] = 'input / '+flow.root.op
            response['trace'] = [chosen]
        else:
            response['trace'] = [c.describe() for c in options]
            if not valid:
                return dict(response,reason='No unique interpretation.')
            flow,chosen = valid[0].program,valid[0].describe()
        response['rulelab']['expression'] = flow.root.describe()[:512]
        states = []
        response.update(obligations=flow.obligations(),states=states)
        try:
            value = flow.run(*columns,history=states)
            if not target.accepts(shape(value)):
                return dict(response,reason='Result conflicts with the requested type.')
            json.dumps(value,allow_nan=False)
        except (ValueError,TypeError,IndexError,ArithmeticError):
            return dict(response,reason='Operation undefined on observed data.')
        if 'render' in spec:
            from rulelab.flow.render import render
            language = spec['render']
            try:
                if language=='javascript' and any(type(x) is not int for x in columns[0]):
                    raise ValueError('JavaScript rendering requires integer observations.')
                response[language] = render(flow,language)
            except ValueError as exc:
                response['render_error'] = str(exc)
        return dict(response,answer=value,chosen=chosen)

    def synthesize(self, search):
        self.trace = self.diagnostic = self.selected = None
        if search.cases:
            self.start_review(search)
        review = search.review
        reading = self.bind(*self.signature(search),params=search.params,
                            allow_flow=review is not None or not search.cases)
        if not search.cases:
            return self.unobserved(search,reading)
        if review:
            review.encoding = reading.encoding.copy()
        if reading.flow:
            review.verify(search,reading.flow)
            review.encoding['route'] = ('contradicted flow' if '0' in review.checks
                                        else 'matched flow')
        rejected = ()
        if reading.flow and review.complete:
            search.construction.complete_flow += 1
            result = reading.flow
        elif reading.requirements or reading.variable:
            # A grounded domain constrains every hypothesis, including shortcuts.
            result = self.relate(search,reading)
            # When every proposed reading actually failed a label, no live
            # ambiguity remains. An undefined reading or a tie still blocks.
            rows = (self.trace or {}).get('interpretations',())
            if (not result and rows and not reading.requirements and not reading.taught
                    and all(r['status']=='contradicted' for r in rows)):
                previous = self.world,self.trace
                self.trace = None
                alternative = replace(reading,variable='',branches=())
                result = self.search(search,alternative)
                if result:
                    rejected = rows
                else:
                    self.world,self.trace = previous
        elif reading.taught:
            # A session instruction takes precedence over a coincidental example fit.
            # A taught Flow is already verified. Review will publish or reject it.
            result = None if reading.flow else self.relate(search,reading)
        else:
            result = self.search(search,reading)
        if review:
            if result and self.selected and self.trace.get('policy')=='relations':
                review.verify(search,self.selected,omissions=False)
            result = review.finish(self,search,result)
        self.selected = result
        trace = self.diagnostic[1] if self.diagnostic else self.trace
        if trace is not None:
            trace['rulelab'] = reading.describe()
            if rejected:
                trace['rejected_interpretations'] = rejected
                trace['rulelab']['route'] = 'search'
            if reading.trials:
                from rulelab.relational.induction import record
                state = self.diagnostic[0] if self.diagnostic else self.world
                state = record(state,reading,search.cases,result,trace)
                if self.diagnostic:
                    self.diagnostic = state,trace
                else:
                    self.world = state
            if result:
                trace['rulelab']['expression'] = result.root.describe()[:512]
            if reading.flow and '0' in review.checks:
                trace['conflict'] = dict(failed_examples=[i for i,v in enumerate(review.checks) if v=='0'],
                                         fallback=bool(result))
                if reading.taught:
                    trace['reason'] = 'The taught expression conflicts with the supplied examples.'
        return search.render(result.body()) if result else None

    def unobserved(self,search,reading):
        """An instruction without labels can ground a plan but cannot verify it."""
        if reading.needs_examples():
            return None
        result = reading.flow
        if not result and not (reading.variable or reading.taught or reading.requirements):
            result = self.discover(search)
        if not result:
            return None
        description = reading.describe()
        description['expression'] = result.root.describe()[:512]
        row = dict(candidate=0,steps=' / '.join(result.labels)[:512],matched=0,
                   expression=description['expression'],checks='',status='unverified')
        self.publish(search,[],[row])
        self.selected = result
        self.trace = dict(policy='expressions',function=search.name,examples=0,exact=0,
                          construction=search.construction.summary(),revision=self.world.revision,
                          rulelab=description,chosen=row)
        return search.render(result.body())

    def search(self,search,reading):
        """Retain the existing bounded search when no explicit lesson forces a path."""
        result = self.discover(search)
        if result is None:
            result = self.bounded(search, proposals)
        if not (self.trace and self.trace["exact"]):
            result = self.rank(search,result)
        if result is None:
            result = self.compose_plan(search)
        if result is None:
            result = self.relate(search,reading)
        return result

    @staticmethod
    def discover(problem):
        if problem.n == 1:
            collections.unary(problem)
        if problem.n >= 2:
            arguments.multi(problem)
        if problem.supports(0, list, tuple, str):
            sequence.propose(problem)
        if problem.n == 1 and problem.supports(0, int, float):
            numeric.numeric(problem)
        if problem.n == 1 and problem.supports(0, str):
            strings.string(problem)
        if problem.cases and (problem.best is None or problem.best.support < 4.2):
            try:
                Beam(problem).search()
            except (ArithmeticError, ValueError, KeyError, TypeError, IndexError, RecursionError):
                pass
        return problem.best_program

    def start_review(self,search):
        from rulelab.discovery.review import Review
        if sum(len(repr(case)) for case in search.cases)<=10000:
            search.review = Review(search,passes=self.passes,law=self.law,beam=self.beam)

    def compose(self,search):
        """Render a standalone composition request."""
        plan = self.compose_plan(search)
        return search.render(plan.body()) if plan else None

    def compose_plan(self, search):
        """Last resort for unsolved goals. Preserve ambiguous earlier matches."""
        if self.trace and self.trace["exact"]:
            return None
        return self.bounded(search, compositions)

    @staticmethod
    def signature(search):
        goal = common(map(shape,search.target)) if search.cases else search.goal
        # Treat identifiers as opaque. A name may accidentally express a
        # different operation from the description supplied by the caller.
        intent = search.text.removeprefix(search.name_words+' ')
        return intent,search.inputs,goal

    def relate(self, search, interpretation):
        """Use output types for planning. Keep target values for verification."""
        requirements = interpretation.requirements
        if sum(len(repr(item)) for item in search.cases)>10000:
            if requirements:
                return self.check(search,[],relations=[],requirements=requirements)
            return None
        options = interpretation.alternatives()
        if not options and not requirements and not interpretation.taught and not interpretation.variable:
            return None
        plans = [Proposal(c.program,c.support) for c in options]
        # An earlier unresolved choice remains inspectable on a failed refinement.
        earlier = self.world,self.trace
        source = self.check(search,plans,relations=options,requirements=requirements,
                            variable=interpretation.variable)
        if not source and earlier[1] and earlier[1]['exact']:
            self.world,self.trace = earlier
        return source

    def __call__(self,search):
        plan = self.bounded(search, proposals)
        return search.render(plan.body()) if plan else None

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
        _,inputs,_ = self.signature(search)
        plans,valid = [],[]
        for r in ranked:
            try:
                plans.append(Proposal(r.program.bind(inputs[0]),r.score))
            except ValueError:
                if incumbent and not valid:
                    return incumbent
                continue
            valid.append(r)
        if not plans:
            return incumbent
        return self.check(search,plans,ranked=valid,incumbent=incumbent) or incumbent

    def publish(self,search,examples,rows,requirements=None):
        tables = {name:Table.observe(name,records,"python/synthesis")
                  for name,records in (("synthesis_examples",examples), ("synthesis_plans",rows))}
        tables['synthesis_goals'] = (Table.observe('synthesis_goals',[requirements.describe()],
                                                  'python/synthesis') if requirements else None)
        tables.update(synthesis_hypotheses=None,synthesis_disagreements=None,
                      synthesis_obligations=None,synthesis_states=None,
                      synthesis_rounds=None,synthesis_votes=None,
                      synthesis_intent=None,synthesis_meanings=None,synthesis_senses=None,synthesis_readings=None,synthesis_words=None,synthesis_phrases=None,
                      synthesis_derivation=None,synthesis_construction=Table.observe(
                          'synthesis_construction',[search.construction.summary()],'python/synthesis'))
        self.world = self.world.stage(tables=tables)

    def check(self,search,candidates,*,ranked=None,incumbent=None,relations=None,requirements=None,
              variable=''):
        examples = [dict(case=i, inputs=repr(args)[:256], expected=repr(target)[:256])
                    for i,(args,target) in enumerate(search.cases)]
        rows = []
        for i,plan in enumerate(candidates):
            evidence = plan.verify(search.cases,variable=variable,
                              branch=relations[i] if variable else None)
            rows.append(dict(candidate=i, steps=" / ".join(plan.steps),
                             support=round(plan.support,4),**evidence))
            if ranked:
                rows[-1]["probability"] = round(ranked[i].probability,6)
            rows[-1]['expression'] = plan.program.root.describe()[:512]
            if relations:
                rows[-1]['phrases'] = ' / '.join(relations[i].evidence)[:512]
                rows[-1]['types'] = ' -> '.join(map(str,relations[i].types))[:512]
                rows[-1]['semantic'] = not relations[i].missing
                rows[-1]['missing'] = ', '.join(relations[i].missing)[:512]
            if (search.review and rows[-1]['matched']==len(search.cases)
                    and rows[-1].get('semantic',True)):
                stage = 'relations' if relations else 'ranking' if ranked else 'world'
                search.review.record(plan.program,plan.support,stage,
                                     binding=evidence.get('binding',''))
        self.publish(search,examples,rows,requirements)
        world = self.world
        count = world.compute({"op":"count","from":"synthesis_examples"})["answer"]
        eligible = [["matched","=",count]]
        if relations is not None:
            eligible.append(["semantic","=",True])
        def query(op,field,where):
            return world.compute({"from":"synthesis_plans","op":op,"field":field,"where":where})
        if variable:
            # An undefined competitor still blocks a unique interpretation.
            eligible = [['status','!=','contradicted'],['semantic','=',True]]
        else:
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
        verified = len(matches)==1 and rows[matches[0]]['matched']==count
        if variable:
            trace.update(variable=variable,interpretations=rows)
            if not verified:
                trace['reason'] = 'No uniquely supported binding for '+variable+'.'
        if ranked:
            trace.update(policy=self.ranking, incumbent=bool(incumbent),
                         first_choice=rows[0], signals=ranked[0].explain())
        if verified and (not incumbent or matches[0]==0):
            index = matches[0]
            plan = candidates[index]
            source = plan.program
            trace["chosen"] = rows[index]
            self.selected = plan.program
            if ranked:
                trace["signals"] = ranked[index].explain()
        elif incumbent:
            trace["retained"] = True
        self.world, self.trace = world, trace
        return source
