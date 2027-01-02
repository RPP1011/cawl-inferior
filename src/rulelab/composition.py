"""Bind typed operands, order learned operations, and check alternative paths."""
from dataclasses import dataclass, replace
from .rewrite import Grammar, mark
from rulelab.flow.expression import Binding, Expr, Primitive
from rulelab.relational.algebra import SERIES, UNKNOWN, common, element, seq, shape


def arguments(types):
    return tuple(Expr('argument',declared=t,value=i) for i,t in enumerate(types))


def signature(values):
    return tuple(common(map(shape,col)) for col in zip(*values))


def fold(op,operands):
    """Preserve left association for a fixed sequence of typed operands."""
    terms = iter(operands)
    result = next(terms,None)
    if result is None:
        raise ValueError('A fold needs an initial operand')
    for term in terms:
        result = Expr(op,(result,term))
    return result


def bind_value(source,build):
    """Bind a subtree once, including across nested item scopes."""
    value, = arguments((source.type,))
    return Expr('let',(source,build(value)))


def literal(value):
    if isinstance(value,str):
        return Expr('string',value=value)
    if type(value) is int and value<0:
        return apply(Expr('literal',value=-value),'negate')
    return Expr('literal',value=value)


def primitive(label,operands,pattern,fn,output=UNKNOWN,*,statements=False):
    """Specialized operations supply only their leaf semantics and a fixed spelling."""
    spec = Primitive(tuple(t.type for t in operands),output,fn,pattern,statements)
    return Expr('primitive '+label,tuple(operands),primitive=spec)


def pipeline(source,*,predicate=None,transform=None,finish=''):
    """Lower a requested selection, projection and consumer in lexical scope."""
    if predicate is not None:
        source = apply(source,predicate,'keep')
    if finish.startswith('by '):
        return apply(source,transform,finish)
    if transform is not None:
        source = apply(source,transform,'map')
    return apply(source,finish) if finish else source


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


def contrasts(flow):
    """Probe substitutions at one typed slot of a quantified stream."""
    from rulelab.flow.expression import Flow, OPS_FLOW, SCANS
    from rulelab.relational.algebra import NUMBER
    root = flow.root
    if root.op not in ('any','all') or root.children[0].op!='map':
        return
    source,test = root.children[0].children
    if source.type!=seq(NUMBER):
        return
    base = source.children[0] if source.op in SCANS else source
    for scan in SCANS:
        if scan!=source.op:
            mapped = apply(apply(base,scan),test,'map')
            yield Flow(apply(mapped,root.op),flow.inputs)
    if test.op in OPS_FLOW and test.children[0].op=='item':
        for name,op in OPS_FLOW.items():
            if name!=test.op and op.infer(element(source.type))==test.type:
                yield Flow(apply(apply(source,name,'map'),root.op),flow.inputs)


def chains(t,path,goal):
    """Enumerate legal lifts. The expression checker is the only type oracle."""
    from rulelab.relational.algebra import Step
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


def connector(words,a,b,grammar):
    """Use the direction learned from demonstrations, including nominal articles."""
    from rulelab.relational.grammar import HEADS
    gap = words[a.span[1]:b.span[0]]
    forms = tuple(w for w in gap if w not in HEADS and w not in ('a','an','the','its'))
    # In "last three readings" the noun supplies the sequence being sliced.
    # A learned expression can occupy the same noun position.
    if not gap and a.op in ('first','last'):
        forms = ('of',)
    return grammar.connectors.get(gap) or grammar.connectors.get(forms)


def orders(terms,edges,grammar,source):
    """Enumerate only orders compatible with learned links and precedence."""
    # A sequencing link joins completed expressions, so it also constrains
    # nonadjacent words in the two subexpressions.
    if 0 in edges:
        i = edges.index(0)+1
        for left in orders(terms[:i],edges[:i-1],grammar,source):
            for right in orders(terms[i:],edges[i:],grammar,source):
                yield left+right
        return
    # Repetition in descriptions is common. Keep distinct applications
    # when linked, and the final mention of an otherwise repeated reading.
    unique = {}
    for i,t in enumerate(terms):
        key = (t.op,t.negate,t.bound,t.limit)
        if key in unique and all(e==1 for e in edges[unique[key][0]:i]):
            key += (i,)
        unique[key] = (i,t)
    nodes = dict(unique.values())
    # Signatures only constrain precedence. An operand may first need a
    # projection, so missing type evidence cannot veto the entire path.
    signatures = {i:t.signature(source.type) for i,t in nodes.items()}

    def precedes(left,right):
        if left is None or right is None:
            return False
        if (left,right) in grammar.precedence:
            return True
        # An unannotated element can still match a demonstrated type.
        def compatible(pattern,actual):
            return len(pattern)==len(actual) and all(t.accepts(a) for t,a in zip(pattern,actual))
        return any(compatible(a,left) and compatible(b,right) for a,b in grammar.precedence)

    def extend(remaining):
        if not remaining:
            yield ()
            return
        waiting = {i-1 for i in remaining if i and edges[i-1]==1}
        ready = [i for i in remaining if i not in waiting]
        choices = [i for i in ready if not any(
            j!=i and precedes(signatures[j],signatures[i]) for j in ready)]
        # Keep the existing canonical order of commuting filters.
        if all(nodes[i].predicate for i in choices):
            choices = choices[:1]
        for i in choices:
            for tail in extend(tuple(j for j in remaining if j!=i)):
                yield (nodes[i],*tail)
    yield from extend(tuple(nodes))


class OrderLimit(ValueError):
    """A prefix of the possible orders cannot establish a unique answer."""


def compositions(terms,words,grammar,source,*,target=None):
    """Compose in dependency order. Each application checks the actual input type."""
    terms = list(terms)
    edges = []
    for i in range(len(terms)-1):
        rule = connector(words,terms[i],terms[i+1],grammar)
        if not rule:
            edges.append(None)
            continue
        first,second = rule.order()
        edges.append(first)
        consumer = terms[i+second]
        # Keep only the marker's own words in phrase coverage, excluding
        # surrounding nouns, articles and the implicit link of a slice.
        marker = tuple(' '.join(rule.marker).split())
        start,end = terms[i].span[1],terms[i+1].span[0]
        for j in range(start,end-len(marker)+1):
            if words[j:j+len(marker)]==marker:
                link = Binding(rule.describe(),'rewrite',' '.join(marker),(j,j+len(marker)))
                terms[i+second] = replace(consumer,links=(*consumer.links,link))
                break
    paths = []
    for index,path in enumerate(orders(terms,edges,grammar,source)):
        if index>=8:
            raise OrderLimit('Too many possible operation orders')
        paths.append(path)
    matched = False
    for path in paths:
        try:
            x = compose(source,path)
        except ValueError:
            x = None
        if x is not None and (target is None or target.accepts(x.type)):
            matched = True
            yield x
    if matched or target is None:
        return
    for path in paths:
        # An operation like size may accept both a table and each row.
        # Try one alternative lift only if the ordinary path cannot finish.
        for i,t in enumerate(path):
            if t.predicate or t.slice_input or t.program:
                continue
            try:
                lifted = compose(source,(*path[:i],replace(t,lift=True),*path[i+1:]))
            except ValueError:
                continue
            if target.accepts(lifted.type):
                yield lifted
