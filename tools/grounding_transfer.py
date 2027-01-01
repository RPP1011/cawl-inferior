"""Controlled relational tests using real map and API columns, after the freeze."""
import argparse
import ast
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys

from grounding_trial import REVISIONS

FILES = {
    'maps':('maps-train.parquet','horizontal_order',
            'a3761b9d8c6f3efadf493f881ea93e1727f10cb50cf09e608d41351986a9fe99'),
    'tools':('taskbench/dailylifeapis/improved.parquet','tool_nodes',
             '06522d03928e4f05d47622adcc84d6e9567fbc86f66d2a73bef786ced11c49c5')}
ARMS = ('baseline','candidate','disabled','inverted')
# Each condition asks opposite questions about the same observations.
FRAMES = {
    'position':('Order makes no difference.', 'Pay attention to order.'),
    'text':('Capitalization makes no difference.', 'Pay attention to capitalization.'),
    'multiplicity':('Disregard repetition.', 'Respect repetition.'),
    'unfamiliar':('Changing the arrangement has no effect.', 'The arrangement is significant.'),
}


def extract(data):
    import pyarrow.parquet as pq
    result = {}
    for domain,(path,field,digest) in FILES.items():
        if sha256((data/path).read_bytes()).hexdigest()!=digest:
            raise ValueError('Changed corpus')
        rows = pq.read_table(data/path,columns=[field]).to_pylist()
        counts = Counter()
        examples = []
        for index,row in enumerate(rows):
            if domain=='maps':
                names = ast.literal_eval(row[field])
                groups = [n.split()[-1] for n in names]
            else:
                names = [x['task'] for x in json.loads(row[field])]
                groups = [n.split('_')[0] for n in names]
            if not 4<=len(names)<=8 or len(set(names))!=len(names) or len(set(groups))<3:
                continue
            repeats = len(set(groups))<len(groups)
            if counts[repeats]<12:
                counts[repeats]+=1
                examples.append(dict(index=index,names=names,groups=groups))
            if len(examples)==24:
                break
        if len(examples)!=24:
            raise ValueError('Incomplete sample')
        result[domain] = examples
    return result


def questions(domain,sample):
    names,groups = sample['names'],sample['groups']
    objects = 'map legends' if domain=='maps' else 'tool logs'
    label = 'shapes' if domain=='maps' else 'action prefixes'
    for mode,(loose,strict) in FRAMES.items():
        a,b = names,names[::-1]
        if mode=='multiplicity':
            a,b = names+[names[0]],names+[names[1]]
        if mode=='text':
            b = [x.swapcase() for x in names]
        for insensitive,phrase in [(True,loose),(False,strict)]:
            intent = f'Do the {objects} match? {phrase}'
            # Changed, identical, and a new label. The negative control
            # cannot be explained by the indicated normalization.
            for variant,other,expected in [('changed',b,insensitive),('same',a,True),
                                           ('replacement',a[:-1]+['absent_label'],False)]:
                rows = [dict(x=x,y=y) for x,y in zip(a,other,strict=True)]
                yield mode,variant,intent,rows,expected
    for width,noun in [(2,'pairs'),(3,'triples')]:
        n = sum(len(set(group))==width for group in combinations(groups,width))
        for multiplier,phrase in zip((1,2 if width==2 else 6),FRAMES['position']):
            intent = f'How many {noun} have all different {label}? {phrase}'
            yield 'grouping',noun,intent,[dict(x=x) for x in groups],multiplier*n


def predict(engine,arm,data):
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    if Path(sys.modules['solve'].__file__).resolve()!=engine.resolve()/'src/solve.py':
        raise ValueError('Wrong engine')
    override = None
    if arm in ('disabled','inverted'):
        from relation_constructions import Constructions
        override = Constructions()
        if arm=='inverted':
            examples = json.loads((engine/'src/comparison_lessons.json').read_text())
            for _,_,observations in examples:
                for case in observations:
                    case[-1] = not case[-1]
            override = override.extend(examples)
    output = {}
    for domain,samples in data.items():
        records = output[domain] = []
        for sample in samples:
            for _,_,intent,rows,_ in questions(domain,sample):
                session = Session()
                if override is not None:
                    session.world.constructions = override
                spec = {'from':'items','intent':intent,'fields':list(rows[0]),
                        'goal':'number' if len(rows[0])==1 else 'flag'}
                r = session.submit({'world':{'observe':{'items':rows},'relation':spec}})
                records.append([r['answer'],r.get('chosen',{}).get('steps'),bool(r.get('grounding'))])
    return output


def summarize(record):
    if record['revisions']!=REVISIONS:
        raise ValueError('Mismatched revisions')
    result = {}
    for domain in FILES:
        samples = record['samples'][domain]
        if len(samples)!=24:
            raise ValueError('Changed sample count')
        result[domain] = {}
        for arm in ARMS:
            counts = {}
            predictions = iter(record['predictions'][arm][domain])
            for sample in samples:
                hits = {}
                for mode,_,_,_,expected in questions(domain,sample):
                    value,_,bound = next(predictions)
                    good = type(value)==type(expected) and value==expected
                    entry = counts.setdefault(mode,dict(exact=0,correct=0,total=0,bound=0))
                    entry['correct'] += good
                    entry['total'] += 1
                    entry['bound'] += bound
                    hits[mode] = hits.get(mode,True) and good
                for mode,hit in hits.items():
                    counts[mode]['exact'] += hit
            if next(predictions,None) is not None:
                raise ValueError('Excess replies')
            result[domain][arm] = counts
    return result


def run(root,data):
    samples = extract(data)
    runs = {}
    for arm in ARMS:
        key = arm if arm in REVISIONS else 'candidate'
        engine = root/(key+'-engine')
        if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=REVISIONS[key]
                or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
            raise ValueError('Changed engine')
        runs[arm] = json.loads(subprocess.check_output(
            [sys.executable,'-BS',__file__,engine,'--predict',arm],input=json.dumps(samples),text=True))
    return dict(revisions=REVISIONS,samples=samples,predictions=runs)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--data',type=Path,default=Path('data'))
    parser.add_argument('--predict',choices=ARMS)
    args=parser.parse_args()
    result = predict(args.root,args.predict,json.load(sys.stdin)) if args.predict else run(args.root,args.data)
    print(json.dumps(result))
