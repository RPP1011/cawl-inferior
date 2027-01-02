"""Probe Cawl's game generation with ordinary requests and isolated Python replays."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from solve import Session
from world_execution import Sandbox, validate

DATA = ROOT / 'benchmarks' / 'game_generation'
SEARCH = {
    'type': 'function',
    'function': {
        'name': 'search', 'description': 'Search a local encyclopedia by article title',
        'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}},
                       'required': ['query'], 'additionalProperties': False}
    }
}
HEADER = 'def play(commands: str) -> str:'
CONTRACT = ('Return "playing", "won", "lost" or "drawn" after processing commands in order. '
            'Stop when the game ends.')


def article(title):
    slug = title.lower().replace(' ', '_').replace('-', '_')
    return (DATA / (slug + '.txt')).read_text().strip()


def prompt(title):
    return f'Make a playable Python game called {title}.'


def turn(session, message):
    result = session.submit(message)
    return dict(source=result['source'], answer=result['answer'], plan=session.last_plan)


def lookup(session, text, articles):
    reply = session.submit(dict(text=text, tools=[SEARCH], discover=True))
    record = dict(text=text, source=reply['source'], plan=session.last_plan)
    if 'tool_calls' not in reply:
        record['answer'] = reply.get('answer')
        return record
    call, = reply['tool_calls']
    fn = call['function']
    record['call'] = fn
    args = json.loads(fn['arguments'])
    if fn['name'] != 'search' or set(args) != {'query'} or args['query'] not in articles:
        record['error'] = 'Unknown local article or unsupported call.'
        session.submit(dict(role='tool', tool_call_id=call['id'], error=record['error']))
        return record
    # The host only performs an exact local lookup and returns the requested text.
    result = session.submit(dict(role='tool', tool_call_id=call['id'], content=articles[args['query']]))
    record.update(response=result['source'], discovery=result.get('discovery'),
                  returned_article=args['query'], echoed=result['answer'] == articles[args['query']],
                  after_return=session.last_plan)
    return record


def replay(sandbox, source, name, tests):
    if sandbox is None:
        return {'status': 'skipped'}
    try:
        validate(source, name)
    except ValueError as exc:
        return dict(status='unsupported', error=str(exc))
    outcomes = []
    for value, expected in tests:
        result = sandbox.call(source, name, {'args': [value]})
        observed = {key: result[key] for key in ('error', 'value') if key in result}
        passed = 'value' in observed and type(observed['value']) is type(expected) and observed['value'] == expected
        outcomes.append(dict(input=value, observed=observed, expected=expected, passed=passed))
    return dict(status='executed', passed=sum(case['passed'] for case in outcomes), outcomes=outcomes)


def synthesis(session, text, sandbox, tests, name='play'):
    reply = session.submit({'text': text})
    trace = reply.get('trace', {})
    rulelab = trace.get('rulelab', {})
    record = dict(source=reply['source'], answer=reply['answer'], plan=session.last_plan,
                  route=rulelab.get('route'), examples=trace.get('examples'), chosen=trace.get('chosen'))
    if reply['source'] == 'code':
        record['replay'] = replay(sandbox, reply['answer'], name, tests)
    return record


def typed(title, body='', examples=None):
    lines = [prompt(title), CONTRACT]
    if body:
        lines.append(body)
    for moves, result in (examples or {}).items():
        lines.append(f'play("{moves}") == "{result}"')
    return HEADER + '\n    """' + '\n'.join(lines) + '\n"""'


def swap_keys(body, pair):
    """Change the two labels on control lines only, keeping the mechanics intact."""
    table = str.maketrans(pair, pair[::-1])
    lines = []
    for line in body.splitlines():
        key, _, rest = line.partition(' ')
        if key in tuple(pair) and rest.startswith(('moves ', 'selects ')):
            line = key.translate(table) + ' ' + rest
        lines.append(line)
    changed = '\n'.join(lines)
    if sum(a != b for a, b in zip(body.splitlines(), lines)) != 2:
        raise ValueError('Expected two remapped controls.')
    return changed


def probe(title, case, articles, sandbox):
    ask, body = prompt(title), articles[title]
    results = dict(request=turn(Session(), {'text': ask}),
                   inline=turn(Session(), {'text': ask + '\n' + body}),
                   offered=lookup(Session(), ask, articles))
    session = Session()
    results['guided'] = lookup(session, 'Search for ' + title, articles)
    world = session.world
    relations = world.tables.get('raw_relations')
    results['world'] = dict(facts=list(world.facts), models=sorted(world.models),
                            actions=sorted(world.actions), relations=list(relations.rows) if relations else [])
    results['after_lookup'] = turn(session, {'text': ask})
    # Try the independent declarative event reader without affecting any other arm.
    try:
        results['facts'] = Session().submit({'world': {'facts': body}})
    except ValueError as exc:
        results['facts'] = dict(error=str(exc))

    tests = list(case['tests'].items())
    changed = swap_keys(body, case['swap'])
    if not case['changes'].keys() <= case['tests'].keys() or case['tests'].keys() & case['examples'].keys():
        raise ValueError('Changes must target tests. Tests must be disjoint from examples.')
    remapped = list((case['tests'] | case['changes']).items())
    before, after = case['paraphrase']
    if body.count(before) != 1:
        raise ValueError('Expected one paraphrase target.')
    paraphrased = body.replace(before, after)
    results['typed_after_lookup'] = synthesis(session, typed(title), sandbox, tests)
    results['typed_article'] = synthesis(Session(), typed(title, body), sandbox, tests)
    results['typed_remapped'] = synthesis(Session(), typed(title, changed), sandbox, remapped)
    results['typed_paraphrase'] = synthesis(Session(), typed(title, paraphrased), sandbox, tests)
    results['typed_examples'] = synthesis(Session(), typed(title, body, case['examples']), sandbox, tests)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--infer-only', action='store_true', help='Skip isolated execution if Docker is unavailable.')
    args = parser.parse_args()
    cases = json.loads((DATA / 'cases.json').read_text())
    articles = {name: article(name) for name in cases}
    with (nullcontext() if args.infer_only else Sandbox()) as sandbox:
        positive = synthesis(Session(), 'def score(points: list[int]) -> int:\n'
                             '    """Return the sum of all the points."""', sandbox,
                             [([], 0), ([1, 2, 3], 6), ([2, -1], 1)], 'score')
        games = {name: probe(name, case, articles, sandbox) for name, case in cases.items()}
    print(json.dumps(dict(positive_control=positive, games=games), indent=2))


if __name__ == '__main__':
    main()
