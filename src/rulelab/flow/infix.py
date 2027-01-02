"""Binary links between two complete readings of the same input."""
from dataclasses import replace
from itertools import product

from rulelab.composition import arguments, OrderLimit
from rulelab.flow.definitions import operation
from rulelab.flow.expression import ARITHMETIC, Binding, Expr, Flow
from rulelab.relational.algebra import NUMBER
from rulelab.relational.grammar import HEADS, tokens


def learn(grammar,lessons):
    types = (NUMBER,NUMBER)
    ops = {name:operation(Flow(Expr(name,arguments(types)),types)) for name in ARITHMETIC}
    for inputs,targets,markers in lessons:
        winner, = grammar.identify([tuple(pair) for pair in inputs],targets,ops)
        for marker in markers:
            form = tokens(marker)
            if grammar.infix.setdefault(form,winner)!=winner:
                raise ValueError('Conflicting binary demonstration')


def annotate(tree,shift=None):
    """Move local spans to the instruction or erase them when exporting a definition."""
    def move(note):
        if not note or shift is None:
            return None
        return replace(note,span=tuple(i+shift for i in note.span),links=tuple(map(move,note.links)))
    return replace(tree,binding=move(tree.binding),
                   children=tuple(annotate(c,shift) for c in tree.children))


def subject(words,missing):
    """Recognize a noun naming the source of the values in a one-input clause."""
    from reason import senses
    start = len(words)-len(missing)
    return (start>=3 and words[start:]==missing and words[start-3] in HEADS
            and words[start-2]=='of' and words[start-1] in ('a','an','the')
            and any(p=='noun' for _,p,*_ in senses(' '.join(missing))))


def read(text,words,offsets,inputs,result,params,grammar,audit):
    from rulelab.flow.binder import compile_flows
    if len(inputs)!=1 or result!=NUMBER:
        return None
    marks = [(i,i+len(form),op) for form,op in grammar.infix.items()
             for i in range(1,len(words)) if words[i:i+len(form)]==form]
    if not marks:
        return None
    # Do not infer precedence for a chain of distinct arithmetic links.
    if len(marks)>1:
        audit['route'] = 'incomplete arithmetic'
        return ()
    i,j,op = marks[0]
    halves = []
    for start,stop in ((0,i),(j,len(words))):
        if start==stop:
            audit['route'] = 'missing operand'
            return ()
        part = text[offsets[start].start():offsets[stop-1].end()]
        local = {}
        choices = compile_flows(part,inputs,NUMBER,params,grammar=grammar,audit=local)
        if not choices or (local.get('unread') and not subject(
                words[start:stop],tuple(local['unread'].split()))):
            audit['route'] = 'incomplete arithmetic'
            return ()
        halves.append([annotate(f.root,start) if start else f.root for f in choices])
    if len(halves[0])*len(halves[1])>8:
        raise OrderLimit('Too many operand readings')
    phrase = ' '.join(words[i:j])
    note = Binding('combine '+op,op,phrase,(i,j),'arithmetic demonstrations')
    audit.update(route='arithmetic',unread='')
    return tuple(Expr(op,pair,binding=note) for pair in product(*halves))
