"""Time complete CPU requests with identical public prompts and alternating order."""
import json
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

from beam_trial import REVISION
from mbpp_inputs import inputs
from plus_grade import digest,frozen


def measure(root):
    engine = root/'beam-engine'
    if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISION
            or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
        raise ValueError('Different engine')
    from base_data import rows
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    if Path(sys.modules['solve'].__file__).resolve()!=engine.resolve()/'src/solve.py':
        raise ValueError('Different engine')
    output = dict(revision=REVISION,clock='process_time_ns')
    for suite,folder in [('he','he'),('mbpp','mbpp/raw')]:
        expected = frozen(root/folder/'candidate')[1]
        prompts = (inputs(root/'mbpp/public.jsonl','raw') if suite=='mbpp'
                   else list(rows('humanevalplus',['task_id','prompt'])))
        # Warm shared caches before timing. Never pass earlier results to a session.
        Session().submit(dict(text=prompts[0]['prompt'],passes=8,beam=4))
        runs = output[suite] = []
        for repeat in range(2):
            totals = {k:0 for k in ('all','4','2')}
            for index,(row,t) in enumerate(zip(prompts,expected,strict=True)):
                if digest(row['prompt'])!=t['prompt_sha256']:
                    raise ValueError('Changed input')
                for name in (list(totals) if (repeat+index)%2==0 else reversed(totals)):
                    request = dict(text=row['prompt'],passes=8,beam=None if name=='all' else int(name))
                    start = process_time_ns()
                    reply = Session().submit(request)
                    totals[name] += process_time_ns()-start
                    if digest(str(reply['answer']))!=t['reply_sha256']:
                        raise ValueError('Different answer')
            runs.append(totals)
    return output


if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1])),indent=2))
