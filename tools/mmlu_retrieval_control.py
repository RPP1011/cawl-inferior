"""Post-hoc retrieval control on one whole MMLU subject, with no inference changes."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from mmlu_diagnostic import DIGEST, grade
from solve import Session
import wiki


def norm(text):
    return ' '.join(str(text).casefold().split())


def match(candidate, options):
    if candidate is None:
        return None
    hits = [i for i, opt in enumerate(options) if norm(opt) == norm(candidate)]
    return hits[0] if len(hits) == 1 else None


def mentions(evidence, choices):
    text = '\n'.join(norm(e['body']) for e in evidence)
    return {i for i, choice in enumerate(choices)
            if norm(choice) and re.search(r'(?<!\w)'+re.escape(norm(choice))+r'(?!\w)', text)}


def trial(question, choices):
    """Use the public session API. Pass no choices to the retrieval tool."""
    session = Session()
    request = dict(question=question, options=choices)
    before = session.submit(request)
    try:
        lookup = session.submit(dict(wiki=dict(question=question)))
    except ValueError:
        return before, None, None
    after = session.submit(request)
    return before, lookup, after


def evaluate(path):
    import duckdb
    if sha256(path.read_bytes()).hexdigest() != DIGEST or not wiki.INDEX.is_file():
        raise ValueError('Use the pinned test file and local Simple English Wikipedia index.')
    rows = duckdb.read_parquet(str(path)).filter("subject='astronomy'").project('question,choices,answer')
    totals, base, explicit, after = (Counter() for _ in range(4))
    digest = sha256()
    for question, choices, gold in rows.fetchall():
        initial, lookup, repeated = trial(question, choices)
        base[grade(initial, choices, gold)] += 1
        if lookup is None:
            totals['lookup_errors'] += 1
            continue
        after[grade(repeated, choices, gold)] += 1
        totals['response_changed'] += int(initial != repeated)
        totals['with_evidence'] += int(bool(lookup['evidence']))
        totals['with_candidate'] += int(lookup['answer'] is not None)
        # Only inspect references once the ordinary and repeated predictions are final.
        hits = mentions(lookup['evidence'], choices)
        totals['reference_mentioned'] += int(gold in hits)
        totals['only_reference_mentioned'] += int(hits == {gold})
        totals['only_distractor_mentioned'] += int(len(hits) == 1 and gold not in hits)
        index = match(lookup['answer'], choices)
        explicit['no_unique_match' if index is None else 'correct' if index == gold else 'wrong'] += 1
        digest.update((json.dumps([initial.get('index'), index, repeated.get('index')])+'\n').encode())
    if base.total() != 152:
        raise ValueError('Unexpected astronomy split size.')
    return dict(count=base.total(), subject='astronomy', dataset_sha256=DIGEST, snapshot=wiki.ORIGIN,
                stats=totals, ordinary=base, lookup_candidate_only=explicit, repeated=after,
                selected_indices_sha256=digest.hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parquet', type=Path)
    print(json.dumps(evaluate(parser.parse_args().parquet), sort_keys=True, indent=2))
