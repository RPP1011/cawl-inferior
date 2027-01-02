"""Small fixed probes for dictionary binding. Each question has no labeled examples."""
import json
from pathlib import Path
import subprocess
import sys

CASES = [[4,-3,7,0],[2,2,-1,5],[-5,-5,1,3],[10,-1,6,9,-7]]
PROBES = {
    'aliases': [
        ('Tot up the positive values', lambda xs:sum(x for x in xs if x>0)),
        ('Tote up the odd numbers', lambda xs:sum(x for x in xs if x%2)),
        ('Summate the squares', lambda xs:sum(x*x for x in xs)),
        ('Summation of cubes', lambda xs:sum(x**3 for x in xs)),
        ('Aggregate of even numbers', lambda xs:sum(x for x in xs if not x%2)),
        ('Mathematical product of positive values', lambda xs:__import__('math').prod(x for x in xs if x>0)),
        ('Tot up the last two values', lambda xs:sum(xs[-2:])),
        ('Summate the absolute values', lambda xs:sum(abs(x) for x in xs)),
    ],
    'definitions': [
        ('Expected value',lambda xs:sum(xs)/len(xs)),
        ('Sum of values divided by the number of values',lambda xs:sum(xs)/len(xs)),
        ('Maximum minus minimum',lambda xs:max(xs)-min(xs)),
        ('Sum of squares divided by the number of values',lambda xs:sum(x*x for x in xs)/len(xs)),
        ('Product of positive values minus sum of negative values',
         lambda xs:__import__('math').prod(x for x in xs if x>0)-sum(x for x in xs if x<0)),
        ('Maximum multiplied by minimum',lambda xs:max(xs)*min(xs)),
    ],
    'abstention': [(text,lambda xs:None) for text in
                   ('Tot, up the values','Middling','Summate except negative numbers',
                    'Tot up the undisclosed adjustment','Summate or multiply the numbers',
                    'Sum of values divided by', 'Count inversions')],
}


def probe(engine):
    engine = engine.resolve()
    sys.path.insert(0,str(engine/'src'))
    from solve import Session
    records = []
    for group,probes in PROBES.items():
        for prompt,fn in probes:
            outputs,expected = [],[]
            for xs in CASES:
                r = Session().submit({'world':{'observe':{'readings':[{'v':v} for v in xs]},
                     'relation':{'from':'readings','fields':['v'],'goal':'number','intent':prompt}}})
                outputs.append(r['answer'])
                expected.append(fn(xs))
            records.append(dict(group=group,prompt=prompt,expected=expected,answers=outputs,
                                expression=r.get('rulelab',{}).get('expression'),correct=outputs==expected))
    return dict(revision=subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip(),
                cases=CASES,records=records)


if __name__=='__main__':
    print(json.dumps(probe(Path(sys.argv[1])),indent=2))
