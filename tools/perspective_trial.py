"""Compare the same frozen language samples in two separate worktrees, one process per arm."""
import argparse
from collections import Counter
from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def trial(engine,data,ablate,examples=None,no_links=False):
    sys.path.insert(0,str(engine/'tools'))
    import replay
    if replay.ROOT!=engine or Path(sys.modules['solve'].__file__).resolve()!=engine/'src/solve.py':
        raise ValueError('Mixed engines.')
    rev = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src','tools/replay.py'],check=True)
    samples = json.loads((examples or ROOT/'benchmarks/perspectives/examples.json').read_text())
    report = dict(revision=rev,disable_role_rewrites=ablate)
    scope = nullcontext()
    if ablate:
        from rulelab.language.perspective import grammar
        scope = patch.dict(grammar().programs,{},clear=True)
    elif no_links:
        from rulelab.language.roles import roles
        scope = patch.object(roles(),'links',set())
        report['disable_links'] = True
    details = []
    with scope:
        for domain,facts,questions,*lessons in samples:
            for question,expected,*interval in questions:
                session = replay.Session()
                message = dict(text=facts+' '+question)
                if lessons:
                    message.update(context=dict(teach=lessons[0]))
                reply = session.submit(message)
                actual = reply['answer']
                bounds = reply.get('observed_union',{})
                observed = [bounds.get('lower'),bounds.get('upper')]
                correct = (type(actual) is type(expected) and actual==expected
                           and (not interval or observed==interval[0]))
                details.append(dict(domain=domain,question=question,expected=expected,answer=actual,
                                    correct=correct,route=session.last_plan[-1].get('route'),
                                    reason=reply.get('reason'),bounds=observed if bounds else None))
    report['fresh'] = dict(count=len(details),correct=sum(r['correct'] for r in details),
                           answered=sum(r['answer'] is not None for r in details),cases=details)
    if ablate or no_links:
        return report
    import headline_trial
    for name,source,run in [('BBH','bbh',replay.bbh),('bAbI','babi.tar.gz',replay.babi)]:
        ids = set(headline_trial.archived()[name])
        routes = Counter()
        class Traced(replay.Session):
            def submit(self,request):
                result = super().submit(request)
                if [s['op'] for s in self.last_plan]!=['bind','resolve']:
                    raise ValueError('Missing interpretation.')
                proof = result.get('derivation',{})
                if result['answer'] is None:
                    if 'index' in result:
                        raise ValueError('Guessed an option.')
                    routes['abstained']+=1
                else:
                    routes[proof['kind']]+=1
                return result
        with patch.object(replay,'Session',Traced):
            outcomes = {key:int(correct) for key,correct in run(data/source,ids)}
        if set(outcomes)!=ids or sum(routes.values())!=len(ids):
            raise ValueError('Incomplete replay.')
        report[name] = dict(count=len(ids),correct=sum(outcomes.values()),routes=dict(routes),outcomes=outcomes)
    return report


def compare(folder):
    """Compare per-item changes, including abstentions and missing bounds."""
    runs = {a:json.loads((folder/(a+'.json')).read_text()) for a in ('before','current','ablate')}
    before,current,ablate = runs.values()
    if ablate['revision']!=current['revision'] or not ablate['disable_role_rewrites']:
        raise ValueError('Wrong ablation.')
    if (folder/'no_links.json').is_file():
        run = json.loads((folder/'no_links.json').read_text())
        if run['revision']!=current['revision'] or not run.get('disable_links'):
            raise ValueError('Wrong link ablation.')
        runs['no_links'] = run
    report = dict(revisions={a:v['revision'] for a,v in runs.items()},fresh={})
    for name in ('BBH','bAbI'):
        old,new = before[name]['outcomes'],current[name]['outcomes']
        if old.keys()!=new.keys():
            raise ValueError('Different samples.')
        report[name] = dict(count=len(new),before=sum(old.values()),current=sum(new.values()),
                            routes=current[name]['routes'],gained=[k for k in new if new[k]>old[k]],
                            lost=[k for k in new if new[k]<old[k]])
    def questions(run):
        return [(x['domain'],x['question'],x['expected']) for x in run['fresh']['cases']]
    for arm,run in runs.items():
        if questions(run)!=questions(current):
            raise ValueError('Different perspective probes.')
        cases = run['fresh']['cases']
        report['fresh'][arm] = dict(count=len(cases),correct=sum(x['correct'] for x in cases),
            answered=sum(x['answer'] is not None for x in cases),
            answered_correctly=sum(x['answer'] is not None and x['correct'] for x in cases),
            required_abstentions=sum(x['expected'] is None for x in cases),
            correct_abstentions=sum(x['expected'] is None and x['correct'] for x in cases))
    if 'no_links' in runs:
        def changed(a,b):
            return [[x['domain'],x['question']] for x,y in zip(a['fresh']['cases'],b['fresh']['cases'])
                    if x['correct'] and not y['correct']]
        report['paired'] = dict(gained=changed(current,before),lost=changed(before,current),
                                lost_without_links=changed(current,runs['no_links']),
                                gained_without_links=changed(runs['no_links'],current))
    report['misses'] = [x for x in current['fresh']['cases'] if not x['correct']]
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path,nargs='?')
    parser.add_argument('input',type=Path,nargs='?')
    parser.add_argument('--report',type=Path)
    parser.add_argument('--examples',type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--ablate',action='store_true')
    group.add_argument('--no-links',action='store_true')
    args = parser.parse_args()
    if args.report:
        result = compare(args.report)
    elif args.engine and args.input:
        result = trial(args.engine.resolve(),args.input,args.ablate,args.examples,args.no_links)
    else:
        parser.error('Supply engine and input directories or --report RESULTS.')
    print(json.dumps(result,indent=2,sort_keys=True))
