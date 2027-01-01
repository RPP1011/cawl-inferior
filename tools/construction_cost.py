"""Matched whole-request CPU timing. Run each engine in a clean process."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import process_time_ns

from construction_trial import REVISIONS,SUITES
from mbpp_inputs import inputs
from plus_grade import digest,frozen

ORDERS = [('baseline','final'),('final','baseline')]*2
MODES = {'default':{},'review':dict(passes=8,beam=4)}


def measure(root,arm,reverse,*,paired=False):
    engine = (root/(arm+'-engine')).resolve()
    def check():
        if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISIONS[arm]
                or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
            raise ValueError('Different engine')
    check()
    from base_data import rows
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    if Path(sys.modules['solve'].__file__).resolve()!=engine/'src/solve.py':
        raise ValueError('Different engine')
    output = dict(arm=arm,revision=REVISIONS[arm])
    for suite,folder in [('he','he'),('mbpp','mbpp/raw')]:
        expected = frozen(root/folder/'baseline')[1]
        prompts = (inputs(root/'mbpp/public.jsonl','raw') if suite=='mbpp'
                   else list(rows('humanevalplus',['task_id','prompt'])))
        Session().submit(dict(text=prompts[0]['prompt'],**MODES['review']))
        totals = output[suite] = dict.fromkeys(MODES,0)
        for index,(row,t) in enumerate(zip(prompts,expected,strict=True)):
            if row['task_id']!=t['task_id'] or digest(row['prompt'])!=t['prompt_sha256']:
                raise ValueError('Changed input')
            if paired and input()!='start':
                raise ValueError('Lost synchronization')
            for name in (list(MODES) if (reverse+index)%2==0 else reversed(MODES)):
                request = dict(text=row['prompt'],**MODES[name])
                start = process_time_ns()
                reply = Session().submit(request)
                totals[name] += process_time_ns()-start
                if digest(str(reply['answer']))!=t['reply_sha256']:
                    raise ValueError(f"Changed reply on {row['task_id']} ({arm}, {name})")
            if paired:
                print(t['task_id'],flush=True)
    check()
    return output


def interleave(root,order,reverse):
    """Serialize the two engines on each question to limit drift between sweeps."""
    processes = []
    try:
        for arm in order:
            command = [sys.executable,'-B',__file__,str(root),arm,str(reverse),'--paired']
            processes.append(subprocess.Popen(command,stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE,text=True))
        for i in range(sum(n for _,n in SUITES.values())):
            ids = []
            for process in (processes if i%2==0 else reversed(processes)):
                print('start',file=process.stdin,flush=True)
                ids.append(process.stdout.readline().strip())
            if not ids[0] or ids[0]!=ids[1]:
                raise ValueError('Mismatched task IDs')
        results = []
        for p in processes:
            out,_ = p.communicate(timeout=15)
            if p.returncode:
                raise RuntimeError('Failed timing worker')
            results.append(json.loads(out))
        return results
    finally:
        for p in processes:
            if p.poll() is None:
                p.kill()
                p.wait()


def trial(root,paired=False):
    runs = []
    for i,order in enumerate(ORDERS[:2] if paired else ORDERS):
        if paired:
            runs.extend(interleave(root,order,i%2))
            continue
        for arm in order:
            command = [sys.executable,'-B',__file__,str(root),arm,str(i%2)]
            record = json.loads(subprocess.check_output(command))
            print(record,file=sys.stderr,flush=True)
            runs.append(record)
    return dict(clock='process_time_ns',python=platform.python_version(),machine=platform.machine(),
                cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,
                modes=MODES,runs=runs)


if __name__=='__main__':
    root = Path(sys.argv[1])
    paired = '--paired' in sys.argv
    result = (trial(root,paired) if len(sys.argv)<=3
              else measure(root,sys.argv[2],int(sys.argv[3]),paired=paired))
    print(json.dumps(result,indent=2))
