"""Audit occurrence-level phrase coverage against the preceding frozen runs."""
import argparse
import json
from pathlib import Path

from mbpp_grade import PUBLIC
from mbpp_inputs import inputs,sha
from plus_grade import frozen
from plus_run import run

BASELINE = 'c926cb658fb26b8fff08ba4ad9e84b020f16ae37'
CANDIDATE = '8844efef93b93c17d6e33255056fd826d881b43c'


def generate(root,engine,public):
    if sha(public)!=PUBLIC:
        raise ValueError('Wrong MBPP public input')
    run(engine,root/'he')
    run(engine,root/'mbpp',inputs(public,'raw'),
        dict(dataset='mbpp',version='v0.2.0',mode='raw',public_sha256=PUBLIC))


def compare(root,prior):
    result = dict(baseline=BASELINE,candidate=CANDIDATE)
    for suite,folder,count in [('he','he',164),('mbpp','mbpp/raw',378)]:
        before,old,solutions = frozen(prior/folder/'final')
        after,new,predictions = frozen(root/suite)
        if (before['commit']!=BASELINE or after['commit']!=CANDIDATE or len(new)!=count
                or predictions!=solutions or before.get('protocol')!=after.get('protocol')):
            raise ValueError('Unexpected revision, protocol, count or changed solutions')
        encodings = {}
        for a,b in zip(old,new,strict=True):
            if (any(a[k]!=b[k] for k in ('task_id','prompt_sha256','reply_sha256','submitted'))
                    or b['route'].startswith('error/')):
                raise ValueError('Prompt, raw answer or submission changed')
            prior_e = a['trace'].get('encoding')
            e = b['trace'].get('encoding')
            if (prior_e is None)!=(e is None) or (prior_e and any(prior_e[k]!=e[k] for k in prior_e)):
                raise ValueError('Existing language evidence changed')
            if e:
                encodings[b['task_id']] = e
        novel = {}
        for key,e in encodings.items():
            combinations = [p for p in e['unknown_phrases']
                            if ' ' in p and set(p.split()).isdisjoint(e['unknown'])]
            if combinations!=e['unknown_combinations']:
                raise ValueError('Inconsistent word and phrase records')
            if combinations:
                novel[key] = combinations
        result[suite] = dict(identical_replies=count,recorded=len(encodings),
            truncated=sum(e['phrases_truncated'] for e in encodings.values()),
            prompts_with_multiword_gap=sum(any(' ' in p for p in e['unknown_phrases'])
                                           for e in encodings.values()),
            prompts_with_unfamiliar_combination=len(novel),combinations_by_prompt=novel,
            predictions_sha256=after['hashes']['predictions.jsonl'])
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('prior',type=Path)
    cli.add_argument('--generate',type=Path,metavar='ENGINE')
    args = cli.parse_args()
    if args.generate:
        generate(args.root,args.generate,args.prior/'mbpp/public.jsonl')
    print(json.dumps(compare(args.root,args.prior),indent=2))
