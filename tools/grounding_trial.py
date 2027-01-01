"""Replay the frozen comparison-grammar study or audit its saved evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from semantic_probes import tasks, run
from semantic_trial import generate, grade_he, grade_mbpp, report

REVISIONS = {
    'baseline':'2a4afee82b4a17fe672ecf9c9ae02bf77addcaf2',
    'candidate':'82b69919ce4e20b2a73c7ded822a864107d8167c',
}
LESSONS = '4f9b825faa9545711d809bade3fbec681bd509dc8fc674a6c59c750bd939dab4'


def bigrams(strings):
    result = set()
    for text in strings:
        words = re.findall('[a-z]+',text.lower())
        result.update(zip(words,words[1:]))
    return result


def audit(root):
    record = report(root,revisions=REVISIONS)
    data = (Path(__file__).resolve().parents[1]/'src/rulelab/relational/comparison_lessons.json').read_bytes()
    if sha256(data).hexdigest()!=LESSONS:
        raise ValueError('Changed training data')
    lessons = json.loads(data)
    held = {k:t for k,_,t in tasks() if k.startswith('reworded-')}
    if bigrams(t for _,t,_ in lessons) & bigrams(held.values()):
        raise ValueError('Training and alternate requests share a phrase')
    record['training'] = dict(sha256=LESSONS,instructions=len(lessons),
                              judgments=sum(len(c) for _,_,c in lessons),
                              shared_bigrams_with_reworded=0)
    record['held_out'] = {}
    for name in ('probes.json','probes-confirm.json'):
        results = json.loads((root/name).read_text())['results']
        for key,text in held.items():
            if text not in results[key]['prompt']:
                raise ValueError('Changed prompt')
            record['held_out'].setdefault(key,[]).append(
                [v=='1'*20 for v in (results[key]['checks'][arm] for arm in REVISIONS)])
    if (root/'transfer.json').exists():
        from grounding_transfer import summarize
        record['transfer'] = summarize(json.loads((root/'transfer.json').read_text()))
    return record


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--generate',nargs=2,metavar=('SUITE','ARM'))
    mode.add_argument('--grade-he',type=Path)
    mode.add_argument('--grade-mbpp',action='store_true')
    mode.add_argument('--probes',action='store_true')
    args = cli.parse_args()
    if args.generate:
        generate(args.root,*args.generate,revisions=REVISIONS)
    elif args.grade_he:
        grade_he(args.root/'he',args.root/'first',args.grade_he,revisions=REVISIONS)
    elif args.grade_mbpp:
        mb = args.root/'mbpp'
        grade_mbpp(mb,mb/'grades.json',modes=('raw',),revisions=REVISIONS)
    elif args.probes:
        print(json.dumps(run(args.root,revisions=REVISIONS),indent=2))
    else:
        print(json.dumps(audit(args.root),indent=2))
