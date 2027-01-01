"""Apply RuleLab's learned projections to pairs of operands in other domains."""
from dataclasses import dataclass
from .rewrite import Grammar, mark


@dataclass(frozen=True)
class Projection:
    grammar: Grammar
    marker: tuple

    def order(self):
        # Keep positions distinct even when the same expression occurs twice.
        # A valid binary ordering uses both arguments exactly once.
        result = self.grammar.reduce([(0,), *self.marker, (1,)])
        if result not in ((0,1),(1,0)):
            raise ValueError('Expected a permutation of two operands')
        return result

    def describe(self):
        return ' '.join(self.marker)+' → '+mark(self.order())


def learn(rows):
    """The caller identifies operand meanings by execution. RuleLab learns the syntax."""
    examples,identity,markers = [],set(),{}
    for left,form,right,output in rows:
        # The two known operand spans delimit a single (possibly multiword) marker.
        word = ' '.join(form)
        identity.update((left,right))
        markers[form] = (word,)
        examples.append(((left,word,right),output))
    grammar = Grammar(examples,identity)
    if any(grammar.predict(x)!=y for x,y in examples):
        raise ValueError('Conflicting operator order demonstrations')
    return {form:Projection(grammar,marker) for form,marker in markers.items()}


def binary_rules(grammar):
    """Borrow only exact binary permutations from an existing Notebook grammar."""
    for pattern,program in grammar.programs.items():
        if (len(pattern)>2 and pattern[0]==0 and pattern[-1]==1
                and program in ((0,1),(1,0)) and all(isinstance(w,str) for w in pattern[1:-1])):
            marker = pattern[1:-1]
            yield marker,Projection(grammar,marker)
