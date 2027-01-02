"""Full public MMLU test split, zero demonstrations. Never feed labels to Cawl."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

DIGEST = '74a41822ce7d3def56e1682f958469c04642a5336a5ce912fa375fdb90fb25d7'


def grade(reply, choices, gold):
    if 'error' in reply:
        return 'error'
    index = reply.get('index')
    if index is None and reply.get('answer') is None:
        return 'abstain'
    if (type(index) is not int or not 0 <= index < len(choices)
            or reply.get('answer') != choices[index]):
        return 'invalid'
    return 'correct' if index == gold else 'wrong'


def evaluate(path, command):
    import duckdb
    if sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('Expected the pinned cais/mmlu all test parquet.')
    rows = duckdb.read_parquet(str(path)).project('question, choices, answer, subject').fetchall()
    requests = ''.join(json.dumps(dict(reset=True, question=q, options=options))+'\n'
                       for q, options, _, _ in rows)
    output = subprocess.run([*command, '--trace-plan'], input=requests, text=True,
                            stdout=subprocess.PIPE, check=True)
    outcomes, routes, subjects = Counter(), Counter(), {}
    predictions = sha256()
    for line, (_, choices, gold, subject) in zip(output.stdout.splitlines(), rows, strict=True):
        data = json.loads(line)
        reply, plan = data['response'], data['plan']
        route = plan[-1].get('route', plan[-1]['op']) if plan else 'error'
        outcome = grade(reply, choices, gold)
        outcomes[outcome] += 1
        routes[route] += 1
        subjects.setdefault(subject, Counter())[outcome] += 1
        predictions.update((json.dumps([reply.get('index'), route, outcome])+'\n').encode())
    return dict(dataset_sha256=DIGEST, predictions_sha256=predictions.hexdigest(),
                count=len(rows), accuracy=outcomes['correct']/len(rows),
                outcomes=outcomes, routes=routes, subjects=subjects)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parquet', type=Path)
    parser.add_argument('--cli', help='Path to an installed cawl command, defaults to this checkout.')
    args = parser.parse_args()
    command = [args.cli] if args.cli else [
        sys.executable, '-BS', str(Path(__file__).resolve().parents[1]/'src'/'solve.py')]
    print(json.dumps(evaluate(args.parquet, command), indent=2, sort_keys=True))
