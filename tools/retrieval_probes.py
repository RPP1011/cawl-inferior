"""Fresh numeric paraphrases. Compare table interpretation with Python generation."""
import argparse
import json
from pathlib import Path
from random import Random
import statistics
import subprocess
import sys

from retrieval_trial import REVISIONS

STYLES = ('direct','rephrased','descriptive')
DEMO = [2,6,-3,9]


def means(xs):
    return [sum(xs[:i])/i for i in range(1,len(xs)+1)]


TASKS = {
    'lexical-count': ('number',lambda a:sum(x>3 for x in a),
        'Count measurements strictly greater than three.',
        'How many readings are greater than 3?',
        'How many readings exceed three?'),
    'lexical-sum': ('number',lambda a:sum(x for x in a if x<=4),
        'Sum the readings less than or equal to four.',
        'For entries less than or equal to 4, return their total.',
        'Add up readings no higher than four.'),
    'lexical-any': ('flag',lambda a:any(x>=7 for x in a),
        'Is any reading greater than or equal to seven?',
        'Return true if any measurement is greater than or equal to 7.',
        'Does the series ever reach or exceed seven?'),
    'composition-spread': ('number',statistics.pvariance,
        'Calculate the population variance of the readings.',
        'Treat the series as a population and report its variance.',
        'Average the squared distances from the arithmetic mean of this batch.'),
    'composition-deviation': ('number',statistics.pstdev,
        'Return the population standard deviation of these measurements.',
        'For this entire population, calculate its standard deviation.',
        'Find the root mean square distance of readings from their mean.'),
    'composition-range': ('number',lambda a:max(a)-min(a),
        'Compute the range of values in the batch.',
        'What range of values do these temperatures span?',
        'Subtract the coldest temperature from the hottest.'),
    'procedure-series': ('sequence',means,
        'List the expanding mean for this series.',
        'Report the running average after each reading.',
        'After each arrival give the average of everything seen so far.'),
    'procedure-peak': ('number',lambda a:max(means(a)),
        'Return the maximum expanding mean.',
        'What is the highest running average attained?',
        'Of the averages for all nonempty prefixes, report the largest.'),
    'procedure-negative': ('flag',lambda a:any(x<0 for x in means(a)),
        'Is any expanding mean negative?',
        'Does the running mean ever become negative?',
        'Did the average so far ever drop below zero?'),
    'mixed-count': ('number',lambda a:sum(x>2 for x in means(a)),
        'Count expanding mean readings greater than two.',
        'How many times was the running average strictly greater than 2?',
        'Count prefixes whose average exceeds two.'),
    'mixed-variance': ('number',lambda a:statistics.pvariance([x for x in a if x>2]),
        'Find the population variance of entries greater than two.',
        'For readings strictly greater than 2, report the population variance.',
        'Discard readings up to and including two, then average squared deviations from the remaining mean.'),
    'mixed-filter': ('sequence',lambda a:[x for x in means(a) if x<=4],
        'Return expanding mean values less than or equal to four.',
        'Keep each running mean that is less than or equal to 4.',
        'List the averages so far whenever they do not exceed four.'),
}


def tasks():
    for name,(goal,oracle,*phrases) in TASKS.items():
        for style,intent in zip(STYLES,phrases,strict=True):
            yield name+'-'+style,goal,oracle,intent


def inputs():
    # Every case admits a nonempty statistic after filtering.
    rng = Random(710388)
    yield from ([3],[5,5,5,5],[-7,1,4],[4,0,3,7],[2,3,4],[9,-10,5],[0,0,8,0],[3.5,-2,6])
    for _ in range(12):
        xs = rng.choices(range(-9,11),k=rng.randint(2,9))
        xs.insert(rng.randint(0,len(xs)),rng.randint(3,10))
        yield xs


def prompt(intent,oracle):
    return (f'def transform(xs):\n    """{intent}\n'
            f'    transform({DEMO}) == {oracle(DEMO)!r}\n    """')


