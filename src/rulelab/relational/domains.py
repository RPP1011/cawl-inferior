"""Bounded relations between positions in a single observed sequence."""
from dataclasses import dataclass
from itertools import combinations, permutations
from math import comb, perm


def windows(xs, width):
    return zip(*(xs[i:] for i in range(width)))


# Count rows before materializing them, including for repeated values.
LAYOUTS = {
    'combinations': (comb, combinations),
    'permutations': (perm, permutations),
    'windows': (lambda n, k: max(0, n-k+1), windows),
}


@dataclass(frozen=True)
class Grouping:
    layout: str
    width: int
    column: int = 0
    extent: int | None = None

    def __post_init__(self):
        if self.layout not in LAYOUTS or not 2 <= self.width <= 8:
            raise ValueError('Invalid grouping')

    def __str__(self):
        return f'input {self.column+1} / {self.layout} {self.width}'

    def bind(self,args):
        from rulelab.flow.expression import Expr
        extent = (args[self.extent],) if self.extent is not None else ()
        return Expr(self.layout,(args[self.column],Expr('literal',value=self.width),*extent))

    def run(self, args):
        xs = args[self.column]
        if type(xs) not in (list, tuple, str):
            raise ValueError('Need a sequence')
        if self.extent is not None:
            n = args[self.extent]
            if type(n) is not int or n != len(xs):
                raise ValueError('Unconfirmed length binding')
        count, generate = LAYOUTS[self.layout]
        if count(len(xs), self.width) > 2048:
            raise ValueError('Group expansion exceeds budget')
        return list(generate(xs, self.width))

    def python(self, names):
        xs = names[self.column]
        if self.extent is not None:
            xs += f'[:{names[self.extent]}]'
        if self.layout == 'windows':
            return 'zip('+', '.join([xs]+[f'{xs}[{i}:]' for i in range(1, self.width)])+')'
        return f'itertools.{self.layout}({xs}, {self.width})'


def learn_domains(lessons):
    """Retain only attributes invariant across demonstrations of a word."""
    evidence = {}
    for words, xs, expected in lessons:
        matches = []
        for layout in LAYOUTS:
            for width in range(2, min(8,len(xs))+1):
                rows = Grouping(layout,width).run((xs,))
                if rows == list(map(tuple, expected)):
                    matches.append({('layout',layout), ('width',width)})
        if not matches:
            raise ValueError('Unexplained grouping lesson')
        common = set.intersection(*matches)
        for word in words:
            evidence[word] = evidence.get(word, common) & common
    if any(len(attributes)!=1 for attributes in evidence.values()):
        raise ValueError('Need contrasting layouts and widths')
    return {word:next(iter(attrs)) for word,attrs in evidence.items()}
