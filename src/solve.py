"""Standard input JSON Lines interface for independent inference, with no benchmark fields.
Start python3 solve.py and send one {"text":"..."} or {"question":"...","options":[...]}.
Send {"pool":["b","w","b do","w do"]}, then {"reply":"..."} per question, or send {"teach":[["b","B"]],"run":"b"}.
Use {"examples":[[["a"],"A"],[["b"],"B"]],"rows":[["c"]]} to infer a transformation.
Offer functions beside "text" with "tools". See docs/tools.md for the result protocol.
"""
import sys,json
from chat import Chat
from rulelab.interpreter import interpret
from rulelab.execution import Execution
from tool_calls import ToolCalls
import spatial
import shared_world
import file_workflow
import world_data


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
        self.last_plan = []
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

    def _world_request(self,data):
        result = Execution(self).run(interpret(self.world,{'world':data}))
        self._prune_stale()
        return result

    def _prune_stale(self):
        self.stale_observations = {k:v for k,v in self.stale_observations.items()
                                   if self.world.tables.get(k) is v}

    def submit(self,d):
        self.last_plan = []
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
                        self._world_request({"raw":{"terminal":content,"extend":True}})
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
                reply = self._world_request(dict(command["world"], scene=scene))
            else:
                reply = spatial.answer(scene, self.notebook, **command)
            return dict(reply, tool_call_id=result["tool_call_id"])
        if d.get('reset'):
            self._reset()
        if self.tools.pending:
            raise ValueError("Return the pending tool result or reset the session.")
        if "remember" in d and "tools" not in d:
            raise ValueError("Use remember with a tool request.")
        if 'terminal' in d:
            if d.keys() - {'terminal', 'reset','discover'} or type(d.get("discover",False)) is not bool:
                raise ValueError("Use terminal independently of other requests.")
            return file_workflow.start(self, d["terminal"],discover=d.get("discover",False))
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
        steps = interpret(self.world,d)
        if steps:
            result = Execution(self).run(steps)
            if 'world' in d:
                self._prune_stale()
            return result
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
