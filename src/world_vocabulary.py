"""Audit word coverage in the learned program grammar. This never teaches or ranks."""
from functools import lru_cache
import keyword
import re

from rulelab.discovery.ranking import trained
from rulelab.relational.constructions import learned
from rulelab.flow.binder import BOUNDS,NUMBER_WORDS,vocabulary
from rulelab.relational.grammar import CONTEXT, TYPES

WORD = re.compile(r'[^\W_]+')
# These tokens are excluded from the shortlist, but retained in the table.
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
    confirmed = set()
    if world.word_lessons:
        grammar = world.relation_grammar()
        confirmed = {w for row in grammar.read(tuple(words[:160])) if row.phrase in grammar.confirmed
                     for w in row.phrase.split()}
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
        elif word in confirmed:
            source = 'verified phrase'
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


def dictionary_spans(text):
    """Yield all attested ranges with the same offsets used in program review."""
    from reason import senses
    text = text.casefold()
    tokens = list(WORD.finditer(text))[:160]
    def spans():
        # Include punctuation-bearing headwords as written, even at either edge.
        if len(text)<=96:
            yield 0,len(tokens),text
        for i,token in enumerate(tokens):
            for end in range(i+1,len(tokens)+1):
                stop = tokens[end-1].end()
                if stop-token.start()>71:
                    break
                yield i,end,text[token.start():stop]
    for start,stop,raw in spans():
        key = ' '.join(raw.replace('_',' ').split())
        if matches:=senses(key):
            yield start,stop,key,matches


def definitions(report,text):
    """Project lexical evidence only after computing program and phrase gaps."""
    from reason import dictionary_available
    report['dictionary_available'] = dictionary_available()
    if not report['dictionary_available']:
        return []
    tokens = list(WORD.finditer(text.casefold()))[:160]
    forms = {}
    at = {}
    for start,stop,key,matches in dictionary_spans(text):
        forms.setdefault(key,(start,stop,matches))
        for i in range(start,stop):
            if len(key)>len(at.get(i,'')):
                at[i] = key
    # A word covered inside a compound can still be unknown elsewhere.
    covered = {token[0]:at[i] for i,token in enumerate(tokens) if i in at}
    for i,token in enumerate(tokens):
        if i not in at:
            covered.pop(token[0],None)
    report['program_unknown'] = report['unknown']
    report['dictionary_only'] = [w for w in report['unknown'] if w in covered]
    report['unknown'] = [w for w in report['unknown'] if w not in covered]
    for row in report['rows']:
        if row['status']=='unknown' and row['word'] in covered:
            row.update(status='defined',source='WordNet',reading=covered[row['word']])
    report['defined_terms'] = list(forms)
    # Round robin across forms before showing the less frequent senses.
    # Keep the session view within Table.observe's byte and row limits.
    from json import dumps
    from world_data import MAX_ROWS
    rows = []
    size = 2
    report['senses_truncated'] = False
    for i in range(max((len(v[2]) for v in forms.values()),default=0)):
        for key,(start,stop,matches) in forms.items():
            if len(matches)<=i:
                continue
            title,part,offset,rank,body = matches[i]
            row = dict(term=key,lemma=title,part=part,synset=part+':'+offset,
                       rank=rank,start=start,stop=stop,definition=body[:512])
            if len(body)>512:
                row['continuation'] = body[512:1024]
            size += len(dumps(row,ensure_ascii=False).encode())+2
            if size>65536 or len(rows)>=MAX_ROWS:
                report['senses_truncated'] = True
                return rows
            report['senses_truncated'] |= len(body)>1024
            rows.append(row)
    return rows


def request(world,text,*,by_phrase=False):
    from world_data import Table
    from world_phrases import report as phrase_report
    if not isinstance(text,str) or not text.strip() or len(text)>3000:
        raise ValueError('Provide a nonempty instruction of at most 3000 characters.')
    report = inspect(world,text)
    report.update(phrase_report(world,text,unknown_words=report['unknown']))
    meanings = definitions(report,text)
    tables = {name:Table.observe(name,records,'program vocabulary')
              for name,records in (('word_coverage',report.pop('rows')),
                                   ('phrase_coverage',report['phrases']))}
    tables["word_senses"] = Table.observe("word_senses",meanings,"WordNet 3.0")
    state = world.stage(tables=tables)
    return state,dict(source='program vocabulary',
                      answer=report['unresolved_phrases'] if by_phrase else report['unknown'],
                      revision=state.revision,collection='phrase_coverage' if by_phrase else 'word_coverage',
                      **report)
