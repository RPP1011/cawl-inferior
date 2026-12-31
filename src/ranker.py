"""One interface for chat and evaluation. No dataset name or answer key is passed to rank()."""
from pathlib import Path
import json,sys,math,re,time
import reason,plausibility,science
from reason import HERE
def rank(q,opts,*,simple=None,use_science=True,use_math=True):
    base=reason.choose(q,opts) if simple is None else simple
    if use_math and sum(bool(re.search(r'\d',c)) for c in opts)>=2:
        import quantitative
        math_scores=quantitative.rank(q,opts)
        if math_scores and max(math_scores)>min(math_scores):return math_scores,'quantities',[]
    p=plausibility.rank(q,opts)
    if p is not None and max(p)-min(p)>1e-6 and all(math.isfinite(x) for x in p):
        return p,'events',[]
    if use_science and science.uses(q,opts) and all((science.kb/f).is_file() for f in ('dict','retrieve','locations','postings','sentences')):
        result,ids=science.evidence(q,opts,base)
        return result,'sentences',ids
    return base,'lexicon',[]
