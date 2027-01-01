"""Use the procedure grammar with a vocabulary induced from offered actions."""
from action_grammar import clauses, folded, tokens, taught
from world_actions import Clarify
from offered_words import fit, terms, rank, aliases
from procedure_plan import label


def types(items):
    if not isinstance(items,list) or len(items)>32:
        raise ValueError("Supply short lists of input and output types.")
    return tuple(label(s).casefold() for s in items)


def entries(catalog):
    if not isinstance(catalog,list) or not 1<=len(catalog)<=128:
        raise ValueError("Expected 1 to 128 offered actions.")
    for entry in catalog:
        if not isinstance(entry,dict) or entry.keys()-{"name","description","inputs","outputs"}:
            raise ValueError("Use name, description and optional inputs and outputs.")
        desc=entry.get("description","")
        if not isinstance(desc,str) or len(desc)>3000:
            raise ValueError("Use a short action description.")
        yield (label(entry.get("name")),desc,types(entry.get("inputs",[])),types(entry.get("outputs",[])))



def match(text,catalog,conditions,world=None):
    entries_by_name={}
    for name,description,inputs,outputs in entries(catalog):
        if name in entries_by_name:
            raise ValueError("Use unique action names.")
        entries_by_name[name]=(description,inputs,outputs)
    if conditions:
        raise ValueError("Use measured conditions with registered action schemas.")
    if {"not","never","don't","unless","except","without","instead","otherwise","if","until"} & set(tokens(folded(text))):
        raise ValueError("Resolve negative or conditional instructions first.")
    lex=aliases(world)
    model=fit(tuple((n,d[0]) for n,d in entries_by_name.items()),lex)
    context=terms(text,lex)
    nodes,links,unmatched={},{},[]
    for phrase,kind,parts,ordered,trace in clauses(text,catalog=True,world=world):
        if kind=="guard":
            raise ValueError("A guard needs an explicit condition.")
        for i,part in enumerate(parts):
            prediction=taught(world,part)
            if prediction:
                if not prediction["known"] or prediction["answer"] not in entries_by_name:
                    raise Clarify("The taught action needs a matching offer.",grammar=prediction)
                candidates=[(None,prediction["answer"],[part])]
            else:
                candidates=rank(part,model,context=context)
            if len(candidates)!=1:
                unmatched.append(part[:320])
                continue
            score,name,shared=candidates[0]
            if nodes and (ordered or i) and name not in nodes:
                links[next(reversed(nodes)),name]="explicit order"
            nodes.setdefault(name,dict(name=name,phrase=part[:320],rule="grammar" if prediction else "offered vocabulary",
                                      matched=shared,score=score,construction=trace,grammar=prediction))
    prior=[]
    for name in nodes:
        _,inputs,_=entries_by_name[name]
        for kind in inputs:
            source=next((p for p in reversed(prior) if kind in entries_by_name[p][2]),None)
            if source:
                links.setdefault((source,name),"input "+kind)
        if prior and not inputs:
            links.setdefault((prior[-1],name),"sequence")
        prior.append(name)
    return list(nodes.values()),links,{},unmatched
