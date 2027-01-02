"""Attribute failures in the pinned MMLU diagnostic without changing the solver."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from solve import Session
from rulelab.execution import Execution
from rulelab.interpreter import interpret
from rulelab.language import reading, records
from mmlu_diagnostic import DIGEST, grade


# These are Python function bodies, so a cached return will not register another call.
WATCH = {
    'reason.senses', 'reason.lookup', 'reason.choose', 'science.query', 'wiki.search',
    'rulelab.language.comparison.compare', 'concepts.memory.Memory.pair',
    'rulelab.language.reading.choose', 'rulelab.language.expressions.compile_request',
    'rulelab.language.events.narrative', 'rulelab.language.events.ledger',
    'rulelab.language.records.ground'
}


def profile(question, choices):
    seen = set()
    def count(frame, event, arg):
        if event=='call':
            name = frame.f_globals.get('__name__','')+'.'+frame.f_code.co_qualname
            if name in WATCH:
                seen.add(name)
    previous = sys.getprofile()
    try:
        sys.setprofile(count)
        data, bound = direct(question, choices)
    finally:
        sys.setprofile(previous)
    return data, bound, seen


def cli(inputs):
    """One transport pass, resetting the session for every item."""
    payload = ''.join(json.dumps(dict(reset=True, question=q, options=options))+'\n'
                      for q, options in inputs)
    run = subprocess.run([sys.executable, '-BS', str(ROOT/'src/solve.py'), '--trace-plan'],
                         input=payload, stdout=subprocess.PIPE, text=True, check=True)
    return [json.loads(line) for line in run.stdout.splitlines()]


def direct(question, options):
    """Fresh in-process execution exposes the actual bound programs before presentation."""
    session = Session()
    execution = Execution(session)
    steps = interpret(session.world, dict(question=question, options=options))
    reply = execution.run(steps)
    return dict(response=reply, plan=session.last_plan), execution.reading


def exception_sites(question, options, expected):
    """Record exception origins at the boundaries that convert them into abstentions."""
    boundaries = {f.__code__ for f in (reading.bind, reading.execute, records.ground)}
    sites = []

    def local(frame, event, arg):
        if event=='exception':
            kind, _, tb = arg
            while tb.tb_next:
                tb = tb.tb_next
            origin = tb.tb_frame
            sites.append(f"{origin.f_globals['__name__']}.{origin.f_code.co_qualname} {kind.__name__}")
        return local

    def watch(frame, event, arg):
        if frame.f_code in boundaries:
            frame.f_trace_lines = False
            return local

    previous = sys.gettrace()
    try:
        sys.settrace(watch)
        replay, _ = direct(question, options)
    finally:
        sys.settrace(previous)
    if replay != expected:
        raise ValueError('Tracing changed the decision.')
    return sites


def stage(bound, reply):
    if 'error' in reply:
        return 'error'
    if not bound.programs:
        return 'no_program'
    if 'index' in reply:
        return 'selected'
    if 'value' in reply:
        return 'unmatched_value'
    return 'no_supported_result'


def summarize(bound, reply):
    info = dict(route=bound.route, programs=len(bound.programs), operation=bound.operation,
                reason=reply.get('reason',''), stage=stage(bound,reply))
    proof = reply.get('derivation',{})
    if 'expression' in proof:
        info.update(expression=proof['expression'], value=reply.get('value'))
    if bound.route=='events':
        story, = bound.programs
        info.update(query=story.query, frames=[frame.op for frame in story.frames])
    if 'index' in reply:
        info['index'] = reply['index']
    return info


def control(question, choices, change):
    """Apply manual development interventions only after the original measurements."""
    if change=='prefix':
        return question.replace('Simplify ', 'Compute ', 1), choices
    if change=='minus':
        return question, [s.replace('−','-') for s in choices]
    if change=='notation':
        divisor = int(question.rstrip('?').split('/')[-1])
        def decimal(s):
            whole, rest = map(int, s.split(' remainder '))
            return str(whole + rest/divisor)
        return question, [decimal(s) for s in choices]
    if change=='provided_expression':
        # The experimenter supplies the relation. Do not count this as language understanding.
        left,right = re.findall(r'\d+',question)
        return f'{left} - {right} =', choices
    raise ValueError('Unknown development control.')


def inspect_case(question, choices):
    # For selected development cases only, retain the materialized participant
    # roles and counts. Discard source sentences and the private world.
    world = Session().world
    reading.bind(world,reading.read(question,'options',choices))
    return [dict(agent=report.scope.agent,predicate=report.scope.predicate,
                 quantities=[g.qty for g in report.groups]) for report in world.reports]


def audit(rows, *, wiki=False, selected=None):
    inputs = [(q,choices) for q,choices,_ in rows]
    rotated = [(q,choices[1:]+choices[:1]) for q,choices in inputs]
    original, shifted = cli(inputs), cli(rotated)
    outcomes, stages, reasons, exceptions, rotation = [Counter() for _ in range(5)]
    predictions = sha256()
    cases = {}
    # File offsets are for reporting and development interventions only.
    if selected is None:
        selected = {250:None,2084:'prefix',2087:'minus',2096:'notation',2112:None,2130:None,
                    2144:None,2302:'provided_expression',3449:None}
    calls = Counter(dict.fromkeys(WATCH,0))
    same = 0
    for i, ((q,choices,gold), wire, other) in enumerate(zip(rows,original,shifted,strict=True)):
        data, bound, seen = profile(q,choices)
        calls.update(seen)
        if json.dumps(data,sort_keys=True) != json.dumps(wire,sort_keys=True):
            raise ValueError(f'CLI and direct response or plan differ on row {i}.')
        reply = data['response']
        outcome = grade(reply, choices, gold)
        if outcome in ('correct','wrong') and choices.count(reply['answer'])==1:
            if (outcome=='correct') != (reply['answer']==choices[gold]):
                raise ValueError('Text and index grades differ.')
        outcomes[outcome] += 1
        phase = stage(bound,reply)
        stages[phase] += 1
        reasons[bound.route,len(bound.programs),bound.operation,reply.get('reason',''),outcome] += 1
        predictions.update((json.dumps([reply.get('index'),bound.route,outcome])+'\n').encode())
        if phase in ('no_program','no_supported_result') and bound.route!='unknown':
            exceptions.update(exception_sites(q,choices,data))
        moved = other['response']
        rotation[grade(moved,rotated[i][1],(gold-1)%len(choices))] += 1
        if (reply.get('answer')==moved.get('answer') and
                (reply.get('index') is None and moved.get('index') is None or
                 type(reply.get('index')) is int and moved.get('index')==(reply['index']-1)%len(choices))):
            same += 1
        if i in selected:
            cases[i] = dict(original=summarize(bound, reply),outcome=outcome,called=sorted(seen))
            if bound.route=='records':
                cases[i]['reports'] = inspect_case(q,choices)
    for i,change in selected.items():
        if not change:
            continue
        q,options,gold = rows[i]
        q,options = control(q,options,change)
        data,bound = direct(q,options)
        reply = data['response']
        cases[i].update(change=change,control=summarize(bound,reply),control_grade=grade(reply,options,gold))
    if wiki:
        question, options, _ = rows[250]
        reply = Session().submit(dict(wiki=dict(question=question)))
        cases[250]['separate_wiki_query'] = dict(
            answer=reply['answer'], appears_in_options=reply['answer'] in options,
            snapshot=reply['trace']['snapshot'],url=reply['evidence'][0]['url'] if reply['evidence'] else None)
    breakdown = [dict(route=r,programs=n,operation=op,reason=reason,outcome=outcome,count=count)
                 for (r,n,op,reason,outcome),count in sorted(reasons.items())]
    return dict(count=len(rows), predictions_sha256=predictions.hexdigest(),
                cli_direct_matches=len(rows), outcomes=outcomes, stages=stages, breakdown=breakdown,
                exception_origins=exceptions, left_rotation=dict(outcomes=rotation,consistent=same),
                requests_entering_function=calls,development_cases=cases)


def run(path, *, wiki=False):
    import duckdb
    if sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('Expected the pinned cais/mmlu all test parquet.')
    rows = duckdb.read_parquet(str(path)).project('question, choices, answer').fetchall()
    result = audit(rows,wiki=wiki)
    baseline = json.loads((ROOT/'benchmarks/lfm2-vl/mmlu-diagnostic.json').read_text())
    return dict(dataset_sha256=DIGEST,
                reproduces_baseline=result['predictions_sha256']==baseline['predictions_sha256'],
                **result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parquet',type=Path)
    parser.add_argument('--wiki',action='store_true',help='Also replay a separate Wikipedia control using data/wiki.db')
    args = parser.parse_args()
    print(json.dumps(run(args.parquet,wiki=args.wiki),sort_keys=True,indent=2))
