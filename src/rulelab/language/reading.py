"""Input syntax is separate from choosing and evaluating an interpretation."""
from dataclasses import dataclass
from functools import lru_cache
import re

from rulelab.language import primitives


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
    changes: tuple = ()


def bind(world,request):
    """One authority per request. An unknown result cannot switch authorities."""
    if request.text.split(maxsplit=1)[:1]==['/call'] and request.mode=='text':
        return Bound(request,'open')
    if request.mode in ('entailment','equivalence'):
        return Bound(request,'pair')
    from rulelab.language.records import ground
    bound = ground(world,request)
    if bound is not None:
        return bound
    if request.mode=='understand':
        return Bound(request,'understand')
    if request.mode=='world' or ((world.facts or world.scene)
                                and len(request.stem)<=1200 and request.stem.endswith('?')):
        return Bound(request,'world')
    if len(request.text)<=10000:
        operator = primitives.primitive(request.stem,request.choices)
        if operator:
            return Bound(request,'primitive',(operator,))
        if request.choices:
            return Bound(request,'options')
        if 'valid or invalid' in request.stem:
            return Bound(request,'inference')
        if 'plausible' in request.stem or re.search(r'\n- (?:yes|no)',request.stem,re.I):
            return Bound(request,'binary')
    return Bound(request,'open')


@lru_cache(maxsize=1)
def semantic_memory():
    from concepts.memory import Memory
    return Memory('full')


def classify(request):
    from concepts.relations import equivalent, infer
    right, = request.choices
    fn = infer if request.mode=='entailment' else equivalent
    try:
        evidence = fn(request.stem,right,semantic_memory())
    except FileNotFoundError as exc:
        raise ValueError('Install the semantic tables to compare text pairs.') from exc
    return dict(source='semantic',answer=evidence.pop('pred'),evidence=evidence)


def resolve(world,bound,chat):
    """Execute the bound query once, keeping the supporting readings visible."""
    from rulelab import unified
    import special, reason
    r = bound.request
    if bound.route=="records":
        from rulelab.language.records import decide
        result = decide(world,bound)
    elif bound.route=="pair":
        result = classify(r)
    elif bound.route=='understand':
        result = unified.solve(r.text) or dict(answer=None)
    elif bound.route=='world':
        result = world.respond(None,question=r.stem,options=r.choices)
    elif bound.route=='primitive':
        operator, = bound.programs
        value = primitives.evaluate(operator)
        if value is None:
            return dict(answer=None,source='logic',status='unknown',operator=operator[0])
        if r.choices:
            return choose(r,value,'logic',operator=operator[0])
        result = dict(answer=str(value),source='logic',operator=operator[0])
    elif bound.route=='options':
        import ranker
        choices = list(r.choices)
        if len(choices)>36:
            return dict(answer=None,source='choice',status='unknown')
        if selection:=special.decide(r.stem,choices):
            i,source = choices.index(selection),'choice'
        else:
            scores,source,_ = ranker.rank(r.stem,choices)
            i = reason.predict(r.stem,choices,scores)
        answer = choices[i]
        if r.mode=='text':
            source = 'choice'
            label = '('+chr(i+65)+')'
            answer = label if 'only the final' in r.text.lower() or 'only the letter' in r.text.lower() else label+' '+answer
        result = dict(answer=answer,source=source,index=i)
    elif bound.route=='inference':
        value = special.syllogism(r.stem)
        result = dict(answer=value,source='inference')
    elif bound.route=='binary':
        value = special.sport(r.stem) if 'plausible' in r.stem else None
        if value:
            result = dict(answer=value,source='sport')
        else:
            result = dict(answer='No' if reason.polarity(r.stem)<0 else 'Yes',source='binary')
    elif bound.route=='open':
        from rulelab.language import proposals
        chat.trace = []
        answer,source = proposals.propose(chat,r)
        result = dict(answer=answer,source=source)
    else:
        raise ValueError('Unknown language interpretation.')
    if r.grammar:
        result = dict(result,grammar=r.grammar)
    return result


def choose(request,value,source,**evidence):
    """Bind a computed answer to one choice, without letting the options alter the computation."""
    from logic import NUM, normalize
    raw = str(value)
    forms = {normalize(raw)}
    if type(value)==int and 0<=value<len(NUM):
        forms.add(NUM[value])
    if re.fullmatch(r'\([A-Z]\)',raw):
        matches = [i for i in range(len(request.choices)) if i==ord(raw[1])-65]
    else:
        matches = [i for i,v in enumerate(request.choices) if normalize(v) in forms]
    result = dict(evidence,source=source,answer=None,value=value)
    if len(matches)!=1:
        return dict(result,status='unknown',reason='No unique choice matches the computed answer.')
    i, = matches
    return dict(result,index=i,answer=('('+chr(65+i)+')' if request.mode=='text' else request.choices[i]))
