"""Standard input JSON Lines interface for independent inference, with no benchmark fields.
Start python3 solve.py and send one {"text":"..."} or {"question":"...","options":[...]}.
Send {"pool":["b","w","b do","w do"]}, then {"reply":"..."} per question, or send {"teach":[["b","B"]],"run":"b"}.
Use {"examples":[[["a"],"A"],[["b"],"B"]],"rows":[["c"]]} to infer a transformation.
Offer functions beside "text" with "tools". See docs/tools.md for the result protocol.
"""
import sys,json
from chat import Chat
from policy import Portfolio
from fill import describe
import ranker,reason,discover
from rulelab import unified
from tool_calls import ToolCalls
import spatial
import shared_world
import file_workflow
import world_data
from synthesis.planner import Planner


class Session:
    def __init__(self, *, plan_db=None, ranking="learned"):
        if ranking not in ("disabled","uniform","learned"):
            raise ValueError("Unknown Python search policy")
        self.ranking = ranking
        self.plan_store = None
        if plan_db is not None:
            from plan_store import PlanStore
            self.plan_store = PlanStore(plan_db)
        self._reset()

    def _reset(self):
        self.chat = Chat()
        self.tools = ToolCalls()
        self.pending_table = None
        self.pending_experience = None
        self.pending_discovery = False
        self.stale_observations = {}
        self.file_job = None
        self.scene_command = None
        self.world = shared_world.SharedWorld()
        if self.plan_store:
            self.world.plans = self.plan_store.load()

    @property
    def notebook(self):
        return self.world.notebook

    def submit(self,d):
        if not isinstance(d,dict):raise ValueError("Expected an object")
        if "context" in d:
            from in_context import request
            return request(self,d)
        if 'tool_call_id' in d or d.get('role') == 'tool':
            result = self.tools.finish(d)
            name, self.pending_table = self.pending_table, None
            capture, self.pending_experience = self.pending_experience, None
            discover, self.pending_discovery = self.pending_discovery, False
            if discover and result["source"]=="tool_result":
                content=d["content"]
                if isinstance(content,str) and content.strip():
                    try:
                        shared_world.request(self,{"raw":{"terminal":content,"extend":True}})
                        result["discovery"]=dict(status="observed",revision=self.world.revision,
                            relations=len(self.world.tables["raw_relations"].rows))
                    except (ValueError,RecursionError) as exc:
                        result["discovery"]=dict(status="skipped",reason=str(exc))
                else:
                    result["discovery"]=dict(status="skipped",reason="Expected nonempty text.")
            if capture and result["source"]=="tool_error":
                self.stale_observations[name]=self.world.tables.get(name)
                result["learning"]=dict(status="skipped",reason="Tool error is not a rejection.")
            if name and result["source"] == "tool_result":
                before=self.world
                try:
                    self.world = before.observe_tool(name, result, d["content"])
                except ValueError:
                    if capture:
                        self.stale_observations[name]=before.tables.get(name)
                    raise
                if capture:
                    from passive import record
                    if name in self.stale_observations and self.stale_observations[name] is before.tables.get(name):
                        result["learning"]=dict(status="skipped",reason="Need a fresh baseline after a missing readback.")
                    else:
                        result["learning"]=record(before,self.world,capture,result["tool_call_id"])
                self.stale_observations.pop(name,None)
                result["collection"] = name
            if self.file_job is not None:
                return file_workflow.advance(self, d)
            command, self.scene_command = self.scene_command, None
            if command is None or result["source"] == "tool_error":
                return result
            scene = d["content"]
            if isinstance(scene, str):
                scene = json.loads(scene)
            if not isinstance(scene, dict):
                raise ValueError("Expected scene geometry.")
            if "world" in command:
                reply = shared_world.request(self, dict(command["world"], scene=scene))
            else:
                reply = spatial.answer(scene, self.notebook, **command)
            return dict(reply, tool_call_id=result["tool_call_id"])
        if d.get('reset'):
            self._reset()
        if self.tools.pending:
            raise ValueError("Return the pending tool result or reset the session.")
        if "remember" in d and "tools" not in d:
            raise ValueError("Use remember with a tool request.")
        if "wiki" in d:
            if d.keys() - {"wiki", "reset"}:
                raise ValueError("Use wiki independently of other requests.")
            import wiki
            return wiki.request(self, d["wiki"])
        if "plan" in d:
            if d.keys() - {"plan","reset"}:
                raise ValueError("Use plan independently of other requests.")
            from plan_progress import request
            from world_actions import Clarify
            try:
                return request(self,d["plan"])
            except Clarify as exc:
                return exc.reply
        if "procedure" in d:
            if d.keys() - {"procedure", "reset"}:
                raise ValueError("Use procedure independently of other requests.")
            from world_procedure import procedure
            from world_actions import Clarify
            try:
                return procedure(self, d["procedure"])
            except Clarify as exc:
                return exc.reply
        if "reproduce" in d:
            if d.keys() - {"reproduce", "reset"}:
                raise ValueError("Use reproduce independently of other requests.")
            from procedure_python import reproduce
            return reproduce(self, d["reproduce"])
        if "teach_operator" in d:
            if d.keys() - {"teach_operator","reset"}:
                raise ValueError("Teach an operator independently of other requests.")
            from operator_policy import teach
            return teach(self,d["teach_operator"])
        if "experiment" in d:
            if d.keys() - {"experiment", "reset"}:
                raise ValueError("Use experiment independently of other requests.")
            from world_search import experiment
            return experiment(self, d["experiment"])
        if "repair" in d:
            from source_repair import propose
            task = d["repair"]
            if (d.keys() - {"repair", "reset"} or not isinstance(task, dict)
                    or set(task)-{"issue","files","discover","causal"} or not {"issue","files"}<=task.keys()
                    or any(type(task.get(k,False)) is not bool for k in ("discover","causal"))):
                raise ValueError("Supply repair with issue and files.")
            patch, trace = propose(self, task["issue"], task["files"],discover=task.get("discover",False),
                                   causal=task.get("causal",False))
            return dict(source="repair", answer=patch or None, trace=trace)
        if 'terminal' in d:
            if d.keys() - {'terminal', 'reset','discover'} or type(d.get("discover",False)) is not bool:
                raise ValueError("Use terminal independently of other requests.")
            return file_workflow.start(self, d["terminal"],discover=d.get("discover",False))
        if 'world' in d:
            if d.keys() - {"world", "reset"}:
                raise ValueError("Put scene, facts and question inside world.")
            result=shared_world.request(self, d["world"])
            self.stale_observations={k:v for k,v in self.stale_observations.items()
                                     if k in self.world.tables and self.world.tables[k] is v}
            return result
        if 'scene' in d:
            return spatial.request(self, d)
        if 'tools' in d:
            if (d.keys() - {'text', 'tools', 'reset', 'remember','discover'}
                    or type(d.get("discover",False)) is not bool or ("remember" in d and d.get("discover"))):
                raise ValueError("Offer tools with a text request only.")
            name = world_data.user_name(d["remember"]) if "remember" in d else None
            response = self.tools.plan(d.get('text'), d['tools'], self.world)
            if response is not None:
                if response.get("tool_calls"):
                    self.pending_table = name
                    self.pending_discovery = d.get("discover",False)
                    if self.world.watches:
                        from passive import capture
                        self.pending_experience=capture(self,name,response["tool_calls"][0])
                return response
        if any(k in d for k in ('pool','reply','teach','run','stories','assignment','select','explain')):
            before = self.notebook.examples
            response = self.notebook.submit(d)
            if before != self.notebook.examples:
                self.world = self.world.stage()
            return response
        if 'understand' in d:
            return unified.solve(d['understand']) or dict(answer=None)
        if 'story' in d:
            return unified.compare(d['story'],d['question'],d.get('remove',[]))
        if 'teach_action' in d:
            return discover.demo(d.get('observed'),d['teach_action'])
        if 'text' in d:
            passes = d.get('passes',0)
            law = d.get('invariant')
            beam = d.get('beam')
            if beam is not None and (type(beam) is not int or not 1<=beam<=16 or not passes):
                raise ValueError("Use a beam of 1 to 16 programs with a positive pass count.")
            if (type(passes) is not int or not 0<=passes<=8 or
                    law not in (None,'permutation','prefix','additive') or (law and not passes)):
                raise ValueError("Use 1 to 8 synthesis passes with an optional sequence invariant.")
            if response := self.world.dialogue(d["text"]):
                return response
            planner = Planner(self.world, ranking=self.ranking, passes=passes, law=law, beam=beam)
            answer,source=self.chat.answer(d['text'],planner=planner)
            if planner.diagnostic:
                planner.world,planner.trace = planner.diagnostic
            if planner.trace:
                self.world = planner.world
                return dict(answer=answer, source=source, trace=planner.trace)
            return dict(answer=answer,source=source)
        if 'examples' in d:
            ex=d['examples'];rows=d['rows']
            if not 1<=len(ex)<=12 or not 1<=len(rows)<=50000:raise ValueError("Expected 1–12 examples and 1–50000 rows.")
            n=len(ex[0][0])
            if not 1<=n<=12 or any(not isinstance(y,str) or len(y)>128 for x,y in ex):raise ValueError("Invalid example")
            if any(not isinstance(x,list) or len(x)!=n or any(t is not None and (not isinstance(t,str) or len(t)>256) for t in x) for x in rows+[x for x,y in ex]):raise ValueError("Check the column count and string lengths.")
            model=Portfolio(ex)
            predictions=[model.predict(x) for x in rows]
            out=dict(answers=[p[0] for p in predictions],sources=[p[-1] for p in predictions])
            if model.invented and model.invented[0][1][0]=='number' and not model.primary:
                out['formula']=describe(model.invented[0][1][1],[f'x{i+1}' for i in range(n)])
            return out
        if 'options' in d:
            q,v=d['question'],d['options']
            if not isinstance(q,str) or not isinstance(v,list) or len(q)>10000 or not 2<=len(v)<=36 or any(not isinstance(t,str) or len(t)>2000 for t in v):raise ValueError('Check question and options')
            scores,src,_=ranker.rank(q,v)
            i=reason.predict(q,v,scores)
            return dict(answer=v[i],index=i,source=src)
        if d.get('reset'):return dict(reset=True)
        raise ValueError("Use text, examples + rows, or question + options.")
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description="Run a Cawl JSON Lines session.")
    parser.add_argument("--plans",help="Dedicated local SQLite file for named plans across sessions.")
    session=Session(plan_db=parser.parse_args().plans)
    for line in sys.stdin:
        try:output=session.submit(json.loads(line))
        except (ValueError,KeyError,AttributeError,TypeError,IndexError,ArithmeticError,RecursionError) as e:output=dict(error=str(e))
        print(json.dumps(output,ensure_ascii=False,allow_nan=False),flush=True)
