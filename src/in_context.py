"""One request's examples and answer. No live tool IDs or plan-store writes escape."""
from copy import copy, deepcopy


EXAMPLES = {"teach","extend","actions","transitions","observe","facts","scene","raw","interventions","broadcasts"}
QUERIES = {"predict_action","hypotheses","action_model","action_scope","collection","program","relation","question","run","inspect"}


def request(session, data):
    if session.tools.pending:
        raise ValueError("Resolve the pending tool call before trying a temporary context.")
    examples = data["context"]
    if not isinstance(examples,dict) or not examples or examples.keys()-EXAMPLES:
        raise ValueError("Supply grammar examples, action observations or world data in context.")
    if "extend" in examples and ("teach" not in examples or type(examples["extend"]) is not bool):
        raise ValueError("Use a boolean extend flag alongside teach.")
    if "scene" in examples and not isinstance(examples["scene"],dict):
        raise ValueError("Include scene geometry directly in the context.")
    query = {k:v for k,v in data.items() if k!="context"}
    keys=set(query)
    if keys=={"world"}:
        q=query["world"]
        if not isinstance(q,dict) or len(q)!=1 or q.keys()-QUERIES:
            raise ValueError("Use one read-only world query.")
    elif keys=={"plan"}:
        spec=query["plan"]
        if not isinstance(spec,dict) or "create" not in spec or spec.keys()-{"name","create","verify"}:
            raise ValueError("Use a temporary plan creation request.")
    elif keys not in ({"procedure"},{"run"},{"text"},{"text","tools"}):
        raise ValueError("Use context with a query, simulation, temporary plan or tool proposal.")

    # Copy the notebook's rules without copying a live teaching interview
    # generator or sharing its progress. All other mutable world data is local.
    local=type(session)(ranking=session.ranking)
    book=copy(session.notebook)
    book._stream=None
    local.world=deepcopy(session.world,{id(session.notebook):book})
    steps=[]
    if "teach" in examples:
        result=local.submit(dict(teach=examples["teach"],extend=examples.get("extend",False)))
        steps.extend(local.last_plan)
        if not result["accepted"]:
            return dict(source="context",status="clarify",answer=None,conflicts=result["conflicts"])
    updates={k:v for k,v in examples.items() if k not in ("teach","extend")}
    if updates:
        local.submit({"world":updates})
        steps.extend(local.last_plan)
    reply=local.submit(query)
    session.last_plan=steps+local.last_plan
    if "tool_calls" in reply:
        import json
        fn=reply.pop("tool_calls")[0]["function"]
        reply.update(source="context",status="proposed",
                     proposal=dict(name=fn["name"],arguments=json.loads(fn["arguments"])))
    return dict(reply,context=dict(scope="request",committed=False,
                                    demonstrations=len(examples.get("teach",[])),
                                    transitions=len(examples.get("transitions",[]))))
