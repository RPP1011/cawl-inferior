"""Audit word coverage in the learned program grammar. This never teaches or ranks."""
from functools import lru_cache
import re

from operator_policy import trained
from relation_constructions import learned
from relation_flow import BOUNDS,NUMBER_WORDS,vocabulary

WORD = re.compile(r'[^\W_]+')
# These tokens are excluded from the shortlist, but retained in the table.
CONTEXT = frozenset("""a an the of from in for to with by at on as is its are was were be
    this that it what which you your has have given write function input output
    return returns should must will would can if then otherwise and or but s re ve ll
    true false none do does there when where whose each""".split())


def policy_words(policy):
    return {key[3] for key,value in policy.outcomes.items()
            if len(key)==4 and key[2]=='word' and value[True] and ' ' not in key[3]}


@lru_cache(maxsize=1)
def lexicon():
    grammar = vocabulary()
    index = dict.fromkeys(policy_words(trained()),'operator')
    index.update(dict.fromkeys(NUMBER_WORDS,'number'))
    index.update(dict.fromkeys(grammar.group_words,'group'))
    for phrase in BOUNDS:
        index.update(dict.fromkeys(phrase,'comparator'))
    for phrase in grammar.lexicon:
        index.update(dict.fromkeys(phrase,'relation'))
    return index


def inspect(world,text,params=(),*,readings=(),flow=None,matched=False):
    """Report each distinct surface form, its frequency and the evidence available."""
    words = WORD.findall(text.casefold())
    known = lexicon()
    frames = world.constructions or learned()
    local = policy_words(world.operator_policy) if world.operator_policy else ()
    aliases = world.notebook.g.lex if world.notebook.g else ()
    arguments = {w for name in params for w in WORD.findall(name.casefold())}
    ops = {}
    for r in readings:
        if r['operation']:
            for word in words[r['start']:r['stop']]:
                ops.setdefault(word,set()).add(r['operation'])
    bound = {}
    if flow:
        for c in flow.clauses:
            for word in WORD.findall(c.phrase):
                bound[word] = c.op
    rows = {}
    for pos,word in enumerate(words[:160]):
        if word in rows:
            rows[word]['count'] += 1
            continue
        source = known.get(word)
        if word in frames.attributes:
            source = 'comparison'
        elif word in local:
            source = 'session operator'
        elif word in aliases:
            source = 'session token'
        if word in arguments:
            status,source = 'parameter','signature'
        elif word.isdecimal():
            status,source = 'literal','number'
        elif word in bound:
            status = 'matched' if matched else 'contradicted'
            source = source or 'flow'
        elif word in CONTEXT and word not in ops:
            status,source = 'context','context'
        elif source:
            status = 'unbound' if flow or readings else 'recognized'
        else:
            status = 'unknown'
        rows[word] = dict(word=word[:96],position=pos,count=1,status=status,
                          source=source or '',reading=', '.join(sorted(ops.get(word,())))[:120],
                          operation=bound.get(word,''))
    return dict(unknown=[r['word'] for r in rows.values() if r['status']=='unknown'],
                unbound=[r['word'] for r in rows.values() if r['status']=='unbound'],
                truncated=len(words)>160 or any(len(w)>96 for w in rows),rows=list(rows.values()))


def request(world,text):
    from world_data import Table
    if not isinstance(text,str) or not text.strip() or len(text)>3000:
        raise ValueError('Provide a nonempty instruction of at most 3000 characters.')
    report = inspect(world,text)
    table = Table.observe('word_coverage',report.pop('rows'),'program vocabulary')
    state = world.stage(tables={'word_coverage':table})
    return state,dict(source='program vocabulary',answer=report['unknown'],
                      revision=state.revision,collection='word_coverage',**report)
