"""Score local four-option questions, keeping all keys in the evaluator."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from mmlu_diagnostic import grade

ROOT = Path(__file__).resolve().parents[1]


def evaluate_choices(rows):
    request = ''.join(json.dumps(dict(reset=True, question=q, options=opts))+'\n'
                      for q, opts, _ in rows)
    result = subprocess.run([sys.executable, '-BS', str(ROOT/'src/solve.py'), '--trace-plan'],
                            input=request, text=True, stdout=subprocess.PIPE, check=True)
    outcomes, routes = Counter(), Counter()
    predictions = hashlib.sha256()
    for line, (_, choices, gold) in zip(result.stdout.splitlines(), rows, strict=True):
        data = json.loads(line)
        reply, plan = data['response'], data['plan']
        route = plan[-1].get('route', plan[-1]['op']) if plan else 'error'
        decision = grade(reply, choices, gold)
        outcomes[decision] += 1
        routes[route] += 1
        predictions.update((json.dumps([reply.get('index'), route, decision])+'\n').encode())
    return dict(predictions_sha256=predictions.hexdigest(), count=len(rows), outcomes=outcomes,
                accuracy=outcomes['correct']/len(rows), routes=routes)
