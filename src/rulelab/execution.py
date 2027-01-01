"""Run interpreted queries against a staged world. Publish mutations after the final step."""
from copy import copy, deepcopy

import compositional_code
import shared_world
import world_data
from rulelab import unified
from rulelab.interpreter import Mutation, Query, describe
from rulelab.planner import Planner
from synthesis.planner import Planner as PythonSearch


class Execution:
    def __init__(self,session):
        self.session = session
        self.world = session.world
        self.result = None
        self.pending = None
        self.planner = Planner()

    def query(self,op,args):
        world = self.world
        if op=='relation':
            return self.planner.relation(world,args)
        if op=='synthesize':
            original,text,parsed,config = args
            backend = PythonSearch(world,ranking=self.session.ranking,**config)
            answer = compositional_code.synth(text,planner=backend,parsed=parsed,policy=self.planner)
            chat = self.session.chat
            chat.trace = []
            answer,source = chat.record(original,*chat.code_answer(text,answer,backend))
            state,trace = backend.diagnostic or (backend.world,backend.trace)
            response = dict(answer=answer,source=source)
            if trace:
                self.pending = state
                response['trace'] = trace
            return response
        if op=='program':
            program,controls = args
            # compute also caches its result. Isolate those writes until remember.
            self.pending = copy(world)
            self.pending.programs = world.programs.copy()
            return self.pending.compute(program,**controls)
        if op=='question':
            # Spatial inference uses a scratch list of proof steps.
            return copy(world).respond(world.notebook,**args)
        if op=='inspect':
            return world.snapshot()
        if op=='inspect_asset':
            from spatial import inspect_asset
            return inspect_asset(self.session,args['scene'],{'world':deepcopy(args)})
        if op=='collection':
            return world_data.inspect_table(world,args)
        if op=='progress':
            from plan_progress import progress_question
            return progress_question(world,args[0],match=args[1])
        if op=='hypotheses':
            from action_context import hypotheses
            return hypotheses(world,args)
        if op=='predict_action':
            from action_context import predict
            return predict(world,args)
        if op=='action_scope':
            from action_scope import describe as scope
            return scope(world,args)
        if op=='action_model':
            action = world_data.identifier(args)
            if action not in world.models:
                raise ValueError("No transition evidence for this action.")
            return dict(source="action_model",action=action,**deepcopy(world.models[action]))
        if op=='notebook':
            return world.notebook.submit(args)
        if op=='run_if_accepted':
            if self.result['accepted']:
                return dict(self.result,**world.notebook.predict(args))
            return self.result
        if op=='understand':
            return unified.solve(args) or dict(answer=None)
        if op=='story':
            return unified.compare(args['story'],args['question'],args.get('remove',[]))
        if op=='teach_action':
            import discover
            return discover.demo(args.get('observed'),args['teach_action'])
        if op in ('chat','chat_if_unknown'):
            if op=='chat_if_unknown' and self.result.get('answer') is not None:
                return self.result
            answer,source = self.session.chat.answer(args)
            return dict(answer=answer,source=source)
        raise ValueError('Unknown RuleLab query.')

    def mutate(self,op,args):
        if op=='observe':
            self.world = shared_world.observe(self.world,args)
            result = dict(source='world',updated=True,facts=len(self.world.facts),
                          objects=len(self.world.objects),revision=self.world.revision)
            if 'transitions' in args:
                result['models'] = {k:v['status'] for k,v in self.world.models.items()}
            return result
        if op in ('record_synthesis','remember'):
            if self.pending is not None:
                self.world,self.pending = self.pending,None
            return self.result
        if op=='notebook':
            book = copy(self.world.notebook)
            response = book.submit(args)
            if book.examples!=self.world.notebook.examples:
                self.world = self.world.stage()
            else:
                self.world = copy(self.world)
            self.world.notebook = book
            return response
        if op=='learn':
            from world_learning import learn
            lesson,controls = args
            self.world = copy(self.world)
            self.world.programs = self.world.programs.copy()
            self.world.searches = self.world.searches.copy()
            return learn(self.world,lesson,controls.get('save'),controls.get('expect'))
        if op in ('vocabulary','phrases'):
            from world_vocabulary import request
            self.world,response = request(self.world,args,by_phrase=op=='phrases')
            return response
        raise ValueError('Unknown RuleLab mutation.')

    def run(self,steps):
        for step in steps:
            if isinstance(step,Query):
                self.result = self.query(step.op,step.args)
            elif isinstance(step,Mutation):
                self.result = self.mutate(step.op,step.args)
            else:
                raise TypeError('Expected a RuleLab query or mutation.')
        if self.result is None or self.pending is not None:
            raise ValueError('Incomplete RuleLab plan.')
        self.session.world = self.world
        self.session.last_plan = describe(steps)
        return self.result
