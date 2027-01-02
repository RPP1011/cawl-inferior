"""Compare the archived language coverage in isolated, clean checkouts."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import headline_trial


ROOT = Path(__file__).resolve().parents[1]


def probes(session):
    samples = json.loads((ROOT/'benchmarks/language-recovery/probes.json').read_text())
    results = []
    for i,(topic,q,options,expected) in enumerate(samples):
        def ask(choices):
            request = dict(question=q,options=choices) if choices else dict(text=q)
            return session().submit(request)
        reply = ask(options)
        answer = reply['answer']
        reverse = ask(options[::-1])['answer'] if options else None
        results.append(dict(id=i,topic=topic,expected=expected,answer=answer,
                            correct=answer==expected,reason=reply.get('reason'),
                            reversed_answer=reverse,stable=not options or reverse==answer))
    return results


def run(engine,data,save,remaining=False):
    sys.path.insert(0,str(engine/'tools'))
    import replay
    from rulelab.language import reading
    if replay.ROOT!=engine or Path(reading.__file__).resolve()!=engine/'src/rulelab/language/reading.py':
        raise ValueError('Mixed engines')
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src','tools/replay.py'],check=True)
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    legacy = revision.startswith('8ceddcf')
    ids = headline_trial.archived()
    sample = set(ids['BBH'])
    if remaining:
        sample = {f'{path.stem}/{i}' for path in (data/'bbh').glob('*.json')
                  for i,_ in enumerate(json.loads(path.read_text())['examples'])}-sample
        if not sample:
            raise ValueError('No additional BBH inputs.')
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
            except (ValueError,TypeError,ArithmeticError,IndexError,KeyError,AttributeError) as exc:
                if not remaining:
                    raise
                cases.append((dict(answer=None,route='error',method='error',kind=None,
                                   reason=type(exc).__name__),{}))
                return dict(answer=None)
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
            if not remaining and request.choices and answer is not None:
                # Rebuild the same text interface, preserving the instruction suffix.
                options = request.choices[::-1]
                alt = request.stem+'\nOptions:\n'+'\n'.join(
                    f'({chr(65+i)}) {o}' for i,o in enumerate(options))
                alt += '\nGive only the final answer as the option letter in parentheses.'
                reverse = replay_original().submit(dict(text=alt))
                entry['stable'] = reverse.get('index')==len(options)-1-result['index']
            cases.append((entry,proof))
            # The archived replay grader normalizes strings. Preserve the raw
            # answer in the trial record and serialize numeric counts for grading.
            if type(answer) in (int,float):
                return dict(result,answer=str(answer))
            return result

    replay_original = replay.Session
    results = {}
    with patch.object(replay,'Session',Traced):
        for key,correct in replay.bbh(data/'bbh',sorted(sample)):
            (entry,proof), = cases
            cases.clear()
            entry['correct'] = bool(correct)
            results[key] = entry
            if save and proof:
                proofs[key] = proof
    if results.keys()!=sample:
        raise ValueError('Incomplete replay')
    if remaining:
        return dict(revision=revision,cases=results)
    if save:
        save.write_text(json.dumps(proofs,sort_keys=True))
    return dict(revision=revision,cases=results,probes=probes(replay.Session))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path)
    parser.add_argument('data',type=Path)
    parser.add_argument('--remaining',action='store_true')
    parser.add_argument('--proofs',type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.engine.resolve(),args.data,args.proofs,args.remaining),indent=2,sort_keys=True))
