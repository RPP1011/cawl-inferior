"""Score Cawl on the seven OpenAI MMMLU test files used by Liquid. No demonstrations."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from lfm_run_choices import ROOT, evaluate_choices

PROTOCOL = ROOT/'benchmarks/lfm2-vl/run-mmmlu-protocol.json'


def cases(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            yield row['Question'], [row[k] for k in 'ABCD'], 'ABCD'.index(row['Answer'])


def evaluate(path, expected_digest):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected_digest:
        raise ValueError(f'Expected the pinned MMMLU file for {path.name}.')
    rows = list(cases(path))
    if len(rows) != 14042:
        raise ValueError('Expected the complete OpenAI MMMLU split for each language.')
    return dict(dataset_sha256=digest, **evaluate_choices(rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='Directory containing the mmlu_LOCALE.csv files')
    args = parser.parse_args()
    results = {}
    protocol = json.loads(PROTOCOL.read_text())
    for loc, digest in protocol['sha256'].items():
        results[loc] = evaluate(args.folder/f'mmlu_{loc}.csv', digest)
        print(loc, results[loc]['outcomes'], file=sys.stderr, flush=True)
    print(json.dumps(dict(dataset=protocol['dataset'], revision=protocol['revision'], languages=results,
                          accuracy=sum(r['accuracy'] for r in results.values())/len(results)), indent=2))
