"""Learn one-slot comparison constructions from judgments on inert records."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from pathlib import Path

from relations.algebra import Step
from relations.grammar import tokens

# Each axis is a possible way to canonicalize a sequence. Order matters here:
# folding text before deduplication also merges case variants.
AXES = (Step('lower','map'),Step('unique'),Step('ascending'))
POLICIES = tuple(product((False,True),repeat=len(AXES)))


@dataclass(frozen=True)
class Comparison:
    steps: tuple

    @property
    def labels(self):
        return ('both inputs',*map(str,self.steps),'compare')

    def bind(self,inputs):
        from flow.expression import Expr, Flow
        args = tuple(Expr('argument',declared=t,value=i) for i,t in enumerate(inputs))
        for step in self.steps:
            args = tuple(step.bind(a) for a in args)
        return Flow(Expr('==',args),tuple(inputs),self.labels)

    def run(self,left,right):
        from relations.algebra import shape
        return self.bind((shape(left),shape(right))).run(left,right)


@dataclass(frozen=True)
class Observation:
    key: str
    words: tuple
    choices: tuple

    @property
    def forced(self):
        return [(op,states[0]) for op,states in zip(AXES,zip(*self.choices))
                if len(set(states))==1]


def observe(row):
    if not isinstance(row,list) or len(row)!=3:
        raise ValueError('Use [id, instruction, judgments].')
    key,text,checks = row
    if (not isinstance(key,str) or not key.isidentifier() or len(key)>24
            or not isinstance(text,str) or not 1<=len(text)<=240 or not tokens(text)
            or not isinstance(checks,list) or not 1<=len(checks)<=12):
        raise ValueError('Supply a short ID, text and up to twelve judgments.')
    for check in checks:
        if (not isinstance(check,list) or len(check)!=3 or type(check[2]) is not bool
                or any(not isinstance(xs,list) or len(xs)>32 or
                       any(not isinstance(x,str) or len(x)>64 for x in xs) for xs in check[:2])):
            raise ValueError('Compare two short lists of text labels with a boolean judgment.')
    choices = []
    for policy in POLICIES:
        program = Comparison(tuple(op for op,take in zip(AXES,policy) if take))
        if all(program.run(left,right)==expected for left,right,expected in checks):
            choices.append(policy)
    if not choices:
        raise ValueError('No comparison policy fits all judgments.')
    return Observation(key,tokens(text),tuple(choices))


@dataclass(frozen=True)
class Rule:
    meaning: object
    sources: tuple

    @property
    def confidence(self):
        # Add-one smoothing on fully consistent evidence, not calibrated odds.
        return (len(self.sources)+1)/(len(self.sources)+2)


def frames(words,i):
    """All contiguous local contexts containing a slot and at least one word."""
    for n in range(2,6):
        for start in range(max(0,i-n+1),min(i,len(words)-n)+1):
            yield start,words[start:i]+('*',)+words[i+1:start+n]


@dataclass(frozen=True)
class Binding:
    start: int
    stop: int
    pattern: tuple
    attribute: Rule
    frame: Rule

    @property
    def axis(self):
        return self.attribute.meaning

    @property
    def invariant(self):
        return self.frame.meaning

    def describe(self):
        return dict(pattern=' '.join(self.pattern),axis=str(self.axis),invariant=self.invariant,
                    confidence=round(min(self.frame.confidence,self.attribute.confidence),4),
                    attribute_examples=list(self.attribute.sources),
                    frame_examples=list(self.frame.sources))


def induce(evidence):
    """Require a unique reading and independent contrasts on the other axis."""
    for form,rows in evidence.items():
        labels = {meaning for _,meaning,_ in rows}
        contexts = {context for _,_,context in rows}
        if len(labels)==1 and len(contexts)>1:
            yield form,Rule(next(iter(labels)),tuple(sorted({key for key,_,_ in rows})))


class Constructions:
    def __init__(self,observations=()):
        self.observations = observations
        words = defaultdict(list)
        examples = []
        for row in observations:
            if len(row.forced)!=1:
                continue
            axis,ignore = row.forced[0]
            examples.append((row,axis,ignore))
            for w in set(row.words):
                words[w].append((row.key,axis,ignore))
        self.attributes = dict(induce(words))
        patterns = defaultdict(list)
        for row,axis,ignore in examples:
            for i,w in enumerate(row.words):
                if w in self.attributes and self.attributes[w].meaning==axis:
                    for _,pattern in frames(row.words,i):
                        patterns[pattern].append((row.key,ignore,axis))
        rules = dict(induce(patterns))
        # Keep the maximal shared context when a substring has exactly the
        # same witnesses. A lone preposition is usually weak evidence.
        redundant = set()
        for q,rule in rules.items():
            for _,p in frames(q,q.index('*')):
                if len(p)<len(q) and rules.get(p)==rule:
                    redundant.add(p)
        self.rules = {p:r for p,r in rules.items() if p not in redundant}
        # A topical noun can correlate with one axis by chance. Keep words
        # only if they actually fill learned slots under both polarities.
        grounded = defaultdict(list)
        for row,axis,ignore in examples:
            for binding in self.bind(row.words):
                w = row.words[binding.start+binding.pattern.index('*')]
                if binding.axis==axis and binding.invariant==ignore:
                    grounded[w].append((row.key,axis,ignore))
        self.attributes = dict(induce(grounded))

    def extend(self,rows):
        if not isinstance(rows,list) or not rows or len(rows)+len(self.observations)>64:
            raise ValueError('Supply contrasts within the 64-lesson budget.')
        observations = self.observations+tuple(map(observe,rows))
        if len({r.key for r in observations})!=len(observations):
            raise ValueError('Use distinct observation IDs.')
        return Constructions(observations)

    def tables(self):
        from world_data import Table
        evidence = []
        for row in self.observations:
            determined = row.forced
            evidence.append(dict(lesson=row.key,words=' '.join(row.words)[:512],
                                 policies=len(row.choices),used=len(determined)==1,
                                 axis=str(determined[0][0]) if len(determined)==1 else '',
                                 invariant=determined[0][1] if len(determined)==1 else None))
        rules = []
        for kind,entries in [('attribute',self.attributes),('frame',self.rules)]:
            for key,r in sorted(entries.items()):
                rules.append(dict(kind=kind,phrase=key if kind=='attribute' else ' '.join(key),
                                  meaning=str(r.meaning),support=len(r.sources),
                                  confidence=round(r.confidence,4),
                                  evidence=' '.join(r.sources)[:512]))
        return {name:Table.observe(name,rows,'comparison induction')
                for name,rows in [('comparison_rules',rules),('comparison_evidence',evidence)]}

    def bind(self,words):
        matches = []
        for i,w in enumerate(words):
            if w not in self.attributes:
                continue
            hits = [Binding(start,start+len(pattern),pattern,self.attributes[w],self.rules[pattern])
                    for start,pattern in frames(words,i) if pattern in self.rules]
            if hits:
                width = max(len(h.pattern) for h in hits)
                matches.extend(h for h in hits if len(h.pattern)==width)
        return tuple(matches)


@lru_cache(maxsize=1)
def learned():
    data = Path(__file__).with_name('comparison_lessons.json').read_text()
    return Constructions().extend(json.loads(data))
