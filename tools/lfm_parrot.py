"""Separate public Parrot translation probes for the existing Cawl image path."""
import argparse
import base64
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from lfm_vision import ROOT, Reader, digest, infer

PROTOCOL = ROOT/'benchmarks/lfm2-vl/parrot-protocol.json'


def question_options(row):
    question = row['question']
    hint = row.get('hint')
    if hint and hint != 'nan':
        question = hint+'\n'+question
    keys = ''.join(k for k in 'ABCDE' if row.get(k) and row[k] != 'nan')
    if len(keys) < 2 or keys != 'ABCDE'[:len(keys)]:
        raise ValueError('Expected contiguous Parrot choices.')
    return question, [row[k] for k in keys]


def evaluate(path, spec, reader):
    if digest(path) != spec['sha256']:
        raise ValueError(f'Unexpected digest for {path.name}')
    frames, routes, outcomes, splits = set(), Counter(), Counter(), Counter()
    decisions = hashlib.sha256()
    csv.field_size_limit(20_000_000)
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            question, choices = question_options(row)
            image = base64.b64decode(row['image'])
            frames.add(hashlib.sha256(image).digest())
            value, route = infer(reader, [image], question, choices)
            if row['answer'] not in list('ABCDE'[:len(choices)]):
                raise ValueError('Unexpected answer key')
            truth = row[row['answer']]
            result = 'abstain' if value is None else 'correct' if value == truth else 'wrong'
            outcomes[result] += 1
            routes[route] += 1
            splits[row['split']] += 1
            decisions.update((json.dumps([value, route, result])+'\n').encode())
    return dict(count=outcomes.total(), distinct_images=len(frames), splits=splits,
                outcomes=outcomes, routes=routes, decisions_sha256=decisions.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True, help='Folder with the six pinned TSV files')
    parser.add_argument('--cache', type=Path, required=True, help='Private NanoDet scene cache')
    parser.add_argument('--model', type=Path, default=ROOT/'data/nanodet.onnx')
    parser.add_argument('targets', nargs='*')
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL.read_text())
    if set(args.targets)-{s['id'] for s in protocol['files']}:
        parser.error('Unknown target')
    reader = Reader(args.model, args.cache)
    for spec in protocol['files']:
        name = spec['id']
        if args.targets and name not in args.targets:
            continue
        result = evaluate(args.data/Path(spec['path']).name, spec, reader)
        print(json.dumps({name:result}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
