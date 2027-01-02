"""Local OCRBench and InfoVQA diagnostics using Cawl's existing OCR scene reader."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / 'benchmarks' / 'lfm2-vl'
MATH = 'Handwritten Mathematical Expression Recognition'


def files(protocol, folder, download):
    for name, digest in protocol['files'].items():
        path = folder / Path(name).name
        if download and not path.exists():
            url = 'https://huggingface.co/datasets/{dataset}/resolve/{revision}/'.format(**protocol)
            with urlopen(url + name, timeout=120) as stream:
                raw = stream.read()
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f'Incorrect download for {name}')
            path.write_bytes(raw)
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Incorrect file for {name}')
        yield str(path)


def scenes(db, paths, cache, workers):
    """The host sees pixels only. Repeated images share one scene by content hash."""
    import cv2
    from vision import decode
    from diagram_readers import labels
    cv2.setNumThreads(1)
    seen = {}

    def read(item):
        key, raw = item
        path = cache / key if cache else None
        if path and path.exists():
            return json.loads(path.read_text())
        try:
            scene = labels(decode(raw))
        except (ValueError, cv2.error, subprocess.SubprocessError) as exc:
            return {'error': type(exc).__name__}
        if path:
            path.write_text(json.dumps(scene))
        return scene

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for path in paths:
            rows = db.execute('select image.bytes, question from read_parquet(?)', [path])
            while chunk := rows.fetchmany(64):
                batch, requests = {}, []
                for raw, text in chunk:
                    key = sha256(raw).hexdigest()
                    if key not in seen:
                        batch[key] = raw
                    requests.append((key, text))
                seen.update(zip(batch, pool.map(read, batch.items()), strict=True))
                for key, text in requests:
                    yield key, text, seen[key]


def infer(inputs, command):
    """Submit the actual scene and an empty-scene control as independent turns."""
    requests = []
    for _, text, scene in inputs:
        for observation in (scene, dict(origin='ocr', instances=[])):
            if 'error' not in observation:
                requests.append(json.dumps(dict(reset=True, world=dict(scene=observation, question=text))))
    proc = subprocess.run([*command, '--trace-plan'], input='\n'.join(requests)+'\n', text=True,
                          stdout=subprocess.PIPE, check=True)
    lines = proc.stdout.splitlines()
    if len(lines) != len(requests):
        raise ValueError('Incomplete JSONL replies.')
    replies = iter(lines)

    def prediction():
        turn = json.loads(next(replies))
        result = turn['response']
        if 'error' in result:
            return 'solver_error', None
        step = turn['plan'][-1]
        return step.get('route', step['op']), result['answer']

    return [(('reader_error', None) if 'error' in scene else prediction(), prediction())
            for _, _, scene in inputs]


def similarity(target, prediction):
    """VLMEvalKit ANLS, with its original-length denominator and inclusive threshold."""
    a, b = (' '.join(s.lower().split()) for s in (target, prediction))
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        old, row = row, [i]
        for j, y in enumerate(b, 1):
            row.append(min(old[j]+1, row[-1]+1, old[j-1]+(x != y)))
    size = max(len(target.upper()), len(prediction.upper()))
    score = 1 - row[-1]/size if size else 1
    return score if score >= .5 else 0


def grade(category, references, answer):
    if answer is None:
        return 0
    if category is None:
        return max(similarity(ref, str(answer)) for ref in references)

    def normalize(s):
        s = s.strip().replace('\n', ' ')
        return s.replace(' ', '') if category == MATH else s.lower()

    return int(any(normalize(ref) in normalize(str(answer)) for ref in references))


def evaluate(inputs, predictions, targets):
    outcomes, routes, groups = Counter(), Counter(), {}
    control, reader = Counter(), Counter()
    images = set()
    scene_digest, reply_digest = sha256(), sha256()
    points = empty_points = 0
    for (key, _, scene), ((route, answer), (empty_route, empty)), (category, refs) in zip(
            inputs, predictions, targets, strict=True):
        images.add(key)
        routes[route] += 1
        score = grade(category, refs, answer)
        points += score
        empty_points += grade(category, refs, empty)
        outcome = (route if route.endswith('_error') else 'abstained' if answer is None else
                   'credited' if score else 'wrong')
        outcomes[outcome] += 1
        group = groups.setdefault(category or 'InfographicVQA', Counter())
        group[outcome] += 1
        control['answered'] += int(empty is not None)
        control['errors'] += int(empty_route.endswith('_error'))
        control['different_answer'] += int(answer != empty)
        lines = [obj['concept'].lower() for obj in scene.get('instances', [])]
        reader['errors'] += int('error' in scene)
        reader['nonempty'] += int(bool(lines))
        reader['truncated'] += int(scene.get('truncated', False))
        # Post-hoc diagnostic only. A printed substring need not be the requested field.
        hit = any(ref.strip() and ref.strip().lower() in line for ref in refs for line in lines)
        reader['reference_substring'] += int(hit)
        group['reference_substring'] += int(hit)
        scene_digest.update((json.dumps([key, scene], sort_keys=True)+'\n').encode())
        reply_digest.update((json.dumps([route, answer, empty_route, empty])+'\n').encode())
    return dict(count=len(inputs), images=len(images), outcomes=outcomes, routes=routes,
                points=points, reader_by_question=reader, groups=groups,
                empty_scene=dict(control, points=empty_points), predictions_sha256=reply_digest.hexdigest(),
                scenes_sha256=scene_digest.hexdigest())


def run(args):
    import duckdb
    path = RECORDS / f'ocr-{args.dataset}-protocol.json'
    protocol = json.loads(path.read_text())
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.cache:
        args.cache.mkdir(parents=True, exist_ok=True)
    paths = list(files(protocol, args.folder, args.download))
    db = duckdb.connect(config={'threads': 1, 'memory_limit': '1GB'})
    inputs = list(scenes(db, paths, args.cache, args.workers))
    if len(inputs) != protocol['expected']:
        raise ValueError('Unexpected split size.')
    command = [args.cli] if args.cli else [sys.executable, '-BS', str(ROOT / 'src' / 'solve.py')]
    predictions = infer(inputs, command)
    # Read the labels only after both sets of predictions are frozen.
    fields = 'question_type, answer' if args.dataset == 'ocrbench' else 'NULL, answers'
    targets = [row for f in paths for row in db.execute(
        f'select {fields} from read_parquet(?)', [f]).fetchall()]
    report = evaluate(inputs, predictions, targets)
    score = report['points']
    if protocol['unit'] == 'percent':
        score = 100 * score / len(inputs)
    return dict(report, score=score, unit=protocol['unit'], protocol_sha256=sha256(path.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', choices=['ocrbench', 'infovqa'])
    parser.add_argument('folder', type=Path, help='Local directory for the pinned Parquet shards.')
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--cache', type=Path, help='Private image cache. Use a fresh folder for a new reader.')
    parser.add_argument('--workers', choices=[1, 2], type=int, default=2)
    parser.add_argument('--cli', help='Path to an installed cawl command, defaults to this checkout.')
    print(json.dumps(run(parser.parse_args()), indent=2, sort_keys=True))
