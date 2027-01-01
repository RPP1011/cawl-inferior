"""Reconstruct planner stages with public prompts only. No grades or test inputs.

The recorded trace exposes just the last nonempty plan table. Wrap each stage
in a separate diagnostic process, and verify that the original trace, reply
and route are preserved before measuring opportunities outside the main path.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from growth_ablation import engine_path
from growth_report import REVISIONS
from mbpp_grade import PUBLIC
from mbpp_inputs import inputs, sha
from plus_grade import frozen, digest


def scan_keys(s):
    """Could the typed key catalog express a public match without language gates?"""
    import key_programs
    from compositional_code import equal
    total, matches, example = 0, 0, None
    for program in key_programs.candidates(s.cases):
        total += 1
        try:
            if all(equal(program.execute(*args), y) for args,y in s.cases):
                matches += 1
                if example is None:
                    example = list(program.steps)
        except (ArithmeticError, ValueError, TypeError, IndexError, AttributeError):
            continue
    return dict(enumerated=total, exact=matches, first=example)


def replay(root, public, out):
    engine = engine_path(root,'candidate')
    if subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src']):
        raise ValueError('Model tree must be clean')
    sys.path.insert(0,str(engine/'src'))
    import compositional_code as code
    from shared_world import SharedWorld
    from solve import Session
    from world_synthesis import Planner, compositions
    from base_data import rows

    if Path(code.__file__).resolve()!=engine/'src/compositional_code.py' or sha(public)!=PUBLIC:
        raise ValueError('Wrong engine or public projection')
    generate, add = code.Search.generate, code.Search.add
    bounded, check, rank = Planner.bounded, Planner.check, Planner.rank

    def grammar(s):
        nonlocal active
        active = s
        row.update(examples=len(s.cases), arity=s.n, function=s.name, grammar_offers=0)
        answer = generate(s)
        row['grammar_answer'] = bool(answer)
        return answer

    def offer(s, *args, **kwargs):
        row['grammar_offers'] += 1
        return add(s,*args,**kwargs)

    def gather(planner,s,produce):
        nonlocal stage
        stage = 'composition' if produce is compositions else 'views'
        if shadow:
            stage = 'bypass_probe'
        info = row[stage] = dict(generated=0)
        def counted(search):
            for plan in produce(search):
                info['generated'] += 1
                yield plan
        return bounded(planner,s,counted)

    def order(planner,s,incumbent):
        nonlocal stage
        stage = 'policy'
        row[stage] = dict(incumbent=bool(incumbent))
        return rank(planner,s,incumbent)

    def verify(planner,s,plans,**kwargs):
        source = check(planner,s,plans,**kwargs)
        trace = planner.trace
        info = row[stage]
        info.update(checked=trace['considered'], exact=trace['exact'],
                    finalists=len(trace['finalists']), selected=bool(source))
        if source:
            info['chosen'] = trace['chosen']['steps']
        info['plans'] = planner.world.tables['synthesis_plans'].rows
        return source

    result = {}
    with ExitStack() as stack:
        for cls,method,wrapper in [(code.Search,'generate',grammar),(code.Search,'add',offer),
                                   (Planner,'rank',order),(Planner,'check',verify),
                                   (Planner,'bounded',gather)]:
            stack.enter_context(patch.object(cls,method,wrapper))
        for suite,folder,prompts in [
                ('he',root,rows('humanevalplus',['task_id','prompt'])),
                ('mb',root/'transfer/raw',inputs(public,'raw'))]:
            meta, trace, _ = frozen(folder/'candidate')
            if meta['commit']!=REVISIONS['candidate']:
                raise ValueError('Expected recorded candidate')
            output = result[suite] = {}
            for r,t in zip(prompts,trace,strict=True):
                tid = t['task_id']
                if tid!=r['task_id'] or digest(r['prompt'])!=t['prompt_sha256']:
                    raise ValueError('Prompt mismatch')
                stage,active,shadow = None,None,False
                row = output[tid] = dict(prompt_sha256=t['prompt_sha256'])
                reply = Session().submit({'text':r['prompt']})
                if (reply['source']!=t['route'] or digest(str(reply['answer']))!=t['reply_sha256']
                        or json.loads(json.dumps(reply.get('trace',{})))!=t['trace']):
                    raise ValueError('Replay differs on '+tid)
                row['reply_sha256'] = t['reply_sha256']
                if active is not None and active.cases:
                    # Neither probe can modify the real answer above. Both operate
                    # only on the parser's inert public input/output examples.
                    row['catalog_probe'] = scan_keys(active)
                    if 'composition' not in row:
                        shadow = True
                        Planner(SharedWorld()).compose(active)
    result['illustrations'] = illustrations(public,Session)
    with out.open('x') as stream:
        json.dump(result,stream,sort_keys=True)
    print('Matched replies, routes and final traces',len(result['he']),len(result['mb']))


def illustrations(public, session):
    """Three separate ungraded demonstrations. No answer enters a benchmark run."""
    prompts = {r['task_id']:r['prompt'] for r in inputs(public,'raw')}
    output = {}
    for task,before,after in [
            ('Mbpp/257','==(20,10)','==(20,10)\nassert swap_numbers(8,3)==(3,8)'),
            ('Mbpp/90','the length of the longest word','the maximum length among the words'),
            ('Mbpp/272','the rear element','the last field')]:
        if prompts[task].count(before)!=1:
            raise ValueError('Unmatched illustration')
        reply = session().submit({'text':prompts[task].replace(before,after)})
        output[task] = dict(before=before,after=after,source=reply['source'],
                            answer=reply['answer'],trace=reply.get('trace',{}))
    return output


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('public',type=Path)
    cli.add_argument('out',type=Path)
    args = cli.parse_args()
    replay(args.root,args.public,args.out)
