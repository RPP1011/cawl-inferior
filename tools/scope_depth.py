"""Exercise every path of one to four names from a three-person vocabulary."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


NAMES = ('Suri','Ned','Faye')


def claim(path,n):
    return ' '.join([*(name+' thinks' for name in path),f'Rio sees {n} buttons.'])


def question(path):
    rest = ' '.join([*(name+' believes' for name in path[1:]),'Rio sees?'])
    return f'How many buttons does {path[0]} believe {rest}'


def cases(depth):
    for index,path in enumerate(product(NAMES,repeat=depth)):
        # Change just one name. Each question selects one report or neither.
        slot = index%depth
        alternatives = [path[:slot]+(name,)+path[slot+1:] for name in NAMES if name!=path[slot]]
        records = [(path,2+index%4),(alternatives[0],6+index%5)]
        if index%2:
            records.reverse()
        facts = ' '.join(claim(p,n) for p,n in records)
        for i,(p,n) in enumerate(records):
            yield facts,question(p),n,i
        yield facts,question(alternatives[1]),None,None


def trial(engine,omit):
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    from rulelab.language import roles
    if Path(roles.__file__).resolve()!=engine/'src/rulelab/language/roles.py':
        raise ValueError('Mixed engines.')
    subprocess.run(['git','-C',engine,'diff','--quiet','HEAD','--','src'],check=True)
    rev = subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()
    if omit:
        # Prime the usual shared cache with an independently trained grammar.
        data = json.loads(Path(roles.__file__).with_name('perspective.json').read_text())
        old = data['joined']
        data['joined'] = [row for row in old if roles.SEPARATOR not in row[-1]]
        if len(old)-len(data['joined'])!=2:
            raise ValueError('Expected two path demonstrations.')
        model = roles.Roles(data)
        roles.roles.cache_clear()
        with patch.object(roles,'Roles',return_value=model):
            if roles.roles() is not model:
                raise ValueError('Ablation did not load.')
    result = dict(revision=rev,omit_path_lessons=omit,by_depth={},failures=[])
    for depth in range(1,5):
        counts = Counter()
        for facts,q,expected,report in cases(depth):
            reply = Session().submit({'text':facts+' '+q})
            selected = reply.get('perspective',{}).get('selected',[])
            actual = reply['answer']
            if expected is None:
                counts['unanswerable']+=1
                ok = actual is None
                counts['abstained_correctly']+=ok
            else:
                counts['answerable']+=1
                ok = type(actual) is int and actual==expected and selected==[report]
                counts['answer_and_evidence_correct']+=ok
            if not ok:
                result['failures'].append(dict(facts=facts,question=q,expected=expected,
                     answer=actual,report=report,selected=selected,reason=reply.get('reason')))
        result['by_depth'][depth] = dict(counts)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path)
    parser.add_argument('--omit-path-lessons',action='store_true')
    args = parser.parse_args()
    print(json.dumps(trial(args.engine.resolve(),args.omit_path_lessons),indent=2,sort_keys=True))