def emit(engine):
    sys.path.insert(0,str(engine.resolve()/'src'))
    from solve import Session
    from world_execution import validate
    outputs = {}
    for key,goal,oracle,intent in tasks():
        result = Session().submit({'text':prompt(intent,oracle)})
        code = result['answer']
        try:
            validate(code,'transform')
        except ValueError:
            code = None
        values = []
        for xs in inputs():
            response = Session().submit({'world':{'observe':{'meter':[{'v':x} for x in xs]},
                'relation':{'from':'meter','fields':['v'],'intent':intent,'goal':goal}}})
            if not values:
                example = response
            values.append(response['answer'])
        outputs[key] = dict(code=code,table=values,example=example,trace=result.get('trace',{}))
    return outputs


def scores(results,*,first=False):
    def passes(row,mode):
        if first and mode=='python' and any(v.get('timeouts') for v in row['observations']):
            return False
        return row[mode]=='1'*20

    groups = {'all':list(results)}
    for style in STYLES:
        groups[style] = [k for k in results if k.endswith('-'+style)]
    for family in sorted({k.split('-')[0] for k in TASKS}):
        groups[family] = [k for k in results if k.startswith(family+'-')]
    summary = {}
    for group,keys in groups.items():
        row = dict(total=len(keys))
        for arm in REVISIONS:
            success = {mode:{key for key in keys if passes(results[key][arm],mode)}
                       for mode in ('table','python')}
            row[arm] = dict(table=len(success['table']),python=len(success['python']),
                            both=len(success['table'] & success['python']))
        summary[group] = row
    return summary


def run(root):
    outputs,results = {},{}
    for arm,commit in REVISIONS.items():
        engine = root/(arm+'-engine')
        if (subprocess.check_output(['git','-C',engine,'rev-parse','HEAD'],text=True).strip()!=commit
                or subprocess.check_output(['git','-C',engine,'status','--porcelain','--','src'])):
            raise ValueError('Changed engine')
        source = subprocess.check_output([sys.executable,'-BS',__file__,engine,'--emit'],text=True)
        outputs[arm] = json.loads(source)
    sys.path.insert(0,str((root/'candidate-engine/src').resolve()))
    from compositional_code import equal
    from world_execution import Sandbox
    observed = {}
    with Sandbox() as box:
        for key,goal,oracle,intent in tasks():
            row = results[key] = dict(goal=goal,prompt=prompt(intent,oracle))
            for arm in REVISIONS:
                record = outputs[arm][key]
                code = record['code']
                checks = row[arm] = dict(table='',python='',observations=[])
                for xs,value in zip(inputs(),record['table'],strict=True):
                    answer = oracle(xs)
                    checks['table'] += '-' if value is None else str(int(equal(answer,value)))
                    if not code:
                        checks['python'] += '-'
                        continue
                    trial = code,tuple(xs)
                    if trial not in observed:
                        # Count a hard 250 ms sandbox timeout as a failure on the
                        # first pass. Separately report an identical-call replay.
                        for attempt in range(4):
                            result = box.call(code,'transform',dict(args=[xs]))
                            if result.get('error')!='Timeout':
                                break
                        observed[trial] = dict(result,timeouts=attempt+int(result.get('error')=='Timeout'))
                    result = observed[trial]
                    checks['observations'].append({k:result[k] for k in ('error','value','before','after','timeouts')
                                                   if k in result})
                    if 'value' not in result:
                        checks['python'] += 'E'
                    else:
                        ok = result['before']==result['after'] and equal(answer,result['value'])
                        checks['python'] += str(int(ok))
    return dict(revisions=REVISIONS,inputs=list(inputs()),calls=len(observed),results=results,
                first=scores(results,first=True),scores=scores(results),outputs=outputs)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--emit',action='store_true')
    args = cli.parse_args()
    print(json.dumps(emit(args.root) if args.emit else run(args.root),indent=2))
