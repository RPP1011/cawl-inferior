"""Run Cawl on public image splits. No language model or external judge required."""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from shutil import copyfileobj

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from solve import Session

FILES = ROOT/'benchmarks/lfm2-vl/vision-files.json'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def shards(data, name, spec, fetch):
    for i, (config, filename, expected) in enumerate(spec['files']):
        path = data/f'{name}-{i}.parquet'
        if not path.exists() and fetch:
            url = (f"https://huggingface.co/datasets/{spec['repo']}/resolve/"
                   f"refs%2Fconvert%2Fparquet/{config}/{spec['split']}/{filename}")
            partial = path.with_suffix('.part')
            with urlopen(url, timeout=180) as response, partial.open('wb') as out:
                copyfileobj(response, out)
            if digest(partial) != expected:
                raise ValueError(f'Dataset revision mismatch for {name} shard {i}')
            partial.replace(path)
        elif digest(path) != expected:
            raise ValueError(f'Unexpected contents of {path}')
        yield path


def rows(path):
    from pyarrow.parquet import ParquetFile
    with ParquetFile(path) as file:
        for batch in file.iter_batches(batch_size=8, use_threads=False):
            yield from batch.to_pylist()


def pixels(row):
    if 'media' in row:
        sources = row['media']
    elif 'decoded_image' in row:
        sources = [row['decoded_image']]
    elif 'image' in row:
        sources = [row['image']]
    else:
        sources = [v for k,v in row.items() if k.startswith('image_') and v]
    return [x['bytes'] if isinstance(x, dict) else x for x in sources]


def prompt(name, row):
    """Decode input fields only. Preserve choices already embedded in a question."""
    if name == 'mm_ifeval':
        messages = json.loads(row['messages'])
        question, = [m['question'] for m in messages if m['role'] == 'user']
        return question, []
    question = row['question']
    choices = row.get('choices') or []
    if name == 'mmmu':
        choices = ast.literal_eval(row['options']) if row['options'] else []
    elif name == 'seedbench':
        choices = [row['choice_'+c] for c in 'abcd']
    elif name == 'mmbench_en':
        if row['hint'] and row['hint'] != 'nan':
            question = row['hint']+'\n'+question
        choices = [row[c] for c in 'ABCD' if row[c] and row[c] != 'nan']
    return question, choices


class Reader:
    """Reuse only this detector's image observations across repeated questions."""
    def __init__(self, model, cache):
        import cv2
        import vision
        from benchmark_vision import fingerprint, FILES
        if fingerprint(model) != FILES['nanodet.onnx'][1]:
            raise ValueError('Wrong NanoDet model')
        cv2.setNumThreads(1)
        self.net = vision.Photos(model)
        self.cache = cache
        self.cache.mkdir(exist_ok=True, parents=True)

    def __call__(self, image):
        from vision import decode
        key = hashlib.sha256(image).hexdigest()
        path = self.cache/key
        if not path.is_file():
            scene = self.net(decode(image))
            path.write_text(json.dumps(scene))
        return json.loads(path.read_text())


def infer(reader, images, question, choices, *, scene_only=False):
    if len(images) != 1:
        return None, 'unsupported_images'
    scene = reader(images[0])
    session = Session()
    if scene_only:
        # This public interface has no separate option field.
        if choices:
            question += '\n'+'\n'.join(f'({chr(i+65)}) {choice}' for i,choice in enumerate(choices))
        try:
            return session.submit(dict(scene=scene,question=question))['answer'], 'scene'
        except ValueError:
            return None, 'invalid_request'
    session.submit({'world':{'scene':scene}})
    request = dict(question=question, options=choices) if choices else dict(text=question)
    try:
        result = session.submit(request)
    except ValueError:
        return None, 'invalid_request'
    return result.get('answer'), session.last_plan[-1].get('route','other')


def norm(value):
    return ' '.join(str(value).strip().casefold().split())


def grade(name, row, choices, prediction):
    if prediction is None:
        return 'abstain'
    if name == 'mm_ifeval':
        return 'unjudged'
    truth = row['answer']
    if name == 'seedbench':
        truth = choices[truth]
    elif name in ('mmbench_en','blink','mmmu') and choices:
        index = ord(truth.strip('()'))-ord('A')
        if not 0 <= index < len(choices):
            raise ValueError('Unexpected choice key')
        truth = choices[index]
    return 'correct' if norm(prediction) == norm(truth) else 'wrong'


def choice_control(question, choices, value):
    """Replay presentation only, leaving the original prediction untouched."""
    from rulelab.language.reading import choose, read
    if value is None:
        return None
    if isinstance(value,str) and value.isascii() and value.isdigit() and len(value) < 10:
        value = int(value)
    return choose(read(question,'options',choices),value,source='diagnostic')['answer']


def evaluate(name, paths, reader, *, scene_only=False):
    outcomes, routes, binary = Counter(), Counter(), Counter()
    decisions = hashlib.sha256()
    ignored = 0
    by_question = defaultdict(list)
    choice_results = Counter()
    for path in paths:
        for row in rows(path):
            if name == 'mm_ifeval' and row['infer_type'] != 'main':
                ignored += 1
                continue
            question, choices = prompt(name, row)
            value, route = infer(reader, pixels(row), question, choices, scene_only=scene_only)
            grade_key = grade(name, row, choices, value)
            outcomes[grade_key] += 1
            routes[route] += 1
            if choices:
                selected = choice_control(question, choices, value)
                projected = grade(name, row, choices, selected)
                choice_results[projected] += 1
                if name == 'mmbench_en':
                    by_question[row['index']%1_000_000].append((grade_key,projected))
            if name == 'pope':
                binary[norm(row['answer'])+'_'+('missing' if value is None else norm(value))] += 1
            decisions.update((json.dumps([value,route,grade_key])+'\n').encode())
        print(name, path.name, outcomes.total(), file=sys.stderr, flush=True)
    result = dict(count=outcomes.total(), routes=routes, outcomes=outcomes,
                  decisions_sha256=decisions.hexdigest())
    if choice_results:
        result['presentation_control'] = choice_results
    if by_question:
        result['groups'] = dict(count=len(by_question), **{
            label:sum(all(pair[i]=='correct' for pair in group) for group in by_question.values())
            for i,label in enumerate(('correct','control_correct'))})
    if ignored:
        result['auxiliary_rows'] = ignored
    if binary:
        result['confusion'] = binary
    return result


def blank(_image):
    return dict(origin='nanodet', instances=[])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('names', nargs='*')
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True, help='Private NanoDet scene cache')
    parser.add_argument('--model', type=Path, default=ROOT/'data/nanodet.onnx')
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--scene-only', action='store_true', help='Diagnostic with the direct scene API')
    parser.add_argument('--blank', action='store_true', help='Withhold all detections')
    args = parser.parse_args()
    specs = json.loads(FILES.read_text())
    args.data.mkdir(exist_ok=True, parents=True)
    reader = blank if args.blank else Reader(args.model, args.cache)
    for name in (args.names or specs):
        paths = shards(args.data, name, specs[name], args.fetch)
        result = evaluate(name, paths, reader, scene_only=args.scene_only)
        print(json.dumps({name:result}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
