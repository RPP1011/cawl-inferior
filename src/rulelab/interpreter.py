"""Translate (input, current world) into data-only operations. Never execute a step here."""
from dataclasses import dataclass
import ast
import json
import re

from rulelab.python import infer_header, literal, name_words
from rulelab.relational.algebra import common, shape
from rulelab.language.reading import pair, read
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


def world_steps(world,data):
    if not isinstance(data, dict) or not data or data.keys() - {
            "clear", "scene", "facts", "question", "run", "start", "inspect", "options",
            "observe", "collection", "program", "save", "expect", "python", "learn", "source", "knowledge", "library",
            "actions","transitions","action_model","action_scope","hypotheses","predict_action","watch","raw",
            "interventions","broadcasts","relation","contrasts","html","vocabulary","phrases","explain"}:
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
            "phrases" in data, "explain" in data,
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
        # Notebook prediction is read-only. A learned command can therefore
        # produce the same program as an ordinary question before any write.
        grammar = None
        if 'run' in command:
            grammar = world.notebook.predict(command.pop('run'))
            if not grammar['known']:
                return (*steps,Query('unresolved',grammar))
            command['question'] = grammar['answer']
        if not command.keys() & {'start','options'}:
            try:
                program = parse_question(command['question'])
            except ValueError:
                program = None
            if program and (program.source in RESERVED or
                    not data.get('clear') and program.source in world.tables or
                    isinstance(data.get('observe'),dict) and program.source in data['observe']):
                return (*steps,*program_steps(program,controls,grammar))
        if 'start' in command:
            steps.append(Query('walk',(command,grammar)))
        else:
            steps.extend(language_steps(read(command['question'],'world',command.get('options',()),grammar)))
    elif 'explain' in data:
        spec = data['explain']
        if not isinstance(spec,dict) or set(spec) not in ({'text'},{'text','options'},{'run'}):
            raise ValueError('Explain a language question with optional choices or a notebook run.')
        prompt = spec.get('text',spec.get('run'))
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>512:
            raise ValueError('Use a short nonempty prompt for rule inspection.')
        request = (dict(question=prompt,options=spec['options']) if 'options' in spec else spec)
        steps.extend((Query('explain',request),Mutation('record_rules')))
    elif 'program' in data:
        steps.extend(program_steps(data['program'],controls))
    elif 'learn' in data:
        steps.append(Mutation('learn',(data['learn'],controls)))
    else:
        for name in ('relation','inspect','collection','hypotheses','predict_action','action_scope','action_model'):
            if name in data:
                steps.append(Query(name,data[name]))
                if name=='relation' and isinstance(data[name],dict) and 'examples' in data[name]:
                    steps.append(Mutation('record_relation'))
        for name in ('phrases','vocabulary'):
            if name in data:
                steps.append(Mutation(name,data[name]))
    return tuple(steps)


UPDATES = frozenset('clear scene facts observe source knowledge library actions transitions watch raw '
                    'interventions broadcasts contrasts html'.split())
HEADER = re.compile(r'(?m)^\s*def\s+\w+\s*\(')


def program_steps(program,controls,grammar=None):
    # The computed answer is an observation too. Keep the read separate from
    # saving the program and publishing the result as the last computation.
    return Query('program',(program,controls,grammar)),Mutation('remember')


def python_request(text):
    parsed = []
    if not HEADER.search(text) and ('assert' in text or '>>>' in text):
        text = infer_header(text,parsed_out=parsed)
    if HEADER.search(text):
        return text,parsed[0] if parsed else None


