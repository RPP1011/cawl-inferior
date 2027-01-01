"""Run interpreted queries against a staged world. Publish mutations after the final step."""
from copy import copy, deepcopy

import compositional_code
import shared_world
import world_data
from rulelab import unified
from rulelab.interpreter import Mutation, Query, describe
from rulelab.planner import Planner
from rulelab.discovery.planner import Planner as PythonSearch


class Execution:
    def __init__(self,session):
        self.session = session
        self.world = session.world
        self.result = None
        self.pending = None
        self.turn = None
        self.plan_store = session.plan_store
        self.planner = Planner()

    def query(self,op,args):
        world = self.world
        if op=='relation':
            return self.planner.relation(world,args)
        if op=='synthesize':
            original,text,parsed,config = args
            backend = PythonSearch(world,ranking=self.session.ranking,**config)
            answer = compositional_code.synth(text,planner=backend,parsed=parsed,policy=self.planner)
            answer,source = self.session.chat.code_answer(text,answer,backend)
            self.turn = original,answer,source
            state,trace = backend.diagnostic or (backend.world,backend.trace)
            response = dict(answer=answer,source=source)
            if trace:
                self.pending = state
                response['trace'] = trace
            return response
        if op=='program':
            program,controls,grammar = args
            # compute also caches its result. Isolate those writes until remember.
            self.pending = copy(world)
            self.pending.programs = world.programs.copy()
            response = self.pending.compute(program,**controls)
            return dict(response,grammar=grammar) if grammar else response
        if op=='unresolved':
            return args
        if op=='question':
            # Spatial inference uses a scratch list of proof steps.
            command,grammar = args
            response = copy(world).respond(None,**command)
            return dict(response,grammar=grammar) if grammar else response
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
            answer,source = self.session.chat.dialogue(args)
            return dict(answer=answer,source=source)
        if op=='scene':
            import spatial
            return spatial.request(self.session,args)
        if op=='plan':
            from plan_progress import request
            return request(self.session,args)
        if op=='examples':
            from policy import Portfolio
            from fill import describe as formula
            d = args
            ex=d['examples'];rows=d['rows']
            if not 1<=len(ex)<=12 or not 1<=len(rows)<=50000:raise ValueError("Expected 1–12 examples and 1–50000 rows.")
            n=len(ex[0][0])
            if not 1<=n<=12 or any(not isinstance(y,str) or len(y)>128 for x,y in ex):raise ValueError("Invalid example")
            if any(not isinstance(x,list) or len(x)!=n or any(t is not None and (not isinstance(t,str) or len(t)>256) for t in x) for x in rows+[x for x,y in ex]):raise ValueError("Check the column count and string lengths.")
            model=Portfolio(ex)
            predictions=[model.predict(x) for x in rows]
            out=dict(answers=[p[0] for p in predictions],sources=[p[-1] for p in predictions])
            if model.invented and model.invented[0][1][0]=='number' and not model.primary:
                out['formula']=formula(model.invented[0][1][1],[f'x{i+1}' for i in range(n)])
            return out
        if op=='options':
            import ranker,reason
            d = args
            q,v=d['question'],d['options']
            if not isinstance(q,str) or not isinstance(v,list) or len(q)>10000 or not 2<=len(v)<=36 or any(not isinstance(t,str) or len(t)>2000 for t in v):raise ValueError('Check question and options')
            scores,src,_=ranker.rank(q,v)
            i=reason.predict(q,v,scores)
            return dict(answer=v[i],index=i,source=src)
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
        if op=='wiki':
            import wiki
            return wiki.request(self,args)
        if op in ('plan','procedure'):
            from world_actions import Clarify
            if op=='plan':
                from plan_progress import request
            else:
                from world_procedure import procedure as request
            try:
                return request(self,args)
            except Clarify as exc:
                return exc.reply
        if op=='reproduce':
            from procedure_python import reproduce
            return reproduce(self,args)
        if op=='teach_operator':
            from rulelab.discovery.ranking import teach
            return teach(self,args)
        if op=='experiment':
            from world_search import experiment
            return experiment(self,args)
        if op=='repair':
            from source_repair import propose
            if (not isinstance(args,dict) or set(args)-{'issue','files','discover','causal'}
                    or not {'issue','files'}<=args.keys()
                    or any(type(args.get(k,False)) is not bool for k in ('discover','causal'))):
                raise ValueError("Supply repair with issue and files.")
            patch,trace = propose(self,args['issue'],args['files'],discover=args.get('discover',False),
                                  causal=args.get('causal',False))
            return dict(source='repair',answer=patch or None,trace=trace)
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
        if self.turn:
            self.session.chat.trace = []
            self.result['answer'],self.result['source'] = self.session.chat.record(*self.turn)
        self.session.world = self.world
        self.session.last_plan = describe(steps)
        return self.result
