"""Replay the original four language suites and verify every public session plan."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def audit(root):
    engine = (root/'current').resolve()
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src','tools'],check=True)
    sys.path.insert(0,str(engine/'tools'))
    import replay
    if replay.ROOT!=engine or Path(sys.modules['solve'].__file__).resolve()!=engine/'src/solve.py':
        raise ValueError('Mixed checkout.')
    counts = Counter()

    class Observed(replay.Session):
        def submit(self,request):
            result = super().submit(request)
            if [s['op'] for s in self.last_plan]!=['bind','resolve']:
                raise ValueError('Missing interpretation')
            counts[self.last_plan[-1]['route']] += 1
            return result

    directory = root/'input'
    summary = {}
    with patch.object(replay,'Session',Observed):
        for name,path in [('BBH','bbh'),('bAbI','babi.tar.gz'),('SICK','SICK.zip'),('PAWS','test.parquet')]:
            counts.clear()
            reference = json.loads((root/'current-results'/(name+'.json')).read_text())
            if reference['revision']!=revision:
                raise ValueError('Wrong revision')
            expected = reference['outcomes']
            args = directory/path,set(expected)
            if name=='BBH':
                stream = replay.bbh(*args)
            elif name=='bAbI':
                stream = replay.babi(*args)
            else:
                stream = replay.pairs(*args,name)
            results = {k:int(v) for k,v in stream}
            if results!=expected or sum(counts.values())!=len(expected):
                raise ValueError('Changed outcomes or missing requests.')
            summary[name] = dict(count=len(results),correct=sum(results.values()),routes=dict(counts))
    return dict(revision=revision,suites=summary)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--run',nargs=2,metavar=('ARM','SUITE'))
    action.add_argument('--openai',type=Path)
    action.add_argument('--report',action='store_true')
    args = parser.parse_args()
    import headline_trial as trial
    trial.REVISIONS = dict(before='414818615883a0f713f87adb17a4412c7bb099db',
                           current='8ceddcf3f6911397a4a7cb423ad6ed70fe5e5648')
    if args.run:
        arm,suite = args.run
        if arm not in trial.REVISIONS or suite not in trial.SIZES:
            parser.error('Expected before or current and a headline suite.')
        trial.evaluate(args.root,arm,suite)
    elif args.openai:
        trial.openai_check(args.root,args.openai)
    else:
        print(json.dumps(trial.report(args.root) if args.report else audit(args.root),indent=2))
