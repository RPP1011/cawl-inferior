"""Replay a verified language turn with one learned rule withheld at a time."""
from copy import copy
import json

from rulelab.execution import Execution
from rulelab.inspection import inspect_rules, projection
from rulelab.interpreter import interpret
from world_data import RULE_AUDIT, Table, scalar


MAX_CASES = 16
MAX_RULES = 16


def replay(session,world,steps,without=None):
    # The regular bind/resolve pair already isolates request-local observations.
    # Keep its plan, chat trace and verification off the publishing session too.
    scratch = copy(session)
    notebook = steps[0].op=='notebook'
    scratch.world = copy(world)
    if notebook:
        if world.notebook.g is None:
            raise ValueError('Teach the notebook before explaining a command.')
        book = scratch.world.notebook = copy(world.notebook)
        grammar = book.g = copy(book.g)
        # A notebook can use arbitrary markers, including punctuation. Use
        # revision-local ordinals instead of concatenating user tokens.
        grammar.ids = {p:f'notebook.{i}' for i,p in enumerate(grammar.programs)}
        grammar.programs = {p:v for p,v in grammar.programs.items() if grammar.ids[p]!=without}
        grammar.lessons = [(f'/rules/{i}',x,y) for i,(x,y) in enumerate(book.examples)]
    scratch.chat = copy(session.chat)
    with inspect_rules(without=without,record=without is None) as audit:
        result = Execution(scratch,audit=audit).run(steps)
        if notebook and audit.record:
            for step in result['trace']:
                projection(audit,'notebook',grammar,step['pattern'],
                           steps[0].args['run'].split(),step['emits'],key=grammar.ids[step['pattern']])
    if audit.overflow or len(audit.catalog)>MAX_RULES:
        raise ValueError('Too many learned rule applications to explain. Use a shorter question.')
    return result,scratch.last_plan,audit


def combine(history,rows):
    """Evict whole questions together with their orphaned rules and demonstrations."""
    data = {name:list(t.rows)+rows[name] for name,t in history.items()} if history else rows
    for first in range(max(0,len(data['rule_cases'])-MAX_CASES),len(data['rule_cases'])):
        cases = data['rule_cases'][first:]
        start = cases[0]['case']
        kept = dict(rule_cases=cases)
        for name in ('rule_effects','rule_applications'):
            kept[name] = [r for r in data[name] if r['case']>=start]
        active = {r['rule'] for r in kept['rule_effects']}
        for name in ('rule_catalog','rule_examples'):
            # Each family has a single frozen grammar in this revision.
            kept[name] = [r for r in data[name] if r['rule'] in active]
        try:
            return {name:Table.observe(name,kept[name],'rulelab/inspection') for name in RULE_AUDIT}
        except ValueError:
            if len(cases)==1:
                raise


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)


def answer(result):
    value = result['answer']
    return value if scalar(value) else encode(value)


def explain(session,world,data):
    steps = interpret(world,data)
    if [s.op for s in steps]==['bind','resolve']:
        text,choices = steps[0].args.text,steps[0].args.choices
    elif [s.op for s in steps]==['notebook'] and set(data)=={'run'}:
        text,choices = data['run'],()
    else:
        raise ValueError('Only language questions and notebook runs support rule inspection.')
    options = encode(choices)
    if len(options)>512:
        raise ValueError('Use shorter choices for rule inspection.')
    result,plan,audit = replay(session,world,steps)
    history = world.rule_audit
    case = history['rule_cases'].rows[-1]['case']+1 if history else 1
    question = dict(case=case,text=text,options=options,route=plan[-1].get('route','notebook'),
                    answer=answer(result),reason=result.get('reason',''))
    effects = []
    for row in audit.catalog:
        rule = row['rule']
        other,other_plan,_ = replay(session,world,steps,without=rule)
        # Preserve distinct wire values such as zero, false, and "0".
        changed = encode(result['answer'])!=encode(other['answer'])
        effects.append(dict(case=case,rule=rule,answer=question['answer'],alternative=answer(other),
                            changed=changed,route=other_plan[-1].get('route','notebook'),reason=other.get('reason','')))
    known = {row['rule'] for row in history['rule_catalog'].rows} if history else set()
    rows = dict(rule_cases=[question],rule_effects=effects,
                rule_catalog=[r for r in audit.catalog if r['rule'] not in known],
                rule_examples=[r for r in audit.examples if r['rule'] not in known],
                rule_applications=[dict(r,case=case,step=i) for i,r in enumerate(audit.applications,1)])
    state = copy(world)
    state.rule_audit = combine(history,rows)
    if state.last and state.last.get('program',{}).get('from') in RULE_AUDIT:
        state.last = None
    summary = dict(case=case,revision=state.revision,plan=plan,applications=len(audit.applications),
                   effects=effects,collections=RULE_AUDIT)
    return state,dict(result,explanation=summary)
