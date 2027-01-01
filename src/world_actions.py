"""Ground a learned token sequence in action schemas and current world entities."""
from copy import copy, deepcopy
from collections import defaultdict

from procedure_plan import Action, label
from tool_calls import NAME
from world_data import PROGRESS, PROCEDURE, Table, Unknown, identifier, view
from world_program import field
from action_semantics import overlapping_writes, schema as resolved_schema


class Clarify(ValueError):
    """No plan is committed when a learned instruction cannot be grounded."""
    def __init__(self, reason, **details):
        super().__init__(reason)
        self.reply = dict(source="grammar", status="clarify", answer=None, reason=reason, **details)


def register(raw):
    if not isinstance(raw, dict) or len(raw) > 64:
        raise ValueError("Supply up to 64 named action schemas.")
    rows = []
    for name, schema in raw.items():
        identifier(name)
        if not isinstance(schema, dict) or schema.keys() - {"parameters","requires","adds","removes","tool","scope"}:
            raise ValueError("Use parameters, requires, adds, removes and an optional tool.")
        if "scope" in schema and schema["scope"] not in ("arguments","learned"):
            raise ValueError("Use 'arguments' for a supplied boundary or 'learned' to infer one.")
        params = schema.get("parameters", [])
        if not isinstance(params, list) or len(params) > 8:
            raise ValueError("Use up to eight ordered parameters.")
        tool = schema.get("tool")
        if "tool" in schema and (not isinstance(tool, str) or not NAME.fullmatch(tool)):
            raise ValueError("Use a valid tool name.")
        slots = set()
        for p in params:
            if not isinstance(p, dict) or set(p) != {"name","from","field"}:
                raise ValueError("Bind each parameter to a name, collection and field.")
            slot = "$" + identifier(p["name"])
            source = identifier(p["from"])
            if slot in slots or source in PROGRESS or source in PROCEDURE:
                raise ValueError("Use distinct parameters independent of plan state.")
            slots.add(slot)
            rows.append(dict(action=name, relation="parameter", value=slot, collection=source,
                             field=field(p["field"]), tool=tool))
        rows.append(dict(action=name, relation="action", value=name, tool=tool))
        for relation in ("requires","adds","removes"):
            values = schema.get(relation, [])
            if not isinstance(values, list) or len(values) > 60:
                raise ValueError("Use a list of up to 60 facts.")
            for fact in values:
                if any(t.startswith("$") and t not in slots for t in label(fact).split()):
                    raise ValueError("Undeclared action parameter.")
                rows.append(dict(action=name, relation=relation, value=fact, tool=tool))
    return deepcopy(raw), Table.observe("action_rules", rows, "grammar/actions")


def vocabularies(world):
    """Expose only single-token values from declared sources as identity symbols."""
    vocab = {}
    for schema in world.actions.values():
        for p in schema.get("parameters", []):
            source = p["from"], p["field"]
            if source in vocab:
                continue
            values = vocab[source] = defaultdict(list)
            try:
                table = view(world, source[0])
            except Unknown:
                continue
            for row, proof in zip(table.rows, table.proof):
                token = row.get(source[1])
                if isinstance(token, str) and token.split() == [token] and len(token) <= 80:
                    values[token].append(proof)
    return vocab


def predict(world, text, vocab):
    if not isinstance(text, str) or not 1 <= len(text) <= 1200:
        raise ValueError("Use a short instruction.")
    book = copy(world.notebook)
    if not book.g:
        raise Clarify("Teach the grammar before using registered actions.")
    # Extend a temporary lexicon. A table row cannot redefine an operator or a taught word.
    book.g = copy(book.g)
    book.g.lex = book.g.lex.copy()
    operators = {s for pattern in book.g.programs for s in pattern if isinstance(s, str)}
    entities = {}
    for token in text.split():
        if token in book.g.lex or token in book.g.silent or token in operators or token in world.actions:
            continue
        if any(token in values for values in vocab.values()):
            entities[token] = (token,)
    book.g.lex.update(entities)
    prediction = book.predict(text)
    prediction.update(input=text, grounded=sorted(entities))
    if not prediction["known"]:
        missing = sorted(set(text.split()) - book.g.lex.keys() - operators - book.g.silent)
        raise Clarify("Need a demonstration or a known entity.", grammar=prediction, missing=missing)
    return prediction


