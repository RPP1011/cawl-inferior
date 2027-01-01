"""Apply RuleLab's learned projections to pairs of operands in other domains."""
from dataclasses import dataclass, replace
from .rewrite import Grammar, mark
from flow.expression import Expr
from relations.algebra import SERIES, element, seq


def arguments(types):
    return tuple(Expr('argument',declared=t,value=i) for i,t in enumerate(types))


def item(source):
    if source.type.kind not in SERIES:
        raise ValueError('Expected an iterable')
    return Expr('item',declared=element(source.type))


def apply(source,op,mode='whole',*,binding=None):
    """Bind one operation. The body can itself be a checked expression."""
    if mode=='whole':
        if op in ('any','all') and source.op=='filter':
            # Quantify the original population. Filtering it first would
            # turn "all positive" into a tautology.
            tests = []
            while source.op=='filter':
                parent,test = source.children
                if source.binding:
                    test = replace(test,binding=source.binding)
                tests.insert(0,test)
                source = parent
            body = tests[0] if len(tests)==1 else Expr('all',(Expr('flags',tuple(tests)),))
            source = apply(source,body,'map')
        return Expr(op,(source,),binding=binding)
    if mode=='center':
        return apply(source,'center '+op,binding=binding)
    body = op if isinstance(op,Expr) else apply(item(source),op)
    return Expr('filter' if mode=='keep' else mode,(source,body),binding=binding)


def compose(source,steps,*,by_key=False):
    """Compose typed paths, including projections which preserve their original rows."""
    if by_key:
        key = compose(item(source),[s.name for s in steps[:-1]])
        return apply(source,key,'by '+steps[-1].name)
    for step in steps:
        source = apply(source,step) if isinstance(step,str) else step.bind(source)
    return source


def chains(t,path,goal):
    """Enumerate legal lifts. The expression checker is the only type oracle."""
    from relations.algebra import Step
    frontier = [((),(t,))]
    for i,reading in enumerate(path):
        expanded = []
        for mode in ('whole','map','keep'):
            step = Step(reading.name,mode)
            for steps,types in frontier:
                if steps and step==Step('size') and steps[-1].mode in ('map','keep'):
                    continue
                if steps and step.name in ('agree','distinct') and steps[-1]==Step('classes',mode):
                    continue
                output = step.infer(types[-1])
                if output is None:
                    continue
                if i+1<len(path):
                    expanded.append((steps+(step,),types+(output,)))
                elif goal.accepts(output):
                    yield steps+(step,),types+(output,),False
        frontier = expanded
    if len(path)<2 or path[-1].name not in ('low','high','ascending','descending'):
        return
    steps = (*[Step(r.name,'map') for r in path[:-1]],Step(path[-1].name))
    try:
        source, = arguments((t,))
        result = compose(source,steps,by_key=True)
        key = result.children[1]
        if goal.accepts(result.type):
            yield steps,(t,*(seq(n.type) for n in key.walk() if n.op!='item'),result.type),True
    except ValueError:
        return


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
