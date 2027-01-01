"""Translate taught or demonstration-derived instructions into a procedure."""
from action_grammar import clauses, folded, tokens, taught
from procedure_plan import label
from world_actions import Clarify


# Veto unconsumed constraints. A leftover word cannot authorize an opaque action.
UNHANDLED=set("not never unless except or if until otherwise without while either instead skip "
              "don't repeat parallel when before after once require requires is are was were then".split())


def read_order(text,conditions,world=None):
    nodes,links,guards={},{},{}
    tail=None
    lookup={s.casefold():s for s in conditions}

    def add(chunk,phrase,trace):
        if not chunk or UNHANDLED.intersection(tokens(folded(chunk))) or "depends on" in folded(chunk):
            raise ValueError("Unresolved condition or order. Supply a check or structured steps.")
        prediction=taught(world,chunk)
        if prediction and not prediction["known"]:
            raise Clarify("Ambiguous command in the sequence.",grammar=prediction)
        action=label(prediction["answer"] if prediction else chunk[0].upper()+chunk[1:])
        node=nodes.setdefault(action.casefold(),dict(name=action,phrase=phrase[:320],rule="instruction"))
        if prediction:
            node["grammar"]=prediction
        if trace:
            node["construction"]=trace
        return node["name"]

    for phrase,kind,values,_,trace in clauses(text,world=world):
        count=len(nodes)
        if kind=="guard" or kind=="dependency" and folded(values[0]) in lookup:
            a,c=values if kind=="guard" else values[::-1]
            fact=lookup.get(folded(c))
            if not fact:
                raise ValueError("Declare a matching world check or initial fact for "+c)
            name=add(a,phrase,trace)
            if fact not in guards.setdefault(name,[]):
                guards[name].append(fact)
            pair=[name]
        else:
            pair=[add(chunk,phrase,trace) for chunk in values]
            if kind=="atom" and len(nodes)==count:
                raise ValueError("Give repeated actions distinct step names.")
        if tail and tail!=pair[0] and len(nodes)==count+len(pair):
            links.setdefault((tail,pair[0]),"sequence")
        if len(pair)==2:
            if pair[0]==pair[1]:
                raise ValueError("An action cannot depend on itself.")
            links[pair[0],pair[1]]=kind
        tail=pair[-1]
    return list(nodes.values()),links,guards


def taught_order(prediction,catalog,conditions):
    if not prediction["known"]:
        raise Clarify("Resolve the ambiguous demonstration.",grammar=prediction)
    if conditions:
        raise Clarify("Bind measured conditions to registered action schemas.",grammar=prediction)
    names=prediction["answer"].split()
    if catalog is not None:
        from procedure_catalog import entries
        offered=[entry[0] for entry in entries(catalog)]
        if len(set(offered))!=len(offered):
            raise ValueError("Use distinct catalog names.")
        # A unique segmentation is required even for names containing spaces.
        splits={0:[[]]}
        for i in range(len(names)):
            if i not in splits:
                continue
            for name in offered:
                words=name.split()
                j=i+len(words)
                if names[i:j]==words:
                    opts=splits.setdefault(j,[])
                    opts.extend(path+[name] for path in splits[i][:2-len(opts)])
        if len(splits.get(len(names),[]))!=1:
            raise Clarify("The learned sequence needs unambiguous offered actions.",grammar=prediction)
        names=splits[len(names)][0]
    if not names or len(names)!=len(set(names)):
        raise Clarify("Use distinct action IDs or explicit argument bindings.",grammar=prediction)
    nodes=[dict(name=label(name),phrase=prediction["input"][:320],rule="grammar") for name in names]
    return nodes,dict.fromkeys(zip(names,names[1:]),"grammar"),{}


def compile_instructions(data, world=None, *, external=()):
    """No external effects. A node denotes a planned action that must be confirmed."""
    if isinstance(data,str):
        data={"instructions":data}
    if isinstance(data,dict) and "use_actions" in data:
        from world_actions import compile_goal
        return compile_goal(world,data)
    if not isinstance(data,dict) or "instructions" not in data:
        return data,None
    if world is not None and world.actions:
        from world_actions import compile_actions
        if "catalog" not in data:
            return compile_actions(world,data)
        from procedure_catalog import entries
        offers=list(entries(data["catalog"]))
        offered={item[0] for item in offers}
        if len(offered)!=len(offers):
            raise ValueError("Use unique action names.")
        spec,reading=compile_actions(world,{k:v for k,v in data.items() if k!="catalog"})
        for node in reading["nodes"]:
            if (node["tool"] or node["action"]) not in offered:
                raise Clarify("A required action is absent from the catalog.",missing=[node["name"]])
        return spec,reading
    if data.keys()-{"instructions","catalog","checks","initial","replay","budget"}:
        raise ValueError("Supply instructions separately from explicit steps and goals.")
    text=data["instructions"]
    if not isinstance(text,str) or not 1<=len(text.strip())<=8000:
        raise ValueError("Use a nonempty instruction up to 8000 characters.")
    initial,checks=data.get("initial",[]),data.get("checks",{})
    if not isinstance(initial,list) or not isinstance(checks,dict):
        raise ValueError("Use a list of initial facts and named checks.")
    conditions=[label(f) for f in [*initial,*checks,*external]]
    if len({s.casefold() for s in conditions})!=len(conditions):
        raise ValueError("Use distinct condition names.")
    unmatched=[]
    prediction=taught(world,text)
    if prediction:
        nodes,links,guards=taught_order(prediction,data.get("catalog"),conditions)
    elif "catalog" in data:
        from procedure_catalog import match
        nodes,links,guards,unmatched=match(text,data["catalog"],conditions,world)
    else:
        nodes,links,guards=read_order(text,conditions,world)
    if not 1<=len(nodes)<=32:
        raise ValueError("Need between 1 and 32 identifiable actions.")
    marks={n["name"]:f"finished {i}" for i,n in enumerate(nodes,1)}
    if set(marks.values()).intersection(conditions):
        raise ValueError("The procedure reserves its completion facts.")
    steps=[]
    for name,mark in marks.items():
        needs=[marks[left] for left,right in links if right==name]+guards.get(name,[])
        steps.append(dict(name=name,requires=needs,adds=[mark]))
    edges=[dict(source=a,target=b,rule=rule) for (a,b),rule in links.items()]
    reading=dict(nodes=nodes,links=edges,guards=guards,unmatched=unmatched)
    if prediction:
        reading["grammar"]=prediction
    spec={k:v for k,v in data.items() if k not in ("instructions","catalog")}
    return dict(spec,steps=steps,goal=list(marks.values())),reading
