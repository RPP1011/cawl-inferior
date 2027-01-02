"""Local diagnostic on the authors' GPQA Diamond release. Aggregate scores only."""
import argparse
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path
import random
import re
import zipfile

from lfm_run_choices import ROOT, evaluate_choices

BASE = ROOT/'benchmarks/lfm2-vl'


def questions(folder, protocol):
    archive = folder/protocol['archive']
    if hashlib.sha256(archive.read_bytes()).hexdigest() != protocol['sha256']:
        raise ValueError('Use the authors’ pinned release.')
    # The authors distribute the access instructions alongside the archive.
    notice = (folder/'README.md').read_bytes()
    password = re.search(br'with this password: `([^`]+)`', notice)
    if not password:
        raise ValueError('Supply the corresponding author README.')
    with zipfile.ZipFile(archive) as dataset, dataset.open(protocol['member'], pwd=password[1]) as data:
        for row in csv.DictReader(io.TextIOWrapper(data, encoding='utf-8-sig')):
            if all(row[key] == value for key, value in protocol['filter'].items()):
                yield row['Question'], [row['Correct Answer'], *(row[f'Incorrect Answer {i}'] for i in (1,2,3))]


def evaluate(folder, physics=False):
    name = 'run-gpqa-physics-protocol.json' if physics else 'run-gpqa-protocol.json'
    protocol = json.loads((BASE/name).read_text())
    orders = list(itertools.permutations(range(4)))
    rng = random.Random(0)
    rows = []
    for question, choices in questions(folder, protocol):
        for order in rng.sample(orders, 10):
            options = [choices[i] for i in order]
            rows.append((question, options, order.index(0)))
    if len(rows) != (860 if physics else 1980):
        raise ValueError('Expected the pinned split with ten permutations per question.')
    return dict(dataset_sha256=protocol['sha256'], items=len(rows)//10, **evaluate_choices(rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='Directory holding the original dataset.zip and README.md')
    parser.add_argument('--physics', action='store_true', help='Use the separate physics subset protocol.')
    args = parser.parse_args()
    print(json.dumps(evaluate(args.folder, args.physics), indent=2))
