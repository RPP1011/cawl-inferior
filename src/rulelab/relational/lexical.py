"""Propose meanings for one unresolved span. No supervision enters interpretation."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from rulelab.flow import binder
from rulelab.relational.grammar import tokens


@dataclass(frozen=True)
class Meaning:
    phrase: str
    operation: str
    synsets: tuple
    anchors: tuple
    definition: object = None

    @property
    def source(self):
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
            if part in ('verb','noun'):
                for name in names:
                    if name in binder.OPS_FLOW or name in grammar.definitions:
                        index[part+':'+offset].add((lemma.casefold(),name))
    return index


def proposals(text,params,grammar,inputs):
    from reason import db, dictionary_available
    from world_vocabulary import WORD, dictionary_spans
    if not dictionary_available():
        return
    words = tuple(WORD.findall(text.casefold()))
    readings = list(grammar.read(words))
    missing = binder.gaps(words,readings,grammar,params)
    if not missing or max(missing)-min(missing)>=6:
        return
    occupied = {i for r in readings for i in r.positions}
    protected = grammar.unresolved | grammar.connectors.keys()
    spans = {}
    for i,j,phrase,matches in dictionary_spans(text):
        form = words[i:j]
        if (i<=min(missing) and max(missing)<j and not occupied.intersection(range(i,j))
                and j-i<=6 and form==tokens(phrase) and phrase==' '.join(form)
                and form not in protected and not set(form).intersection(params)):
            spans[phrase] = matches
    if not spans:
        return
    # Respect complete phrases. An unrelated sense of a shorter head cannot
    # explain a longer, attested compound.
    length = max(len(p.split()) for p in spans)
    index = anchors(binder.vocabulary(),db())
    for phrase,matches in spans.items():
        if len(phrase.split())!=length:
            continue
        alternatives = defaultdict(set)
        for _,part,offset,_,body in matches:
            sense = part+':'+offset
            for lemma,name in index.get(sense,()):
                alternatives[name].add((sense,lemma))
        for name,links in sorted(alternatives.items()):
            yield Meaning(phrase,name,tuple(sorted({s for s,_ in links})),
                          tuple(sorted({lemma for _,lemma in links})))


def resolve(text,inputs,target,params,grammar):
    """Ask the ordinary binder to re-read the original instruction for each proposal."""
    rows,accepted = [],{}
    for i,meaning in enumerate(proposals(text,params,grammar,inputs)):
        if i>=8:
            # A prefix cannot establish a unique interpretation.
            return (),[dict(row,status='budget') for row in rows]
        view = grammar.overlay()
        meaning.install(view)
        audit = {}
        try:
            flows = binder.compile_flows(text,inputs,target,params,audit=audit,grammar=view)
        except binder.OrderLimit:
            return (),[meaning.row('order limit')]
        valid = [f for f in flows if not audit.get('unread') and any(
            r.phrase==meaning.phrase and r.op==meaning.operation for r in f.readings)]
        rows.append(meaning.row('eligible' if valid else 'rejected by binder'))
        for flow in valid:
            accepted.setdefault(flow.root.describe(),(flow,meaning,audit))
    return tuple(accepted.values()),rows
