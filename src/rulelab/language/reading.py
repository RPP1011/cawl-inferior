"""Input syntax is separate from choosing and evaluating an interpretation."""
from dataclasses import dataclass
from functools import lru_cache
import re


@dataclass(frozen=True)
class Request:
    text: str
    stem: str
    choices: tuple = ()
    mode: str = 'text'
    grammar: dict | None = None


def read(text,mode='text',choices=(),grammar=None):
    if not isinstance(text,str):
        raise ValueError('Expected text.')
    t = text.strip()
    if mode=='options' and (len(t)>10000 or not isinstance(choices,list)
            or not 2<=len(choices)<=36 or any(not isinstance(v,str) or len(v)>2000 for v in choices)):
        raise ValueError('Check question and options')
    if mode in ('entailment','equivalence','options') or choices:
        return Request(t,t,tuple(choices),mode,grammar)
    stem = t.partition('\nGive only the final answer')[0].strip()
    parts = re.split(r'(?:^|\n)\s*(?:\([A-Z]\)|[A-Z][.):])\s*',stem)
    if len(parts)>=3:
        stem = parts[0].partition('\nOptions:')[0].strip()
        choices = tuple(o.strip() for o in parts[1:])
    return Request(t,stem,choices,mode,grammar)


def pair(data):
    if (not isinstance(data,dict) or set(data)!={'left','right','relation'}
            or data['relation'] not in ('entailment','equivalence')
            or any(not isinstance(data[k],str) or not 1<=len(data[k].strip())<=4096
                   for k in ('left','right'))):
        raise ValueError('Compare two short texts for entailment or equivalence.')
    return read(data['left'],data['relation'],(data['right'],))


@dataclass(frozen=True)
class Bound:
    request: Request
    route: str
    programs: tuple = ()
    reason: str = ''


def bind(world,request):
    """One authority per request. An unknown result cannot switch authorities."""
    if request.mode in ('entailment','equivalence'):
        return Bound(request,'pair')
    if request.mode=='understand':
        return Bound(request,'understand')
    if request.mode=='world' or ((world.facts or world.scene)
                                and len(request.stem)<=1200 and request.stem.endswith('?')):
        return Bound(request,'world')
    if request.mode=='options':
        return Bound(request,'options')
    return Bound(request,'open')


@lru_cache(maxsize=1)
def semantic_memory():
    from concepts.memory import Memory
    return Memory('full')


def classify(request):
    from concepts.relations import equivalent, infer
    right, = request.choices
    fn = infer if request.mode=='entailment' else equivalent
    evidence = fn(request.stem,right,semantic_memory())
    return dict(source='semantic',answer=evidence.pop('pred'),evidence=evidence)


def resolve(world,bound,chat):
    """Execute the bound query once, keeping the supporting readings visible."""
    from rulelab import unified
    from rulelab.language import proposals
    r = bound.request
    if bound.route=="pair":
        result = classify(r)
    elif bound.route=='understand':
        result = unified.solve(r.text) or dict(answer=None)
    elif bound.route=='world':
        result = world.respond(None,question=r.stem,options=r.choices)
    elif bound.route=='options':
        import ranker, reason
        choices = list(r.choices)
        scores,source,_ = ranker.rank(r.stem,choices)
        i = reason.predict(r.stem,choices,scores)
        result = dict(answer=choices[i],source=source,index=i)
    elif bound.route=='open':
        chat.trace = []
        answer,source = proposals.propose(chat,r)
        result = dict(answer=answer,source=source)
    else:
        raise ValueError('Unknown language interpretation.')
    if r.grammar:
        result = dict(result,grammar=r.grammar)
    return result
