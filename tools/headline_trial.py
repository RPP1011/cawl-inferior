"""Paired rerun of the six headline samples in docs/evaluation.md."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = dict(release='47884e04edd91a44e0e36c7cc0f6351185a2eeed',
                 engine='8a687fde048a884e32677cd7253d051086259d82')
SIZES = dict(BBH=276,bAbI=320,SCAN=128,SICK=512,PAWS=512,HumanEval=164)
ORIGINAL = 'b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def sick_mirror(folder):
    """Recover only the original test fields used by replay.pairs."""
    from io import StringIO
    from zipfile import ZipFile, ZIP_DEFLATED
    import pyarrow.parquet as pq
    path = folder/'sick.parquet'
    if digest(path)!='4926985a232bd0d221af60e729693351bad7ba09e2ac7297079dc34018095830':
        raise ValueError('Unexpected SICK test mirror')
    rows = pq.read_table(path).to_pylist()
    if len(rows)!=4906 or len({r['id'] for r in rows})!=len(rows):
        raise ValueError('Incomplete SICK test set')
    labels = ('ENTAILMENT','NEUTRAL','CONTRADICTION')
    buf = StringIO()
    writer = csv.writer(buf,delimiter='\t',lineterminator='\n')
    writer.writerow(['pair_ID','sentence_A','sentence_B','entailment_label','SemEval_set'])
    for r in rows:
        writer.writerow([r['id'],r['sentence_A'],r['sentence_B'],labels[r['label']],'TEST'])
    with ZipFile(folder/'SICK.zip','x',ZIP_DEFLATED) as archive:
        archive.writestr('SICK.txt',buf.getvalue())


def archived():
    data = {k:{} for k in SIZES}
    with (ROOT/'benchmarks/outcomes.csv').open() as f:
        for row in csv.DictReader(f):
            data[row['benchmark']][row['id']] = int(row['Cawl Inferior'])
    if {k:len(v) for k,v in data.items()}!=SIZES:
        raise ValueError('Changed sample')
    return data


def predictions(replay,path,out):
    if digest(path)!=ORIGINAL:
        raise ValueError('Expected original HumanEval archive')
    with gzip.open(path,'rt') as f:
        tasks = [(row['task_id'],row['prompt']) for row in map(json.loads,f)]
    if len(tasks)!=164 or len({key for key,_ in tasks})!=164:
        raise ValueError('Incomplete prompts')
    dest = out/'predictions.jsonl'
    with dest.open('x') as f:
        for task,prompt in tasks:
            r = replay.Session().submit({'text':prompt})
            print(json.dumps(dict(key=task,answer=r['answer'],source=r['source'],
                                  prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())),file=f)
    return dict(predictions_sha256=digest(dest),dataset_sha256=ORIGINAL)


def evaluate(root,arm,name):
    engine = (root/arm).resolve()
    rev = REVISIONS[arm]
    def git(*args):
        return subprocess.check_output(['git','-C',engine,*args],text=True).strip()
    if git('rev-parse','HEAD')!=rev or git('diff','HEAD','--name-only','--','src','tools','benchmarks'):
        raise ValueError('Wrong or changed engine')
    sys.path.insert(0,str(engine/'tools'))
    import replay
    import scan
    if (replay.ROOT!=engine or scan.ROOT!=engine or
            Path(sys.modules['solve'].__file__).resolve()!=engine/'src/solve.py'):
        raise ValueError('Mixed checkout')
    folder = root/'input'
    out = root/(arm+'-results')
    out.mkdir(exist_ok=True)
    ids = set(archived()[name])
    if name=='HumanEval':
        result = predictions(replay,folder/'HumanEval.jsonl.gz',out)
    elif name=='SCAN':
        rows = [scan.evaluate(folder/'SCAN',split,1024,True) for split in scan.SPLITS]
        if any(s['tested']!=32 for s in rows) or len(rows)!=4:
            raise ValueError('Incomplete SCAN sample')
        result = dict(splits=rows)
    else:
        if name=='bAbI':
            stream = replay.babi(folder/'babi.tar.gz',ids)
        elif name=='BBH':
            stream = replay.bbh(folder/'bbh',ids)
        elif name=='SICK':
            stream = replay.pairs(folder/'SICK.zip',ids,name)
        else:
            stream = replay.pairs(folder/'test.parquet',ids,name)
        items = list(stream)
        outcomes = {key:int(value) for key,value in items}
        if outcomes.keys()!=ids or len(items)!=len(ids):
            raise ValueError('Unmatched sample')
        result = dict(outcomes=outcomes)
    with (out/(name+'.json')).open('x') as f:
        json.dump(dict(revision=rev,**result),f,sort_keys=True,indent=2)
    print(arm,name,sum(result.get('outcomes',{}).values()) if 'outcomes' in result else result)


def openai_check(root,execution):
    """Run pinned upstream check_correctness with full functions in an isolated container."""
    from plus_grade import isolated_grade
    from plus_run import function_names
    if digest(execution)!='79901c6f5b59701c465b164aed290fa53abc35abc80a5378fc10f4dac1f9a84c':
        raise ValueError('Expected openai/human-eval b9453e8 execution.py')
    archive = root/'input/HumanEval.jsonl.gz'
    if digest(archive)!=ORIGINAL:
        raise ValueError('Wrong dataset')
    with gzip.open(archive,'rt') as f:
        tasks = list(map(json.loads,f))
    jobs = {}
    for arm in REVISIONS:
        folder = root/(arm+'-results')
        path = folder/'predictions.jsonl'
        meta = json.loads((folder/'HumanEval.json').read_text())
        if digest(path)!=meta['predictions_sha256'] or meta['revision']!=REVISIONS[arm]:
            raise ValueError('Changed prediction file')
        with path.open() as stream:
            for task,pred in zip(tasks,map(json.loads,stream),strict=True):
                if (task['task_id']!=pred['key'] or
                        hashlib.sha256(task['prompt'].encode()).hexdigest()!=pred['prompt_sha256']):
                    raise ValueError('Mismatched prompt')
                answer = pred['answer']
                if task['entry_point'] not in function_names(answer):
                    continue
                key = task['task_id']+'/'+hashlib.sha256(answer.encode()).hexdigest()
                jobs[key] = (task,'\n'+answer+'\n')
    # The upstream reliability guard expects module globals. Import the
    # pinned file inside the temporary Docker filesystem as a regular module.
    worker = 'source = '+repr(execution.read_text())+r'''
import sys,json
from pathlib import Path
import importlib.util
path = Path('/tmp/execution.py')
path.write_text(source)
spec = importlib.util.spec_from_file_location("execution",path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
check_correctness = module.check_correctness
smoke = dict(task_id="fixture",prompt="",entry_point="f",test="def check(f): assert f()==1")
if not check_correctness(smoke,"def f(): return 1",3.0)["passed"]:
    raise RuntimeError("Upstream grader failed positive control")
jobs,_ = json.load(sys.stdin)
verdicts = {}
for key,(task,completion) in jobs.items():
    verdicts[key] = check_correctness(task,completion,3.0)['result']
print('\nCAWL_EVALPLUS_RESULT='+json.dumps(verdicts))
'''
    image,seconds,grades = isolated_grade(jobs,'',worker)
    if grades.keys()!=jobs.keys() or not any(v=='passed' for v in grades.values()):
        raise ValueError('Incomplete grades')
    print(len(grades),'distinct submissions in',seconds,'seconds')
    with (root/'openai.json').open('x') as f:
        json.dump(dict(image=image,seconds=seconds,grades=grades),f,indent=2,sort_keys=True)


def report(root):
    reference = archived()
    openai = json.loads((root/'openai.json').read_text())
    upstream = openai['grades']
    seen = set()
    scores = {}
    for arm,rev in REVISIONS.items():
        folder = root/(arm+'-results')
        def read(name):
            return json.loads((folder/(name+'.json')).read_text())
        results = {}
        for task,n in SIZES.items():
            record = read(task)
            if record['revision']!=rev:
                raise ValueError('Wrong engine')
            if task=='SCAN':
                splits = record['splits']
                if ([s['split'] for s in splits]!=['addprim_jump','length','simple','addprim_turn_left']
                        or any(s['tested']!=32 or s['seed']!=1024 or not 0<=s['correct']<=32 for s in splits)):
                    raise ValueError('Incorrect sample')
                results[task] = dict(correct=sum(s['correct'] for s in splits),splits=splits)
                continue
            if task=='HumanEval':
                path = folder/'predictions.jsonl'
                if record['dataset_sha256']!=ORIGINAL or record['predictions_sha256']!=digest(path):
                    raise ValueError('Changed HumanEval data')
                separate = read('grades')
                if separate.keys()!={'HumanEval/'+i for i in reference[task]}:
                    raise ValueError('Mismatched project grades')
                hashes = {k:h for h,k in (line.split() for line in
                    (ROOT/'benchmarks/humaneval.sha256').read_text().splitlines())}
                observations,changed,disagreements = {},[],[]
                for row in map(json.loads,path.read_text().splitlines()):
                    key = row['key']
                    i = key.split('/')[-1]
                    if i in observations or key not in separate:
                        raise ValueError('Invalid or duplicate prediction ID')
                    answer_sha = hashlib.sha256(row['answer'].encode()).hexdigest()
                    pair = key+'/'+answer_sha
                    if hashes[i]!=answer_sha:
                        changed.append(i)
                    status = upstream.get(pair,'no_function')
                    if (status=='no_function')!=(separate[key]=='no_function'):
                        raise ValueError('Inconsistent submission coverage')
                    if status!='no_function':
                        seen.add(pair)
                    observations[i] = int(status=='passed')
                    if observations[i]!=(separate[key]=='pass'):
                        disagreements.append(i)
                results[task] = dict(changed_source=changed,project_grader=dict(Counter(separate.values())),
                                     grader_disagreements=disagreements,sha256=digest(path))
            else:
                results[task] = {}
                observations = record['outcomes']
            if observations.keys()!=reference[task].keys() or not set(observations.values())<={0,1}:
                raise ValueError('Invalid or incomplete outcomes')
            results[task].update(correct=sum(observations.values()),
                gains=[k for k,v in observations.items() if v>reference[task][k]],
                losses=[k for k,v in observations.items() if v<reference[task][k]])
        scores[arm] = dict(revision=rev,suites=results,clarification=read('clarify'),
                           extra_jump=read('scan-full'))
    if seen!=upstream.keys():
        raise ValueError('Extra or unmatched grades')
    return dict(original={k:dict(correct=sum(v.values()),count=len(v)) for k,v in reference.items()},
                evaluator_image=openai['image'],distinct_submissions=len(seen),**scores)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--run',nargs=2,metavar=('ARM','TASK'))
    action.add_argument('--openai',type=Path)
    action.add_argument('--sick-mirror',action='store_true')
    args = cli.parse_args()
    if args.run:
        arm,name = args.run
        if arm not in REVISIONS or name not in SIZES:
            cli.error('Use release or engine and a recorded benchmark name')
        evaluate(args.root,arm,name)
    elif args.openai:
        openai_check(args.root,args.openai)
    elif args.sick_mirror:
        sick_mirror(args.root/'input')
    else:
        print(json.dumps(report(args.root),indent=2))
