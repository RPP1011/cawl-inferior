"""Run interpreted queries against a staged world. Publish mutations after the final step."""
from copy import copy, deepcopy

import shared_world
import world_data
from rulelab.language import reading as language
from rulelab.interpreter import Mutation, Query, describe
from rulelab.planner import Planner


class Execution:
    def __init__(self,session,*,audit=None):
        self.audit = audit
        self.session = session
        self.world = session.world
        self.result = None
        self.pending = None
        self.turn = None
        self.language = None
        self.plan_store = session.plan_store

    def query(self,op,args):
        world = self.world
        if op=='reset':
            return dict(reset=True)
        if op=='explain':
            from rulelab.rule_audit import explain
            self.pending,response = explain(self.session,world,args)
            return response
        if op=='relation':
            planner = Planner(world)
            response = planner.relation(args)
            if planner.world is not world:
                self.pending = planner.world
            return response
        if op=='synthesize':
            original,text,parsed,config = args
            planner = Planner(world,ranking=self.session.ranking,**config)
            answer = planner.solve_text(text,parsed)
            answer,source = self.session.chat.code_answer(text,answer,planner)
            self.turn = original,answer,source
            state,trace = planner.diagnostic or (planner.world,planner.trace)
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
        if op=='walk':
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
        if op=='bind':
            # An interpretation can introduce request-local facts, never session writes.
            self.language = Planner(copy(world))
            self.language.world.tables = world.tables.copy()
            self.request = args
            self.reading = self.language.interpret(args)
            return None
        if op=='resolve':
            if self.language is None:
                raise ValueError('Resolve requires an interpreted request.')
            reading = self.reading
            response = None
            if args is not None and (reading.route=='unknown' or (
                    reading.route=='flow' and reading.operation=='arithmetic')):
                response = self.session._offer(args)
            if response is not None:
                if response.get('source') not in ('tool_call','clarify-tool') or (
                        response['source']=='tool_call' and response.get('answer') is not None):
                    raise ValueError('A tool offer cannot supply a language answer.')
                self.language = None
                return response
            response = self.language.resolve(reading)
            self.language = None
            if self.audit is not None:
                # Verify under the same omission, without counting the proof replay twice.
                self.audit.record = False
            language.verify(world,self.request,response)
            self.session.chat.trace = [response.get('derivation',response.get('reason'))]
            return response
        if op=='story':
            return language.counterfactual(world,args['story'],args['question'],args.get('remove',[]))
        if op=='teach_action':
            import discover
            return discover.demo(args.get('observed'),args['teach_action'])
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
        raise ValueError('Unknown RuleLab query.')

    def mutate(self,op,args):
        if op=='observe':
            self.world = shared_world.observe(self.world,args)
            result = dict(source='world',updated=True,facts=len(self.world.facts),
                          objects=len(self.world.objects),revision=self.world.revision)
            if 'facts' in args and self.world.unread:
                result['unread'] = [path for path,_ in self.world.unread]
            if 'transitions' in args:
                result['models'] = {k:v['status'] for k,v in self.world.models.items()}
            return result
        if op in ('record_synthesis','record_relation','record_rules','remember'):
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

    def host(self,step):
        """Protocol effects own their transaction. Nested requests must interpret again."""
        session, data = self.session, step.args
        if step.op=='context':
            from in_context import request
            result = request(session,data)
        elif step.op=='terminal':
            import file_workflow
            result = file_workflow.start(session,data['terminal'],discover=data.get('discover',False))
        elif step.op=='receive':
            result = session._receive(data)
        else:
            raise ValueError('Unsupported host operation.')
        if not session.last_plan:
            session.last_plan = describe((step,))
        return result

    def run(self,steps):
        steps = tuple(steps)
        if len(steps)==1 and isinstance(steps[0],Mutation) and steps[0].op in (
                'context','terminal','receive'):
            return self.host(steps[0])
        if any(s.op in ('bind','resolve') for s in steps):
            if ([s.op for s in steps[-2:]]!=['bind','resolve']
                    or any(not isinstance(s,Query) for s in steps[-2:])
                    or any(s.op!='observe' for s in steps[:-2])):
                raise ValueError('A language query requires one terminal bind and resolve pair.')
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
            if self.result['source'] in ('code','clarify-code'):
                self.session.chat.trace = []
            self.result['answer'],self.result['source'] = self.session.chat.record(*self.turn)
        self.session.world = self.world
        self.session.last_plan = describe(steps)
        if hasattr(self,'reading'):
            route = self.reading.route
            if self.result.get('source') in ('tool_call','clarify-tool'):
                route = 'offer'
            self.session.last_plan[-1]['route'] = route
            if route=='flow':
                self.session.last_plan[-1]['operator'] = self.reading.operation
        return self.result
