"""Replay the two affected BBH families and new probes with individual components disabled."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def run(engine,data):
    sys.path.insert(0,str(engine/'tools'))
    import replay
    from rulelab.language import categories,ordering
    from rulelab.relational import ontology
    if replay.ROOT!=engine or not ontology.available():
        raise ValueError('Use a clean engine checkout with the indexed WordNet links.')
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src','tools/replay.py'],check=True)
    revision = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    probes = json.loads((ROOT/'benchmarks/wordnet-rules/probes.json').read_text())
    ids = [f'{name}/{i}' for name in ('object_counting','hyperbaton')
           for i,_ in enumerate(json.loads((data/'bbh'/f'{name}.json').read_text())['examples'])]
    cases = {}
    class Capture(replay.Session):
        def submit(self,message):
            r = super().submit(message)
            cases.update(answer=r['answer'],reason=r.get('reason'))
            if type(r['answer']) in (int,float):
                return dict(r,answer=str(r['answer']))
            return r

    results = {}
    precedence = ordering.precedence
    for arm,context in [
            ('enabled',nullcontext()),
            ('no_links',patch.object(ontology,'available',return_value=False)),
            ('no_unit_rules',patch.dict(categories.units().programs,{},clear=True)),
            ('no_order_examples',patch.object(ordering,'precedence',
                                             lambda classes,_:precedence(classes,[])))]:
        with context:
            readings = []
            for topic,q,options,expected in probes:
                def ask(choices):
                    msg = dict(question=q,options=choices) if choices else dict(text=q)
                    return replay.Session().submit(msg)
                r = ask(options)
                stable = not options or ask(options[::-1])['answer']==r['answer']
                readings.append(dict(topic=topic,expected=expected,answer=r['answer'],
                                     correct=expected==r['answer'],stable=stable,reason=r.get('reason'),
                                     derivation=r.get('derivation') if arm=='enabled' else None))
            with patch.object(replay,'Session',Capture):
                results[arm] = dict(probes=readings,cases={
                    k:dict(cases,correct=bool(ok)) for k,ok in replay.bbh(data/'bbh',ids)})
    return dict(revision=revision,arms=results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path)
    parser.add_argument('data',type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.engine.resolve(),args.data),indent=2,sort_keys=True))
