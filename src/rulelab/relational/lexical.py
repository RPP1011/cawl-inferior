"""Propose meanings for one unresolved span. No supervision enters interpretation."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

from rulelab.flow import binder
from rulelab.relational.grammar import tokens


@dataclass(frozen=True)
class Meaning:
    phrase: str
    operation: str
    synsets: tuple
    anchors: tuple
    definition: object = None
    inflected: bool = False

    @property
    def source(self):
        if self.inflected:
            return 'inflection'
        return 'definition' if self.definition else 'synonym'

    def install(self,grammar):
        form = tuple(self.phrase.split())
        if form in grammar.lexicon:
            raise ValueError('Cannot overwrite an existing reading')
        grammar.bind(self.phrase,self.operation)
        if self.definition:
            grammar.definitions[self.operation] = self.definition
        grammar.evidence[self.phrase] = 'WordNet '+', '.join(self.synsets)

    def row(self,status):
        return dict(phrase=self.phrase,operation=self.operation,via=self.source,
                    synset=', '.join(self.synsets),evidence=' | '.join(self.anchors)[:420],status=status)


@lru_cache(maxsize=2)
def anchors(grammar,library):
    """Only original grammar entries can seed a link. Never chain inferred aliases."""
    from reason import senses
    index = defaultdict(set)
    for form,names in grammar.lexicon.items():
        for lemma,part,offset,_,_ in senses(' '.join(form)):
            # Inflecting an anchor backwards can introduce unrelated base forms.
            if lemma.casefold()==' '.join(form) and part in ('verb','noun'):
                for name in names:
                    if name in binder.OPS_FLOW or name in grammar.definitions:
                        index[part+':'+offset].add((lemma.casefold(),name))
    return index


def gloss_program(body,inputs,grammar):
    """Interpret a complete definition once, without recursive dictionary expansion."""
    from rulelab.flow.expression import Flow
    from rulelab.flow.infix import annotate
    from rulelab.relational.algebra import NUMBER
    from reason import senses
    # The library appends a parenthesized synonym list to a definition.
    gloss,sep,suffix = body.rpartition(' (')
    if not (sep and suffix.endswith(')') and senses(suffix[:-1].split(', ')[0])):
        gloss = body
    if (len(inputs)!=1 or len(gloss)>240 or not all(c.isalpha() or c.isspace() for c in gloss)):
        return None
    audit = {}
    try:
        choices = binder.compile_flows(gloss,inputs,NUMBER,grammar=grammar,audit=audit)
    except binder.OrderLimit:
        return None
    if len(choices)!=1 or audit.get('unread') or len(choices[0].clauses)<2:
        return None
    # Gloss positions belong to the reference, never to the user's utterance.
    return Flow(annotate(choices[0].root),tuple(inputs))


def meanings(phrase,matches,inputs,grammar,index):
    alternatives = defaultdict(set)
    for lemma,part,offset,_,body in matches:
        sense = part+':'+offset
        definition = gloss_program(body,inputs,grammar) if part in ('noun','verb') else None
        if definition:
            # A complete definition represents this sense, including its aliases.
            yield Meaning(phrase,definition.root.describe(),(sense,),(body,),definition)
            continue
        for anchor,name in index.get(sense,()):
            alternatives[name].add((sense,anchor,anchor==lemma.casefold()))
    for name,links in sorted(alternatives.items()):
        yield Meaning(phrase,name,tuple(sorted({s for s,_,_ in links})),
                      tuple(sorted({w for _,w,_ in links})),inflected=any(v for _,_,v in links))


def proposals(text,params,grammar,inputs):
    """Keep longest non-overlapping spans. Report partial evidence without executing it."""
    from reason import db, dictionary_available
    from world_vocabulary import WORD, dictionary_spans
    if not dictionary_available():
        return [],False
    words = tuple(WORD.findall(text.casefold()))
    readings = list(grammar.read(words))
    missing = binder.gaps(words,readings,grammar,params)
    occupied = set()
    protected = grammar.unresolved | grammar.connectors.keys()
    slots = {}
    for i,j,phrase,matches in dictionary_spans(text):
        form = words[i:j]
        if (missing.intersection(range(i,j))
                and j-i<=6 and form==tokens(phrase) and phrase==' '.join(form)
                and form not in protected and not set(form).intersection(params)):
            slots[i,j] = phrase,matches
    index = anchors(binder.vocabulary(),db())
    groups = {}
    for i,j in sorted(slots,key=lambda pair:(pair[0]-pair[1],pair[0])):
        if occupied.intersection(range(i,j)):
            continue
        phrase,matches = slots[i,j]
        overlap = [r for r in readings if r.start<j and i<r.stop]
        # An attested compound may extend a known head only when the head
        # itself supports the same operation in that sense.
        if len(overlap)>1 or any(r.start<i or r.stop>j or
                tokens(r.phrase) in grammar.taught for r in overlap):
            continue
        occupied.update(range(i,j))
        if len(matches)>12:
            continue
        if phrase not in groups:
            groups[phrase] = tuple(m for m in meanings(phrase,matches,inputs,grammar,index)
                                   if all(r.name==m.operation and r.phrase in m.anchors for r in overlap))
        if groups[phrase]:
            missing.difference_update(range(i,j))
    return [group for group in groups.values() if group],not missing


def resolve(text,inputs,target,params,grammar):
    """Ask the ordinary binder to re-read the original instruction for each proposal."""
    groups,complete = proposals(text,params,grammar,inputs)
    if not groups:
        return (),()
    count = 1
    for group in groups:
        count *= len(group)
    candidates = [m for group in groups for m in group]
    if not complete or len(groups)>3 or count>8:
        # A partial instruction or a prefix of a search cannot justify an answer.
        status = 'budget' if complete else 'incomplete context'
        return (),[m.row(status) for m in candidates[:8]]
    accepted = {}
    eligible = set()
    for combination in product(*groups):
        view = grammar.overlay()
        for m in combination:
            m.install(view)
        audit = {}
        try:
            flows = binder.compile_flows(text,inputs,target,params,audit=audit,grammar=view)
        except binder.OrderLimit:
            return (),[m.row('order limit') for m in candidates]
        for flow in flows:
            if audit.get('unread') or not all(any(
                    r.phrase==m.phrase and r.op==m.operation for r in flow.readings)
                    for m in combination):
                continue
            eligible.update(combination)
            accepted.setdefault(flow.root.describe(),(flow,combination,audit))
    rows = [m.row('eligible' if m in eligible else 'rejected by binder') for m in candidates]
    return tuple(accepted.values()),rows
