"""Measure overlap between grounded feature columns in the request-local world."""
import re

from rulelab.composition import item, literal
from rulelab.language.derivation import Inputs, op


def intersection(xs,ys):
    return op('filter',xs,op('contains',ys,item(xs)))


def common(xs,ys):
    return op('>',op('size',intersection(xs,ys)),literal(0))


def lead(name,kinds):
    """Return an unambiguous, typed article lead. Missing data is not a zero score."""
    from reason import lookup
    for title in [name,*(f'{name} ({k})' for k in kinds)]:
        rows = {body[:300] for _,body,source in lookup(title) if source!='WordNet'
                and any(re.search(r'\b'+k+r'\b',body[:140],re.I) for k in kinds)}
        if rows:
            body, = rows
            return title,body
    raise ValueError('Missing article.')


def similarity(kind,names,choices):
    from reason import bag
    kinds = ('movie','film') if kind in ('movie','film') else (kind,)
    inputs = Inputs()
    def features(name):
        title,description = lead(name,kinds)
        tokens = bag(description)-bag(title)-bag(' '.join(kinds))
        return inputs.observe('library: '+title,sorted(tokens))
    references = [features(n.strip()) for n in names.split(',')]
    if not 1<=len(references)<=8 or len(choices)>12:
        raise ValueError('Too many comparisons.')
    options = [features(n) for n in choices]
    scores = []
    for candidate in options:
        scores.append(op('sum',op('stack',*(op('size',intersection(r,candidate)) for r in references))))
    # Ties, including no common features, have no unique winner.
    best = op('high',op('stack',*scores))
    return inputs.finish(op('flags',*(op('==',s,best) for s in scores)),'unique')


SPORT = re.compile(r'\b(?:american football|basketball|baseball|ice hockey|tennis|soccer|golf|cricket|rugby)\b')


def compatibility(statement):
    """Join biographical and action domains. Avoid polarity defaults on missing facts."""
    from reason import lookup, senses
    entity,action = re.fullmatch(r"([A-Z][\w'.-]+(?: [A-Z][\w'.-]+){1,3}) (.+)",statement.strip(' .')).groups()
    if re.search(r'\b(?:never|not|no|without|watch\w*|mention\w*)\b',action.lower()):
        raise ValueError('Unsupported action scope.')
    domains = {s for _,body,source in lookup(entity) if source!='WordNet'
               for s in SPORT.findall(body[:180].lower())}
    sport, = domains
    words = re.findall(r'\w+',action.lower())
    if not 1<=len(words)<=16:
        raise ValueError('Expected one short action.')
    matches = {}
    for n in (3,2,1):
        for i in range(len(words)-n+1):
            phrase = ' '.join(words[i:i+n])
            for _,_,offset,_,definition in senses(phrase):
                for category in SPORT.findall(definition.lower()):
                    matches.setdefault(category,(phrase,offset))
        if matches:
            break
    (category,(phrase,offset)), = matches.items()
    inputs = Inputs()
    person = inputs.observe('library: '+entity,[sport])
    activity = inputs.observe('WordNet: '+phrase+' '+str(offset),[category])
    return inputs.finish(common(person,activity),'yesno')
