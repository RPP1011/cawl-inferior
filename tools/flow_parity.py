"""Run only fixed, locally authored flow probes through both code generators."""
import json
from pathlib import Path
import subprocess
import sys

from obligation_transfer import prompts, inputs
from relation_probes import exact

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from world_execution import Sandbox


def compare(box):
    cases = inputs()+[[]]
    result = {}
    for name,intent,oracle in prompts():
        goal = {bool:'flag',list:'sequence',int:'number'}[type(oracle([1]))]
        spec = {'from':'samples','fields':['x'],'goal':goal,'intent':intent}
        def query(xs,language):
            return Session().submit({'world':{'observe':{'samples':[{'x':v} for v in xs]},
                    'relation':dict(spec,render=language)}})
        a,b = [query(cases[0],language) for language in ('python','javascript')]
        if 'python' not in a or 'javascript' not in b:
            result[name] = dict(intent=intent,unsupported=True)
            continue
        if a['obligations']!=b['obligations'] or a['states']!=b['states']:
            raise ValueError('Output language changed the plan')
        code = b['javascript']
        # Only closed templates from this checkout and the fixed inputs above.
        runner = code+'\nconsole.log(JSON.stringify('+json.dumps(cases)+'.map(xs => apply(xs))));'
        values = json.loads(subprocess.check_output(['node','--permission','--disallow-code-generation-from-strings',
                            '-e',runner],text=True,timeout=5))
        checks = ''
        for xs,js in zip(cases,values,strict=True):
            expected = oracle(xs)
            py = box.call(a['python'],'apply',{'args':[xs]})
            ok = ('value' in py and exact(py['value'],js) and exact(js,expected)
                  and py['before']==py['after'])
            checks += str(int(ok))
        result[name] = dict(intent=intent,steps=b['obligations'],checks=checks,
                            python=a['python'],javascript=b['javascript'])
    submitted = [r['checks'] for r in result.values() if 'checks' in r]
    return dict(tasks=len(result),compiled=len(submitted),cases=cases,
                complete=sum(r=='1'*len(cases) for r in submitted),
                passed=sum(r.count('1') for r in submitted),results=result)


if __name__=='__main__':
    with Sandbox() as box:
        print(json.dumps(compare(box),indent=2))
