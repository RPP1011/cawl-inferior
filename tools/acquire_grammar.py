"""Retrieve pinned library references and induce numeric grammar without task data."""
import argparse
import ast
from hashlib import sha256
import json
import operator
from pathlib import Path
import random
import re
import statistics
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from library_index import symbols
from rulelab.relational.induction import learn
from shared_world import SharedWorld

HOST = 'https://raw.githubusercontent.com/'
SOURCES = {
    'stdtypes.rst':('python/cpython/v3.13.2/Doc/library/',
        '584a7e46f33d33e22df0d72d2e53cd4f20b68df9efdfb29a71f5f8061d2b0f4b'),
    'statistics.rst':('python/cpython/v3.13.2/Doc/library/',
        '97a7ce318597d6cb9a7f8bfc1f123cd70077249bef13e21e58e1334a72902bbb'),
    'fromnumeric.py':('numpy/numpy/v2.1.3/numpy/_core/',
        '0c0ee085a034eaf67eae5260b1bf1abc6c2825edde68974a3c642e1f07481b8d'),
    'expanding.py':('pandas-dev/pandas/v2.2.3/pandas/core/window/',
        '3277a99a9ade798d75397f674078f94f181876738f248442f82af73320e70b7f'),
}


def retrieve(folder,name):
    prefix,digest = SOURCES[name]
    url = HOST+prefix+name
    path = folder/name
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(url,timeout=35) as stream:
            data = stream.read(500000)
    if sha256(data).hexdigest()!=digest:
        raise ValueError('Changed document '+name)
    if not path.exists():
        path.write_bytes(data)
    return data.decode(),url,digest


def definitions(name,text):
    """Read only table cells, prose and docstring metadata. Never run downloads."""
    if name=='stdtypes.rst':
        for line,row in enumerate(text.splitlines(),1):
            cells = [field.strip().strip(chr(96)) for field in row.strip('|').split('|')]
            if len(cells)==2 and cells[0] in ('<','<=','>','>=','==','!='):
                phrase = cells[1]
                yield line,cells[0],list(dict.fromkeys([phrase,phrase.removeprefix('strictly ')])),None
    elif name=='statistics.rst':
        for m in re.finditer(r'^\.\. function:: (\w+)\(.*?\)\n\n   Return the ([a-z ]+?)(?: of | \()',text,re.M):
            body = text[m.end():].partition('.. function::')[0]
            aliases = re.findall(r'commonly called "(?:the )?([a-z ]+)"',body)
            yield text.count('\n',0,m.start())+1,m[1],[m[2],*aliases],None
    elif name=='fromnumeric.py':
        for symbol,kind,_,line,_,summary in symbols(name,text.encode()):
            if kind!='function':
                continue
            caption = re.sub(r'^(?:Return|Compute) the ','',summary)
            phrase = re.split(r' \(| along | over | of (?:the |an )?(?:array|elements)',caption)[0]
            if re.fullmatch('[A-Za-z ]{3,50}',phrase):
                yield line,symbol.split('.')[-1],[phrase.lower()],None
    elif name=='expanding.py':
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node,ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec,ast.Call):
                    continue
                attrs = {k.arg:k.value.value for k in dec.keywords if isinstance(k.value,ast.Constant)}
                if attrs.get('agg_method')!=node.name or not attrs.get('aggregation_description'):
                    continue
                phrase = attrs['window_method']+' '+attrs['aggregation_description']
                # Validate a printed trace as well as observations from a local API.
                raw = ast.get_source_segment(text,dec)
                m = re.search(r'>>> ser = pd.Series\((\[[0-9, ]+\]),.*\n\s*>>> ser\.expanding\(\)\.(\w+)\(\)\n((?:[ \t]*[a-z]\s+[\d.]+\n)+)',raw)
                if m and m[2]==node.name:
                    yield dec.lineno,node.name,[phrase],(ast.literal_eval(m[1]),[float(line.split()[1]) for line in m[3].splitlines()])


def references():
    """Only local, explicitly supported, numeric API signatures act as teachers."""
    import numpy as np
    import pandas as pd
    binary = {'<':operator.lt,'>':operator.gt,'<=':operator.le,'>=':operator.ge,
              '==':operator.eq,'!=':operator.ne}
    return {
        'stdtypes.rst':{sym:(lambda pair,f=f:f(*pair)) for sym,f in binary.items()},
        'statistics.rst':{k:getattr(statistics,k) for k in
            ('mean','median','median_high','median_low','mode','pvariance','pstdev','variance','stdev')},
        'fromnumeric.py':{k:(lambda xs,f=getattr(np,k):f(np.array(xs,dtype=float)).tolist())
            for k in ('mean','min','max','prod','sum','ptp','var','std','cumprod','cumsum')},
        'expanding.py':{k:(lambda xs,k=k:getattr(pd.Series(xs).expanding(),k)().tolist())
            for k in ('min','max','mean','sum','median')},
    }


def probes(binary):
    if binary:
        return [(2,5),(3,3),(7,1)],[(-4,-3),(-5,-5),(0,-1),(2.25,2.26),(4.1,4.1)]
    examples = [[8,3,-4,0,6],[2,1],[-3,5,2],[5,5,5],[2,4,7,9,3,-1]]
    rng = random.Random(45681)
    checks = [[0,0],[4.5,-2,3],[-9,-1,-7,-3]] + [
        [rng.randint(-9,9) for _ in range(rng.randint(2,8))] for _ in range(21)]
    return examples,checks


def search(folder,query=''):
    """Search the reference catalog by an optional phrase or API substring."""
    apis = references()
    for name in SOURCES:
        text,url,digest = retrieve(folder,name)
        for line,api,phrases,printed in definitions(name,text):
            if api not in apis[name] or query.casefold() not in ' '.join([api,*phrases]).casefold():
                continue
            teacher = apis[name][api]
            train,test = probes(name=='stdtypes.rst')
            pairs = [(x,teacher(x)) for x in train]
            if printed:
                if teacher(printed[0])!=printed[1]:
                    raise ValueError('Documentation conflicts with local implementation')
                pairs.append(printed)
            evidence = dict(id=f'{name}:{line}',url=url+'#L'+str(line),digest=digest,
                            api=api,phrases=' | '.join(phrases))
            yield evidence,pairs,[(x,teacher(x)) for x in test]


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cache',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--query',default='')
    cli.add_argument('--observations',type=Path)
    args = cli.parse_args()
    args.cache.mkdir(parents=True,exist_ok=True)
    lessons = list(search(args.cache,args.query))
    if args.observations:
        import numpy,pandas
        args.observations.write_text(json.dumps(dict(python=sys.version.split()[0],
            numpy=numpy.__version__,pandas=pandas.__version__,lessons=lessons),indent=2)+'\n')
    state,payload = learn(SharedWorld(),lessons)
    # The artifact is a projection of the same world records used for review.
    assert all(list(state.tables['grammar_'+k].rows)==v for k,v in payload.items())
    args.out.write_text(json.dumps(payload,indent=2,sort_keys=True)+'\n')
    for r in payload['evidence']:
        print(r['phrases'],r['status'],r['operation'])
    print(len(payload['bindings']),'bindings',sha256(args.out.read_bytes()).hexdigest())
