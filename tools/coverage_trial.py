"""Compare the archived language coverage in isolated, clean checkouts."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import headline_trial


def run(engine,data,save):
    sys.path.insert(0,str(engine/'tools'))
    import replay
    from rulelab.language import reading
    if replay.ROOT!=engine or Path(reading.__file__).resolve()!=engine/'src/rulelab/language/reading.py':
        raise ValueError('Mixed engines')
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src','tools/replay.py'],check=True)
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    legacy = revision.startswith('8ceddcf')
    ids = headline_trial.archived()
    cases = []
    proofs = {}
    class Traced(replay.Session):
        def submit(self,message):
            callbacks = []
            def observe(frame,event,value):
                if event=='return' and value is not None:
                    name = frame.f_globals.get('__name__'),frame.f_code.co_name
                    if name in [('special','closest_movie'),('special','decide'),('ranker','rank')]:
                        callbacks.append(name[1] if name[1]!='rank' else value[1])
            if legacy:
                sys.setprofile(observe)
            try:
                result = super().submit(message)
            finally:
                if legacy:
                    sys.setprofile(None)
            answer = result['answer']
            route = self.last_plan[-1].get('route')
            proof = result.get('derivation',{})
            if not legacy and answer is not None and proof.get('kind') not in ('flow','records','events'):
                raise ValueError('Missing derivation')
            if answer is None and 'index' in result:
                raise ValueError('Selected an unsupported option')
            method = result.get('operator') or next(iter(callbacks),None) or result['source']
            entry = dict(answer=answer,route=route,method=method,kind=proof.get('kind'),
                         reason=result.get('reason'))
            request = reading.read(message['text'])
            if request.choices and answer is not None:
                # Rebuild the same text interface, preserving the instruction suffix.
                options = request.choices[::-1]
                alt = request.stem+'\nOptions:\n'+'\n'.join(
                    f'({chr(65+i)}) {o}' for i,o in enumerate(options))
                alt += '\nGive only the final answer as the option letter in parentheses.'
                reverse = replay_original().submit(dict(text=alt))
                entry['stable'] = reverse.get('index')==len(options)-1-result['index']
            cases.append((entry,proof))
            return result

    replay_original = replay.Session
    results = {}
    with patch.object(replay,'Session',Traced):
        for key,correct in replay.bbh(data/'bbh',sorted(ids['BBH'])):
            (entry,proof), = cases
            cases.clear()
            entry['correct'] = bool(correct)
            results[key] = entry
            if save and proof:
                proofs[key] = proof
    if results.keys()!=ids['BBH'].keys():
        raise ValueError('Incomplete replay')
    if save:
        save.write_text(json.dumps(proofs,sort_keys=True))
    return dict(revision=revision,cases=results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path)
    parser.add_argument('data',type=Path)
    parser.add_argument('--proofs',type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.engine.resolve(),args.data,args.proofs),indent=2,sort_keys=True))
