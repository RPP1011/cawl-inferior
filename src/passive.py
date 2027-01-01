"""Adapt opted-in, matched tool readbacks to isolated observations. Never issue a call."""
import json

from action_semantics import update
from world_data import identifier, user_name


def configure(world, watches):
    if not isinstance(watches,dict) or len(watches)>64:
        raise ValueError("Supply a mapping of actions to observation contracts.")
    active={}
    for action, spec in watches.items():
        schema=world.actions.get(identifier(action))
        if not schema or not schema.get("tool") or any(schema.get(k) for k in ("requires","adds","removes")):
            raise ValueError("Observe a declared tool action without authored effects or prerequisites.")
        if not isinstance(spec,dict) or set(spec)!={"from","fields","outcome"}:
            raise ValueError("Declare the collection, boolean state fields and boolean outcome field.")
        source=user_name(spec["from"])
        outcome=identifier(spec["outcome"])
        fields=spec["fields"]
        if not isinstance(fields,list) or not 1<=len(fields)<=23:
            raise ValueError("Supply 1 to 23 boolean fields.")
        names=[identifier(f) for f in fields]
        params=schema.get("parameters",[])
        if any(p["from"]!=source for p in params):
            raise ValueError("All parameter keys must come from the observed collection.")
        all_fields=names+[outcome]+[p["field"] for p in params]
        if len(set(all_fields))!=len(all_fields) or len(all_fields)>24:
            raise ValueError("Use distinct key, state and outcome fields within the record limit.")
        if any(w["from"]==source and w["tool"]==schema["tool"] for w in active.values()):
            raise ValueError("One action per tool and collection.")
        watch=dict(tool=schema["tool"],fields=sorted(names),outcome=outcome,**{"from":source})
        if action in world.models and watch!=world.watches.get(action):
            raise ValueError("Re-register the signatures before changing an observed action's scope.")
        active[action]=watch
    world.watches=active


def capture(session, collection, call):
    world=session.world
    fn=call["function"]
    match=None
    for action,w in world.watches.items():
        if fn["name"]!=w["tool"]:
            continue
        source=w["from"]
        if collection==source:
            # Capture only a matched request's validated arguments for this pending call.
            match=action,json.loads(fn["arguments"])
        elif source in world.tables:
            # Even a call with no readback could change the state. Never pair
            # the old snapshot with a later reply from a different attempt.
            session.stale_observations[source]=world.tables[source]
    return match


def snapshot(table,params,args,watch):
    if table is None:
        raise ValueError("Missing before observation.")
    rows=[r for r in table.rows if all(r.get(p["field"])==args[p["name"]] for p in params)]
    if len(rows)!=1:
        raise ValueError("Need exactly one matching record.")
    row=rows[0]
    if any(type(row.get(field)) is not bool for field in watch["fields"]):
        raise ValueError("Missing or non-boolean state value.")
    return [" ".join([field,*[args[p["name"]] for p in params]]) for field in watch["fields"] if row[field]],row


def record(before, after, capture, receipt):
    action,args=capture
    watch=before.watches[action]
    params=before.actions[action].get("parameters",[])
    source=watch["from"]
    try:
        if (set(args)!={p["name"] for p in params} or
                any(not isinstance(x,str) or x.split()!=[x] or x in watch["fields"] for x in args.values())):
            raise ValueError("The tool arguments must identify exactly the declared roles.")
        start,_=snapshot(before.tables.get(source),params,args,watch)
        finish,row=snapshot(after.tables.get(source),params,args,watch)
        ok=row.get(watch["outcome"])
        if type(ok) is not bool:
            raise ValueError("An explicit boolean applicability outcome is required.")
        example=dict(id=receipt,action=action,arguments=args,before=start,applicable=ok)
        if ok:
            example["after"]=finish
        elif start!=finish:
            raise ValueError("A rejected attempt changed the observed state.")
        update(after,[example])
    except ValueError as exc:
        return dict(action=action,status="skipped",reason=str(exc))
    return dict(action=action,status="recorded",applicable=ok,id=receipt,
                model=after.models[action]["status"])