def ground(world, verb, values, vocab, phrase="", prediction=None):
    """One binding path for a taught utterance and a goal-directed search."""
    schema = resolved_schema(world,verb)
    args,proof = {},[]
    for p,value in zip(schema.get("parameters",[]), values, strict=True):
        matches = vocab[p["from"],p["field"]].get(value, [])
        if len(matches)!=1:
            raise Clarify("An argument needs exactly one matching record.", grammar=prediction,
                          parameter=deepcopy(p), value=value, matches=len(matches))
        args[p["name"]]=value
        proof.extend(matches[0])
    if verb in world.models and len(set(values))!=len(values):
        raise Clarify("Learned argument roles need distinct values.",action=verb)
    if verb in world.models and (overlap:=overlapping_writes(world.models[verb],values)):
        raise Clarify("An argument overlaps a fixed object in the learned rule.",action=verb,
                      overlapping=overlap)
    slots={"$"+k:v for k,v in args.items()}
    name=label(" ".join([verb,*args.values()]))
    step={"name":name}
    for relation in ("requires","adds","removes"):
        step[relation]=[label(" ".join(slots.get(t,t) for t in fact.split()))
                        for fact in schema.get(relation,[])]
        if any(f.startswith("finished ") for f in step[relation]):
            raise ValueError("Completion facts are reserved.")
    Action.parse(step)
    node=dict(name=name,phrase=phrase[:320],rule="grammar" if prediction else "grounded",
              action=verb,arguments=args,tool=schema.get("tool"),proof=proof)
    return node,step


def contracts(world,nodes):
    return {name:deepcopy(resolved_schema(world,name))
            for name in sorted({n["action"] for n in nodes} & world.models.keys())}


def compile_goal(world,data):
    """Instantiate the requested operators over current unambiguous entity domains."""
    from itertools import product
    from math import prod
    if data.keys()-{"goal","initial","checks","use_actions","budget","replay"}:
        raise ValueError("Do not mix use_actions with explicit steps or instructions.")
    names=data["use_actions"]
    if (not isinstance(names,list) or not 1<=len(names)<=64 or
            len(set(map(identifier,names)))!=len(names)):
        raise ValueError("Select distinct registered action names.")
    vocab=vocabularies(world)
    nodes,steps=[],[]
    for name in names:
        schema=resolved_schema(world,name)
        domains=[]
        for p in schema.get("parameters",[]):
            items=vocab[p["from"],p["field"]]
            if not items or any(len(proof)!=1 for proof in items.values()):
                raise Clarify("Need an unambiguous argument domain.",action=name,parameter=deepcopy(p))
            domains.append(sorted(items))
        if prod(map(len,domains))+len(steps)>4096:
            raise ValueError("Too many ground actions. Narrow the argument domains.")
        for values in product(*domains):
            if name in world.models and len(set(values))!=len(values):
                continue
            node,step=ground(world,name,values,vocab)
            nodes.append(node)
            steps.append(step)
    spec={k:v for k,v in data.items() if k!="use_actions"}
    return dict(spec,steps=steps),dict(nodes=nodes,links=[],unmatched=[],contracts=contracts(world,nodes))



def compile_actions(world, data):
    """The learner supplies action order and arguments. No English phrase parser is used."""
    if data.keys() - {"instructions","checks","initial","replay","budget"}:
        raise ValueError("Use a learned instruction with optional facts, checks, replay or budget.")
    vocab = vocabularies(world)
    prediction = predict(world, data["instructions"], vocab)
    tokens = prediction["answer"].split()
    nodes, edges, steps, marks = [], [], [], []
    seen = set()
    i = 0
    while i < len(tokens):
        verb = tokens[i]
        i += 1
        if verb not in world.actions:
            raise Clarify("Unknown action in the learned output.", grammar=prediction, missing=[verb])
        arity=len(world.actions[verb].get("parameters",[]))
        values=tokens[i:i+arity]
        i+=arity
        values.extend([None]*(arity-len(values)))
        node,step=ground(world,verb,values,vocab,data["instructions"],prediction)
        name=node["name"]
        if name in seen or len(seen)>=32:
            raise Clarify("Use at most 32 distinct grounded actions.", grammar=prediction)
        seen.add(name)
        if nodes:
            edges.append(dict(source=nodes[-1]["name"],target=name,rule="grammar"))
            step["requires"].append(marks[-1])
        marks.append("finished "+str(len(nodes)+1))
        step["adds"].append(marks[-1])
        steps.append(step)
        nodes.append(node)
    if not steps:
        raise Clarify("No learned actions.", grammar=prediction)
    if set(marks).intersection(data.get("initial", [])) or set(marks).intersection(data.get("checks", {})):
        raise ValueError("Completion facts are reserved.")
    spec = {k:v for k,v in data.items() if k != "instructions"}
    reading = dict(grammar=prediction, nodes=nodes, links=edges, unmatched=[],
                   guards={s["name"]:s["requires"] for s in steps})
    if bound:=contracts(world,nodes):
        reading["contracts"]=bound
    return dict(spec, steps=steps, goal=marks), reading
