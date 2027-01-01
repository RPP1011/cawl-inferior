"""Learn operation labels and composition order from inert observations."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations, product
import json
from pathlib import Path
import re

from compositional_code import equal
from relations.algebra import OPS, Program, Step, shape
from relations.domains import learn_domains


TYPES = frozenset("""list tuple dict str int float bool sequence iterable record mapping
    number text flag string array dictionary boolean""".split())
NOUNS = TYPES | {'item','element','entry','value'}
HEADS = NOUNS | {w+'s' for w in NOUNS if not w.endswith('y')} | {'entries','dictionaries'}


def tokens(text):
    return tuple(re.findall(r'[^\W\d_]+',text.casefold()))


@dataclass(frozen=True)
class Reading:
    name: str
    phrase: str
    start: int
    stop: int

    @property
    def positions(self):
        return set(range(self.start,self.stop))


class Grammar:
    def __init__(self):
        self.group_words = {}
        self.lexicon = defaultdict(Counter)
        self.domains = defaultdict(set)
        self.links = defaultdict(Counter)
        self.evidence = {}
        self.definitions = {}
        self.unresolved = set()
        self.width = 4
        self.lessons = self.trials = 0

    @staticmethod
    def identify(observations,targets,operators=OPS):
        """Enumerate all interpretations consistent with the observations."""
        if not observations or len(observations)!=len(targets):
            raise ValueError('Supply paired observations.')
        winners = []
        for name,op in operators.items():
            try:
                if all(op.infer(shape(x)) is not None and equal(op.apply(x),y)
                       for x,y in zip(observations,targets)):
                    winners.append(name)
            except (ArithmeticError,ValueError,TypeError,IndexError):
                pass
        return winners

    def teach(self, observations, targets, phrases, *, operators=OPS):
        """Infer a single primitive shared by all contrastive observations."""
        winners = self.identify(observations,targets,operators)
        if len(winners)!=1:
            raise ValueError(f'Ambiguous demonstration for {phrases}: {winners}')
        for phrase in phrases:
            self.bind(phrase,winners[0])
            for value in observations:
                self.domains[winners[0],phrase].add(shape(value))
        self.lessons += 1
        self.trials += len(operators)
        return winners[0]

    def bind(self,phrase,name):
        form = tokens(phrase)
        self.lexicon[form][name] += 1
        self.width = max(self.width,len(form))

    def read(self,words):
        """Keep the longest learned spans, including alternative meanings."""
        at = 0
        while at<len(words):
            for width in range(min(self.width,len(words)-at),0,-1):
                phrase = words[at:at+width]
                if phrase in self.lexicon:
                    for name in self.lexicon[phrase]:
                        yield Reading(name,' '.join(phrase),at,at+width)
                    at += width
                    break
            else:
                at += 1

    def order(self,text,x,y):
        """Induce the direction of a two-slot construction by execution."""
        words = tokens(text)
        left,right = self.read(words)
        connector = words[left.stop:right.start]
        directions = set()
        for direction,(a,b) in enumerate(((left,right),(right,left))):
            for modes in product(('whole','map'),repeat=2):
                steps = (Step(a.name,modes[0]),Step(b.name,modes[1]))
                t = shape(x)
                for step in steps:
                    t = step.infer(t) if t else None
                if not t:
                    continue
                try:
                    if equal(Program('input',steps).run(x),y):
                        directions.add(direction)
                except (ValueError,TypeError,IndexError,ArithmeticError):
                    continue
        if len(directions)!=1 or not connector:
            raise ValueError('Need an unambiguous order demonstration')
        self.links[connector][directions.pop()] += 1

    def score(self,words,path):
        """Each token supports one operation. Learned order breaks ties."""
        score = sum(1 + .25*(r.stop-r.start-1) for r in path)
        for a,b in zip(path,path[1:]):
            first,second = sorted((a,b),key=lambda r:r.start)
            counts = self.links.get(words[first.stop:second.start])
            if counts:
                direction = int(a.start>b.start)
                score += .5*(counts[direction]-counts[1-direction])/sum(counts.values())
        return score

    def paths(self,text,*,consumed=(),operators=None):
        words = tokens(text)[:160]
        if consumed:
            words = tuple('' if i in consumed else w for i,w in enumerate(words))
        # One occurrence per meaning bounds the chart for long descriptions.
        unique = {}
        for reading in self.read(words):
            if operators is not None and reading.name not in operators:
                continue
            old = unique.get(reading.name)
            if old is None or len(self.lexicon[tokens(reading.phrase)]) < len(self.lexicon[tokens(old.phrase)]):
                unique[reading.name] = reading
        choices = tuple(unique.values())[:8]
        for length in range(1,min(3,len(choices))+1):
            for path in permutations(choices,length):
                if len(set().union(*(r.positions for r in path)))==sum(r.stop-r.start for r in path):
                    yield path,self.score(words,path)


@lru_cache(maxsize=1)
def trained():
    data = json.loads(Path(__file__).with_name('relation_lessons.json').read_text())
    grammar = Grammar()
    grammar.group_words = learn_domains(data['groupings'])
    for x,lessons in data['atoms']:
        for y,phrases in lessons:
            grammar.teach([x],[y],phrases)
    for observations,targets,phrases in data['contrasts']:
        grammar.teach(observations,targets,phrases)
    for text,x,y in data['order']:
        grammar.order(text,x,y)
    return grammar
