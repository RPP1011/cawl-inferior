"""Audit word coverage in the learned program grammar. This never teaches or ranks."""
from functools import lru_cache
import keyword
import re

from rulelab.discovery.ranking import trained
from rulelab.relational.constructions import learned
from rulelab.flow.binder import BOUNDS,NUMBER_WORDS,vocabulary
from rulelab.relational.grammar import TYPES

WORD = re.compile(r'[^\W_]+')
# These tokens are excluded from the shortlist, but retained in the table.
CONTEXT = frozenset("""a an the of from in for to with by at on as is its are was were be
    this that it what which you your has have given write function input output
    return returns should must will would can if then otherwise and or but s re ve ll
    true false none do does there when where whose each""".split())
SYNTAX = frozenset(w.casefold() for w in keyword.kwlist) | {'python'}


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


def inspect(world,text,params=(),*,readings=(),flow=None,matched=False,path=()):
    """Report each distinct surface form, its frequency and the evidence available."""
    words = WORD.findall(text.casefold())
    known = lexicon()
    frames = world.constructions or learned()
    local = policy_words(world.operator_policy) if world.operator_policy else ()
    aliases = world.notebook.g.lex if world.notebook.g else ()
    connectors = {w for form in world.relation_grammar().connectors for w in form} if aliases else set()
    arguments = {w for name in params for w in WORD.findall(name.casefold())}
    # Only report cues from the actual selected expression. A cue is evidence
    # of a heuristic match, not a learned meaning or an executable obligation.
    cues = {w for step in path for w in WORD.findall(step['cue'].casefold())}
    ops = {}
    for r in readings:
        if r['operation']:
            for word in words[r['start']:r['stop']]:
                ops.setdefault(word,set()).add(r['operation'])
    bound = {}
    if flow:
        for c in flow.readings:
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
        elif word in connectors:
            source = 'rulelab'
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
        elif word in SYNTAX:
            status,source = 'context','python syntax'
        elif word in TYPES or (word.endswith('s') and word[:-1] in TYPES):
            status,source = 'context','type name'
        elif word in cues:
            status,source = 'cue','expression'
        else:
            status = 'unknown'
        rows[word] = dict(word=word[:96],position=pos,count=1,status=status,
                          source=source or '',cue=word in cues,
                          reading=', '.join(sorted(ops.get(word,())))[:120],
                          operation=bound.get(word,''))
    return dict(unknown=[r['word'] for r in rows.values() if r['status']=='unknown'],
                unbound=[r['word'] for r in rows.values() if r['status']=='unbound'],
                cue_only=[r['word'] for r in rows.values() if r['status']=='cue'],
                truncated=len(words)>160 or any(len(w)>96 for w in rows),rows=list(rows.values()))


def request(world,text,*,by_phrase=False):
    from world_data import Table
    from world_phrases import report as phrase_report
    if not isinstance(text,str) or not text.strip() or len(text)>3000:
        raise ValueError('Provide a nonempty instruction of at most 3000 characters.')
    report = inspect(world,text)
    report.update(phrase_report(world,text,unknown_words=report['unknown']))
    tables = {name:Table.observe(name,records,'program vocabulary')
              for name,records in (('word_coverage',report.pop('rows')),
                                   ('phrase_coverage',report['phrases']))}
    state = world.stage(tables=tables)
    return state,dict(source='program vocabulary',
                      answer=report['unresolved_phrases'] if by_phrase else report['unknown'],
                      revision=state.revision,collection='phrase_coverage' if by_phrase else 'word_coverage',
                      **report)
