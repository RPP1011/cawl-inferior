"""Join the frozen replay and evaluator records after inference."""
import argparse
from collections import Counter
import json
from pathlib import Path

from growth_ablation import collect, scores
from growth_report import REVISIONS, transfer
from mbpp_grade import statuses
from plus_grade import digest, frozen


def status(row, pair):
    if not row['submitted']:
        return 'abstain'
    if pair[0]!='pass':
        return 'failed base'
    return 'passed plus' if pair[1]=='pass' else 'base only'


def state(record, stage):
    if stage not in record:
        return 'skipped'
    table = record[stage]
    if not table.get('checked'):
        return 'empty'
    if table['selected']:
        return 'selected'
    if table['exact']:
        return 'unresolved'
    return 'no fit'


def diagnosis(row):
    if row['after']!='abstain':
        return row['after']
    if 'examples' not in row:
        return 'no parsed request'
    if not row['examples']:
        return 'no examples'
    stages = [state(row,stage) for stage in ('views','policy','composition')]
    if 'unresolved' in stages:
        return 'unresolved'
    if 'no fit' in stages:
        return 'no fit'
    if 'selected' in stages:
        return 'missing entry point'
    return 'no world proposals'


def summary(rows):
    def counts(field, subset):
        return dict(Counter(field(r) for r in subset))
    def stage_counts(stage, subset):
        return counts(lambda r:state(r,stage),subset)
    misses = [r for r in rows if r['before']=='abstain']
    gains = [r for r in rows if r['before']!='passed plus' and r['after']=='passed plus']
    failed = [r for r in rows if r['before'] in ('base only','failed base')]
    blanks = [r for r in rows if r['after']=='abstain']
    return dict(total=len(rows),examples=counts(lambda r:str(r.get('examples','unparsed')),rows),
                outcomes=counts(diagnosis,rows),composition=stage_counts('composition',rows),
                previous_abstentions=stage_counts('composition',misses),
                previous_wrong_submissions=counts(lambda r:r['after'],failed),
                bypass_probe_on_previous_errors=stage_counts('bypass_probe',failed),
                plus_gains=len(gains),gains_with_multiple_examples=sum(r['examples']>=2 for r in gains),
                abstentions_with_catalog_paths=sum(bool(r.get('catalog_probe',{}).get('enumerated')) for r in blanks),
                abstentions_with_catalog_fit=sum(bool(r.get('catalog_probe',{}).get('exact')) for r in blanks))


def analyze(root, diagnostic):
    replay = json.loads((diagnostic/'replay.json').read_text())
    one = diagnostic/'one'
    sensitivity = scores(root,one)
    _, samples, runs = collect(root,one)
    pairs = statuses(json.loads((one/'grades.json').read_text())['grades'],samples)
    mb = transfer(root/'transfer')
    grades = {(t,h):[b,p] for t,h,b,p in
              json.loads((root/'transfer/grades.json').read_text())['grades']}
    output = {}
    for name,folder in [('he',root),('mb',root/'transfer/raw')]:
        dataset = output[name] = {}
        for arm,commit in REVISIONS.items():
            meta,trace,sources = frozen(folder/arm)
            if meta['commit']!=commit or len(replay[name])!=len(trace):
                raise ValueError('Unmatched revision or count')
            for t,source in zip(trace,map(json.loads,sources.splitlines()),strict=True):
                tid = t['task_id']
                r = replay[name][tid]
                if (t['prompt_sha256']!=r['prompt_sha256'] or
                        (arm=='candidate' and r['reply_sha256']!=t['reply_sha256'])):
                    raise ValueError('Unmatched replay')
                key = tid,digest(source['solution'])
                outcome = status(t, (pairs if name=='he' else grades)[key])
                if arm=='baseline':
                    dataset[tid] = dict(**r,before=outcome)
                else:
                    row = dataset[tid]
                    row.update(after=outcome,source=source['solution'],route=t['route'],
                               signals=t['trace'].get('signals',[]))
                    row['diagnosis'] = diagnosis(row)
                    if tid in replay['illustrations']:
                        row['illustration'] = replay['illustrations'][tid]
    first_trace,first_keys = runs['first','candidate']
    _,_,sources = frozen(one/'candidate')
    for t,src in zip(first_trace,map(json.loads,sources.splitlines()),strict=True):
        tid = t['task_id']
        output['he'][tid].update(first=status(t,pairs[first_keys[tid]]),first_source=src['solution'])
    stats = {suite:summary(list(data.values())) for suite,data in output.items()}
    stats.update(sensitivity=sensitivity,mbpp_pair=mb)
    return stats,output


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('diagnostic',type=Path)
    cli.add_argument('--html',type=Path)
    args = cli.parse_args()
    stats,details = analyze(args.root,args.diagnostic)
    if args.html:
        page = Path(__file__).with_name('growth_explorer.html').read_text()
        records = json.dumps({**details['mb'],**details['he']},separators=(',',':'))
        args.html.write_text(page.replace('/*RECORDS*/{}',records.replace('<',r'\u003c')))
    print(json.dumps(stats,indent=2))
