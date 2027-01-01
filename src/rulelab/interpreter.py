"""Translate (input, current world) into data-only operations. Never execute a step here."""
from dataclasses import dataclass
import re

from compositional_code import infer_header
from spatial import _name
from world_data import RESERVED
from world_program import parse_question


@dataclass(frozen=True)
class Query:
    op: str
    args: object = None


@dataclass(frozen=True)
class Mutation:
    op: str
    args: object = None


def describe(steps):
    return [dict(kind='query' if isinstance(s,Query) else 'mutation',op=s.op) for s in steps]


def world_steps(data):
    if not isinstance(data, dict) or not data or data.keys() - {
            "clear", "scene", "facts", "question", "run", "start", "inspect", "options",
            "observe", "collection", "program", "save", "expect", "python", "learn", "source", "knowledge", "library",
            "actions","transitions","action_model","action_scope","hypotheses","predict_action","watch","raw",
            "interventions","broadcasts","relation","contrasts","html","vocabulary","phrases"}:
        raise ValueError("Unsupported world request.")
    if ("run" in data and "question" in data) or ("start" in data and "run" not in data):
        raise ValueError("Use a question or a learned command with an optional start.")
    for field in ("clear", "inspect", "python"):
        if field in data and data[field] is not True:
            raise ValueError(f"Use true for {field}.")
    command = {k: data[k] for k in ("question", "run", "start") if k in data}
    if any(not isinstance(v, str) or not v.strip() or len(v) > 1200 for v in command.values()):
        raise ValueError("Use short nonempty world commands.")
    if "options" in data:
        options = data["options"]
        if "question" not in command or not isinstance(options, list) or not 2 <= len(options) <= 36:
            raise ValueError("Supply 2 to 36 choices with a question.")
        command["options"] = tuple(_name(o) for o in options)
    if sum((bool(command), "inspect" in data, "collection" in data, "program" in data, "relation" in data,
            "learn" in data, "action_model" in data, "action_scope" in data, "vocabulary" in data,
            "phrases" in data,
            "hypotheses" in data, "predict_action" in data)) > 1:
        raise ValueError("Use one world query at a time.")
    controls = {k: data[k] for k in ("save", "expect", "python") if k in data}
    if controls and (not ("program" in data or ("learn" in data and "python" not in data))
                     or any(v is None for v in controls.values())):
        raise ValueError("Supply program controls with a program.")
    if isinstance(data.get('scene'),str):
        # Do not apply any of the accompanying observations until the tool returns.
        return (Query('inspect_asset',data),)
    if 'scene' in data and not isinstance(data['scene'],dict):
        raise ValueError('Expected scene geometry or an asset ID.')
    steps = []
    updates = {k:v for k,v in data.items() if k in UPDATES}
    if updates:
        steps.append(Mutation('observe',updates))
    if command:
        steps.append(Query('question',command))
    elif 'program' in data:
        steps.extend(program_steps(data['program'],controls))
    elif 'learn' in data:
        steps.append(Mutation('learn',(data['learn'],controls)))
    else:
        for name in ('relation','inspect','collection','hypotheses','predict_action','action_scope','action_model'):
            if name in data:
                steps.append(Query(name,data[name]))
        for name in ('phrases','vocabulary'):
            if name in data:
                steps.append(Mutation(name,data[name]))
    return tuple(steps)


UPDATES = frozenset('clear scene facts observe source knowledge library actions transitions watch raw '
                    'interventions broadcasts contrasts html'.split())
HEADER = re.compile(r'(?m)^\s*def\s+\w+\s*\(')


def program_steps(program,controls):
    # The computed answer is an observation too. Keep the read separate from
    # saving the program and publishing the result as the last computation.
    return Query('program',(program,controls)),Mutation('remember')


def python_request(text):
    parsed = []
    if not HEADER.search(text) and ('assert' in text or '>>>' in text):
        text = infer_header(text,parsed_out=parsed)
    if HEADER.search(text):
        return text,parsed[0] if parsed else None


def text_steps(world,data):
    passes,law,beam = data.get('passes',0),data.get('invariant'),data.get('beam')
    if beam is not None and (type(beam) is not int or not 1<=beam<=16 or not passes):
        raise ValueError("Use a beam of 1 to 16 programs with a positive pass count.")
    if (type(passes) is not int or not 0<=passes<=8 or
            law not in (None,'permutation','prefix','additive') or (law and not passes)):
        raise ValueError("Use 1 to 8 synthesis passes with an optional sequence invariant.")
    text = data['text']
    if not isinstance(text,str):
        raise ValueError("Expected a text request.")
    if 1<=len(text)<=1200:
        if world.plans:
            from action_grammar import progress_intent
            if match:=progress_intent(world,text):
                return (Query('progress',(text,match)),)
        try:
            plan = parse_question(text)
        except ValueError:
            plan = None
        if plan and (plan.source in world.tables or plan.source in RESERVED):
            return program_steps(plan,{})
    t = text.strip()
    if 0<len(t)<=10000 and (request:=python_request(t)):
        config = dict(passes=passes,law=law,beam=beam)
        return (Query('synthesize',(t,*request,config)),Mutation('record_synthesis'))
    if (world.facts or world.scene) and len(text)<=1200 and t.endswith('?'):
        return (Query('question',dict(question=text)),Query('chat_if_unknown',text))
    return (Query('chat',text),)


def interpret(world,data):
    """Return the operations in execution order. Only the host handles tools and resets."""
    if 'world' in data:
        if data.keys()-{'world','reset'}:
            raise ValueError("Put scene, facts and question inside world.")
        return world_steps(data['world'])
    if any(k in data for k in ('pool','reply','teach','run','stories','assignment','select','explain')):
        if 'teach' in data and 'run' in data and not data.keys() & {'pool','reply'}:
            return (Mutation('notebook',{k:v for k,v in data.items() if k!='run'}),
                    Query('run_if_accepted',data['run']))
        kind = Mutation if data.keys() & {'pool','reply','teach','stories'} else Query
        return (kind('notebook',data),)
    if 'understand' in data:
        return (Query('understand',data['understand']),)
    if 'story' in data:
        return (Query('story',data),)
    if 'teach_action' in data:
        return (Query('teach_action',data),)
    if 'text' in data:
        return text_steps(world,data)
    return ()
