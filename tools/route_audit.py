"""Replay the original four language suites and verify every public session plan."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def audit(root,derivations=False):
    engine = (root/'current').resolve()
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src','tools'],check=True)
    sys.path.insert(0,str(engine/'tools'))
    import replay
    if replay.ROOT!=engine or Path(sys.modules['solve'].__file__).resolve()!=engine/'src/solve.py':
        raise ValueError('Mixed checkout.')
    counts = Counter()
    proofs = Counter()
    if derivations:
        from rulelab.language import reading

        def check(world,request,result):
            proof = result.get('derivation',{})
            if result['answer'] is None:
                if 'index' in result or result.get('status') not in ('unknown','ambiguous'):
                    raise ValueError('Invalid abstention.')
                proofs['abstained'] += 1
                return
            if proof.get('kind')=='flow':
                if not proof['observations'] or not proof['expression'] or 'primitive ' in proof['expression']:
                    raise ValueError('Missing operands or opaque callback.')
            elif proof.get('kind')=='events':
                if not proof['support'] or not result['facts']:
                    raise ValueError('Unsupported event query.')
            elif proof.get('kind')=='records':
                if not result['graph'] or 'program' not in result:
                    raise ValueError('Missing record program.')
            else:
                raise ValueError('Unexpected result in the four language suites.')
            reading.verify(world,request,result)
            proofs[proof['kind']] += 1

    class Observed(replay.Session):
        def submit(self,request):
            if derivations:
                from rulelab.interpreter import interpret
                steps = interpret(self.world,request)
            result = super().submit(request)
            if [s['op'] for s in self.last_plan]!=['bind','resolve']:
                raise ValueError('Missing interpretation')
            counts[self.last_plan[-1]['route']] += 1
            if derivations:
                # These four suites use one-turn requests and never mutate the session.
                check(self.world,steps[0].args,result)
            return result

    directory = root/'input'
    summary = {}
    with patch.object(replay,'Session',Observed):
        for name,path in [('BBH','bbh'),('bAbI','babi.tar.gz'),('SICK','SICK.zip'),('PAWS','test.parquet')]:
            counts.clear()
            proofs.clear()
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
            if derivations:
                summary[name]['derivations'] = dict(proofs)
                summary[name]['answered'] = len(results)-proofs['abstained']
    return dict(revision=revision,suites=summary)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--derivations',action='store_true',
                        help='Use the strict language revisions and replay every nonempty answer.')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--run',nargs=2,metavar=('ARM','SUITE'))
    action.add_argument('--openai',type=Path)
    action.add_argument('--report',action='store_true')
    args = parser.parse_args()
    import headline_trial as trial
    trial.REVISIONS = dict(before='414818615883a0f713f87adb17a4412c7bb099db',
                           current='8ceddcf3f6911397a4a7cb423ad6ed70fe5e5648')
    if args.derivations:
        trial.REVISIONS = dict(before=trial.REVISIONS['current'],
                               current='1466665ba69940c125eda9659b14cddcf3ff0cc8')
    if args.run:
        arm,suite = args.run
        if arm not in trial.REVISIONS or suite not in trial.SIZES:
            parser.error('Expected before or current and a headline suite.')
        trial.evaluate(args.root,arm,suite)
    elif args.openai:
        trial.openai_check(args.root,args.openai)
    else:
        print(json.dumps(trial.report(args.root) if args.report else audit(args.root,args.derivations),indent=2))