def answer_probe(world,parsed):
    """Join a labeled probe to the current goal using only published observations."""
    goals = world.tables.get('synthesis_goals')
    if not parsed or not goals or not goals.rows or len(parsed[5])!=1:
        return parsed
    goal = goals.rows[0]
    name = parsed[0]
    if goal.get('function')!=name or 'signature' not in goal:
        return parsed
    probe, = parsed[5]
    votes = world.tables['synthesis_disagreements'].rows
    if not votes or repr(probe[0])!=votes[0]['inputs']:
        return parsed
    def observation(value):
        return literal(ast.parse(value,mode='eval').body)
    previous = [(observation(row['inputs']),observation(row['expected']))
                for row in world.tables['synthesis_examples'].rows]
    if not common(shape(y) for _,y in previous).accepts(shape(probe[1])):
        raise ValueError('The probe answer must have the requested result type.')
    params,header,types,out_type = json.loads(goal['signature'])
    instruction = world.tables['synthesis_intent'].rows[0]['instruction']
    return name,params,header,types,name_words(name)+' '+instruction,[*previous,probe],out_type


def language_steps(request):
    return Query('bind',request), Query('resolve')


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
        if t.startswith('assert ') and len(t.splitlines())==1:
            request = request[0],answer_probe(world,request[1])
        config = dict(passes=passes,law=law,beam=beam)
        return (Query('synthesize',(t,*request,config)),Mutation('record_synthesis'))
    return language_steps(read(text))


def interpret(world,data):
    """Return the operations in execution order, including host continuations."""
    if 'context' in data:
        return (Mutation('context',data),)
    if 'tool_call_id' in data or data.get('role')=='tool':
        return (Mutation('receive',data),)
    if 'remember' in data and 'tools' not in data:
        raise ValueError('Use remember with a tool request.')
    if 'terminal' in data:
        if data.keys()-{'terminal','reset','discover'} or type(data.get('discover',False)) is not bool:
            raise ValueError('Use terminal independently of other requests.')
        return (Mutation('terminal',data),)
    if 'tools' in data:
        if (data.keys()-{'text','tools','reset','remember','discover'}
                or type(data.get('discover',False)) is not bool
                or ('remember' in data and data.get('discover'))):
            raise ValueError('Offer tools with a text request only.')
        steps = text_steps(world,data)
        if steps[0].op=='bind':
            # An offered tool must compete with the very same grounded reading.
            return steps[0],Query('resolve',data)
        return steps
    # These existing requests are single operations. A named plan can also
    # be inspected without advancing it or requesting a new observation.
    for key in ('wiki','plan','procedure','reproduce','teach_operator','experiment','repair'):
        if key not in data:
            continue
        if data.keys()-{key,'reset'}:
            raise ValueError(f'Use {key} independently of other requests.')
        spec = data[key]
        if key=='plan' and (isinstance(spec,str) or isinstance(spec,dict) and
                spec.keys() <= {'name','status','history','gather','evidence'}):
            return (Query('plan',spec),)
        return (Mutation(key,spec),)
    if 'world' in data:
        if data.keys()-{'world','reset'}:
            raise ValueError("Put scene, facts and question inside world.")
        return world_steps(world,data['world'])
    if 'scene' in data:
        return (Query('scene',data),)
    if any(k in data for k in ('pool','reply','teach','run','stories','assignment','select','explain')):
        if 'teach' in data and 'run' in data and not data.keys() & {'pool','reply'}:
            return (Mutation('notebook',{k:v for k,v in data.items() if k!='run'}),
                    Query('run_if_accepted',data['run']))
        kind = Mutation if data.keys() & {'pool','reply','teach','stories'} else Query
        return (kind('notebook',data),)
    if 'compare' in data:
        if data.keys()-{'compare','reset'}:
            raise ValueError('Use compare independently.')
        return language_steps(pair(data['compare']))
    if 'understand' in data:
        return language_steps(read(data['understand'],'understand'))
    if 'story' in data:
        return (Query('story',data),)
    if 'teach_action' in data:
        return (Query('teach_action',data),)
    if 'text' in data:
        return text_steps(world,data)
    if 'examples' in data:
        return (Query('examples',data),)
    if 'options' in data:
        return language_steps(read(data['question'],'options',data['options']))
    return (Query('reset'),) if data.get('reset') else ()
