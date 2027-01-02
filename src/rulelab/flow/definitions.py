"""Shared expression definitions. Names are assigned to phrases by demonstration."""
from rulelab.composition import apply, arguments, compose, item, literal, pipeline
from rulelab.flow.expression import Expr, Flow, OPS_FLOW
from rulelab.relational.algebra import NUMBER, TEXT, UNKNOWN, Operation, Type, seq


def increment(a):
    return Expr('+',(a,literal(1)))


def decimal_digits(a):
    return apply(compose(a,('abs','stringify')),'decimal','map')


def prime_test(a):
    candidates = Expr('range',(literal(2),increment(apply(a,'isqrt'))))
    divisible = Expr('==',(Expr('%',(a,item(candidates))),literal(0)))
    no_factors = apply(pipeline(candidates,predicate=divisible,finish='any'),'not')
    return Expr('if',(Expr('>=',(a,literal(2))),no_factors,Expr('boolean',value=False)))


def square_test(a):
    exact = Expr('==',(compose(a,('isqrt','square')),a))
    return Expr('if',(Expr('>=',(a,literal(0))),exact,Expr('boolean',value=False)))


def definitions():
    """Offer typed trees to the same learner as the primitive operations."""
    n,values = (arguments((t,))[0] for t in (NUMBER,seq()))
    for root in (decimal_digits(n), prime_test(n), square_test(n),
                 Expr('count',(apply(n,'binary'),literal('1')))):
        yield Flow(root,(NUMBER,))
    for root in (compose(values,('distinct','not')),compose(values,('unique','size'))):
        yield Flow(root,(seq(),))
    for op,types in [('replace',(TEXT,TEXT,TEXT)),('join_by',(seq(TEXT),TEXT)),
                     ('contains',(seq(),UNKNOWN)),('round_to',(NUMBER,NUMBER))]:
        yield Flow(Expr(op,arguments(types)),types)


def operation(flow):
    """A demonstration of several arguments supplies one tuple per observation."""
    many = len(flow.inputs)>1
    domain = Type('record',flow.inputs) if many else flow.inputs[0]
    def infer(t):
        return flow.root.type if domain.accepts(t) else None
    return Operation((domain.kind,),infer,(lambda xs:flow.run(*xs)) if many else flow.run,'')


def teach(grammar,lessons):
    templates = {flow.root.describe():flow for flow in definitions()}
    operators = dict(OPS_FLOW,**{key:operation(flow) for key,flow in templates.items()})
    for observations,targets,phrases in lessons:
        # JSON arrays here contain an argument list, even for unary examples.
        xs = [args[0] if len(args)==1 else tuple(args) for args in observations]
        name = grammar.teach(xs,targets,phrases,operators=operators)
        grammar.definitions[name] = templates[name]
        for phrase in phrases:
            grammar.evidence[phrase] = 'demonstrations: '+name
