"""Answer a question from stated facts by filling the gap in its claim."""
from dataclasses import dataclass
import re

from rulelab.language.observe import bears_on
from rulelab.language.word_rules import lexicon, show, stem, tokens

MAX_TEXT = 2000
MAX_FACTS = 24


@dataclass(frozen=True)
class Question:
    """A question and its evidence as (path, text) pairs."""
    text: str
    facts: tuple


def gap(t):
    if isinstance(t,tuple) and t and t[0]=='gap':
        return True
    return isinstance(t,(tuple,frozenset)) and any(map(gap,t))


def unify(pattern,t):
    """The single (value, kind) that makes a pattern equal to a claim, if any."""
    if isinstance(pattern,tuple) and pattern and pattern[0]=='gap':
        return t,pattern[1]
    if type(pattern) is not type(t) or not isinstance(pattern,(tuple,frozenset)) or len(pattern)!=len(t):
        return
    if isinstance(pattern,frozenset):
        pairs = list(zip(pattern-t,t-pattern))
        if len(pattern-t)!=1:
            return
    else:
        pairs = [(a,b) for a,b in zip(pattern,t) if a!=b]
    if len(pairs)==1:
        return unify(*pairs[0])


def parts(text):
    return [s.strip() for s in re.split(r'(?<=[.?!])\s+',text.strip()) if s.strip()]


def verified(value,kind,stated):
    """Is the value known to be of the requested kind?"""
    return (value[0]=='thing' and value[1]==kind[1] and kind[2]<=value[2]
            or ('same',frozenset((value,kind))) in stated)


def current(text,claim):
    """Is this claim worded as something that holds now, such as owns or is?"""
    if claim[0]=='same':
        return True
    return claim[0]=='event' and any(
        w in ('has','have') and claim[1] in ('has','have') or w.endswith('s') and stem(w)==claim[1]
        for _,_,w in tokens(text) or ())


def participants(claim):
    found = set()
    def visit(t):
        if isinstance(t,tuple) and t and t[0]=='thing':
            found.add(t)
        elif isinstance(t,(tuple,frozenset)):
            for x in t:
                visit(x)
    visit(claim)
    return found


def may_change(support,read):
    """A later event about the same things can end a state, as selling ends owning."""
    if not current(support['text'],support['claim']):
        return False
    paths = list(dict.fromkeys(path for path,_,_ in read))
    later = set(paths[paths.index(support['path'])+1:])
    return any(path in later and not current(text,c) and participants(c) & participants(support['claim'])
               for path,text,p in read for c in p.claims)


def introduced(text,surface):
    """After "is", a bare lowercase word may be a description instead of a thing."""
    start = text.find(surface)
    before = [w for _,end,w in tokens(text) if end<=start]
    return not surface[0].islower() or bool(before) and before[-1] in ('the','a','an',"'s")


def answer(question,choices=()):
    """Return (support, reason). Support exists only if one claim gives one answer."""
    words = lexicon()
    asked = [p for p in words.read(question.text,'Q') if sum(map(gap,p.claims))==1]
    if not asked:
        return None,''
    read = [(path,text,p) for path,text in question.facts for p in words.read(text)]
    stated = {c for _,_,p in read for c in p.claims}
    options = [words.things(c) for c in choices]
    found,unmatched,denied,untyped = {},{},set(),False
    for q in asked:
        target, = (c for c in q.claims if gap(c))
        if not q.claims-{target}<=stated:
            continue
        for path,text,p in read:
            for claim in sorted(p.claims,key=show):
                if target[0]!='not' and claim[0]=='not' and (match:=unify(target,claim[1])):
                    denied.add(match[0])
                if not (match:=unify(target,claim)):
                    continue
                value,kind = match
                index = [i for i,things in enumerate(options) if value in things]
                surface = words.things(text).get(value)
                if choices and len(index)!=1:
                    # The choices cannot settle which reading of a sentence is right.
                    unmatched.setdefault(path,set()).add(claim)
                    continue
                if surface is None or not choices and claim[0]=='same' and not introduced(text,surface):
                    continue
                checked = kind is None or verified(value,kind,stated)
                if not checked and not choices:
                    untyped = True
                    continue
                found.setdefault((target,claim),dict(
                    value=value,answer=surface,index=index[0] if index else None,path=path,text=text,
                    fact=p,question=q,target=target,claim=claim,
                    unchecked='' if checked else show(kind)))
    if not found:
        return None,('Read, but the kind of thing requested is not established.' if untyped else
                     'Read, but no stated fact fills the gap.')
    support = next(iter(found.values()))
    if len(found)>1 or unmatched.get(support['path'],set())-{support['claim']}:
        return None,'Read, but more than one claim fits.'
    if support['value'] in denied:
        return None,'Read, but the stated facts conflict.'
    if may_change(support,read):
        return None,'Read, but a later statement may change the answer.'
    return support,''


def compile_question(world,request):
    """Return (question, reason). The question is present only when it has an answer."""
    sentences = parts(request.stem) if len(request.stem)<=MAX_TEXT else []
    if not sentences or not sentences[-1].endswith('?') or len(sentences)>MAX_FACTS:
        return None,''
    *inline,text = sentences
    words = lexicon()
    if not words.read(text,'Q') or not all(words.read(s) for s in inline):
        return None,''
    stored = tuple((path,world.fact(path)) for path,_ in world.unread)
    question = Question(text,(*((f'/input/{i}',s) for i,s in enumerate(inline)),*stored))
    support,reason = answer(question,request.choices)
    if support and any(not words.read(fact) and bears_on(fact,text,support['answer'],support['text'])
                       for _,fact in stored):
        return None,'Read, but an unread fact may change the answer.'
    return (question if support else None),reason


def execute(request,question):
    from rulelab.language.reading import abstain, selection
    support,reason = answer(question,request.choices)
    if not support:
        return abstain(reason or 'No grounded interpretation.')
    words = lexicon()
    words.observe(support['question'],question.text)
    words.observe(support['fact'],support['text'])
    info = dict(source='claims',evidence={support['path']:support['text']},
                derivation=dict(kind='claims',question=show(support['target']),claim=show(support['claim']),
                                rules=sorted(support['question'].rules|support['fact'].rules)))
    if support['unchecked']:
        info['unchecked'] = support['unchecked']
    if request.choices:
        return selection(request,support['index'],**info)
    return dict(info,answer=support['answer'])
