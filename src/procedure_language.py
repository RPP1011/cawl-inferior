"""Translate short English instructions into dependencies and explicit completion facts."""
import re

from procedure_plan import label

PREFIX = re.compile(r"^(?:(?:please|first(?:ly)?|then|next|finally|lastly|after that|"
                    r"once (?:done|complete)|you (?:must|should)|you)\b[ ,]+)+",re.I)
SEPARATOR = re.compile(r"(?:\s*[;\n]+\s*|(?<=[.!?])\s+|\s*,?\s*\b(?:and then|then|"
                       r"after that|next,|finally,)\s+)",re.I)
UNSUPPORTED = re.compile(r"\b(?:not|never|unless|except|or|if|until|otherwise|without|"
                         r"while|either|instead|skip|don't|do[n’]t|repeat|parallel)\b",re.I)


def clean(text):
    return PREFIX.sub("",text.strip(" ,.!?")).strip(" ,.!?")


def command(text):
    s=clean(text)
    if (not s or UNSUPPORTED.search(s) or
            re.search(r"\b(?:when|before|after|once|requires?|depends on|is|are|was|were)\b",s,re.I)):
        raise ValueError("Unclear condition or instruction. Specify a check or use structured steps.")
    return label(s[0].upper()+s[1:])


def read_order(text,conditions):
    """Split sequence markers, then orient each before/after pair in execution order."""
    normalized=re.sub(r"(?m)^\s*(?:[-*]|\d+[.)])\s+","",text.strip())
    nodes,links,guards={},{},{}
    tail=None
    lookup={s.casefold():s for s in conditions}

    def add(chunk,clause):
        action=command(chunk)
        key=action.casefold()
        if key not in nodes:
            nodes[key]=dict(name=action,phrase=clause[:320],rule="instruction")
        return nodes[key]["name"]

    def gate(clause,action,condition):
        fact=lookup.get(condition.strip(" ,.!?").casefold())
        if not fact:
            raise ValueError("Declare a matching world check or initial fact for "+condition)
        name=add(action,clause)
        if fact not in guards.setdefault(name,[]):
            guards[name].append(fact)
        return [name],"guard"

    for part in SEPARATOR.split(normalized):
        phrase=clean(part)
        if not phrase:
            continue
        count=len(nodes)
        if m:=re.fullmatch(r"(?:do not|don't|don’t) (.+?) until (.+)",phrase,re.I):
            pair,rule=gate(phrase,m[1],m[2])
        elif m:=re.fullmatch(r"(?:when|once) (.+?),\s*(.+)",phrase,re.I):
            pair,rule=gate(phrase,m[2],m[1])
        elif m:=re.fullmatch(r"(.+?) (?:only (?:when|after|once)|when|once) (.+)",phrase,re.I):
            pair,rule=gate(phrase,m[1],m[2])
        elif m:=re.fullmatch(r"(before|after) (.+?),\s*(.+)",phrase,re.I):
            left,right=(m[3],m[2]) if m[1].lower()=="before" else (m[2],m[3])
            if m[1].lower()=="after" and left.casefold() in lookup:
                pair,rule=gate(phrase,right,left)
            else:
                pair,rule=[add(left,phrase),add(right,phrase)],m[1].lower()
        elif m:=re.fullmatch(r"(.+?) (before|after|depends on) (.+)",phrase,re.I):
            left,right=(m[1],m[3]) if m[2].lower()=="before" else (m[3],m[1])
            if m[2].lower()!="before" and left.casefold() in lookup:
                pair,rule=gate(phrase,right,left)
            else:
                pair,rule=[add(left,phrase),add(right,phrase)],m[2].lower()
        else:
            if re.search(r"\b(?:after|before|then)\b",phrase,re.I):
                raise ValueError("Incomplete ordering instruction.")
            pair,rule=[add(phrase,phrase)],"sequence"
            if len(nodes)==count:
                raise ValueError("Give repeated actions distinct step names.")
        # Explicit cross-references can be out of order. Never add an edge back to
        # the start of an existing subgraph just because it is mentioned again.
        if tail and tail!=pair[0] and len(nodes)==count+len(pair):
            links.setdefault((tail,pair[0]),"sequence")
        if len(pair)==2:
            if pair[0]==pair[1]:
                raise ValueError("An action cannot depend on itself.")
            links[pair[0],pair[1]]=rule
        tail=pair[-1]
    return list(nodes.values()),links,guards


def compile_instructions(data, world=None, *, external=()):
    """No external effects. A node denotes a planned action that must be confirmed."""
    if isinstance(data,str):
        data={"instructions":data}
    if not isinstance(data,dict) or "instructions" not in data:
        return data,None
    if world is not None and world.actions and "catalog" not in data:
        from world_actions import compile_actions
        return compile_actions(world, data)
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
    if "catalog" in data:
        from procedure_catalog import match
        nodes,links,guards,unmatched=match(text,data["catalog"],conditions)
    else:
        nodes,links,guards=read_order(text,conditions)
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
    spec={k:v for k,v in data.items() if k not in ("instructions","catalog")}
    return dict(spec,steps=steps,goal=list(marks.values())),reading
