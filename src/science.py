from pathlib import Path
import subprocess, math, functools,struct
from reason import bag,polarity,HERE
kb=HERE/'kb'
@functools.cache
def reader():
    return subprocess.Popen([str(kb/'retrieve')],cwd=HERE,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def query(q,opts):
    tokens=bag(q);shared=set.intersection(*[bag(c) for c in opts]) if len(opts)>1 else set()
    tokens|=shared
    fields=[tokens]+[bag(c)-tokens for c in opts]
    s='\t'.join(' '.join(sorted(v)) or '-' for v in fields)
    handle=reader();handle.stdin.write(s+'\n');handle.stdin.flush()
    row=handle.stdout.readline().split()
    if len(row)!=2*len(opts):raise ValueError(row)
    return list(map(float,row[::2])),list(map(int,row[1::2]))
def cite(n):
    if not n:return ''
    with (kb/'locations').open('rb') as f:
        f.seek((n-1)*8);a,b=struct.unpack('<QQ',f.read(16))
    with (kb/'sentences').open('rb') as f:
        f.seek(a);return f.read(b-a).decode(errors='replace').strip()
def uses(q,opts):
    return not ('\n' in q or '_' in q or len(opts)<3 or len(q)>550 or sum(len(c) for c in opts)>460 or ':' in q and not q.endswith('?') or sum(any(x.isdigit() for x in c) for c in opts)>len(opts)/2)
def evidence(q,opts,scores):
    r,ids=query(q,opts)
    biggest=max(r)
    if not biggest:return scores,ids
    return [polarity(q)*(v/biggest)*min(6.,biggest*.68)+math.tanh(.65*a) for v,a in zip(r,scores)],ids
