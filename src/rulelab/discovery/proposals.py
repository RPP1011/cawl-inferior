"""Propose bounded projection, permutation and factorization plans."""
from rulelab.verification import equal
from rulelab.flow.expression import Flow
from rulelab.composition import apply, arguments, primitive, signature
from rulelab.relational.algebra import seq, element
from rulelab.proposal import Proposal
from rulelab.discovery.terms import decompose
from rulelab.discovery.pairs import candidates as pair_plans
from rulelab.discovery.views import terminals, views

STRIDES = ("two|second", "three|third", "four|fourth", "five|fifth",
           "six|sixth", "seven|seventh", "eight|eighth")


def compositions(search):
    inputs = signature(search.values)
    for label,term in decompose(search):
        yield Proposal(Flow(term.root,inputs,(label,term.code)),term.support)
    yield from pair_plans(search)


def reorder(search):
    """Infer a strided projection, permutation and scatter back to original positions."""
    if search.n != 1 or not search.supports(0, list) or not search.score('sort|order|revers'):
        return
    if not all(type(y) is list and len(x)==len(y) for (x,),y in search.cases):
        return
    if all(equal(x,y) for (x,),y in search.cases):
        return
    inputs = signature(search.values)
    source, = arguments(inputs)
    for stride,words in enumerate(STRIDES,2):
        period = search.score(rf'\b(?:{stride}|{words})\b')
        for offset in range(stride):
            parity = search.score('odd' if offset else 'even') if stride==2 else 0
            position = f'{offset}::{stride}'
            part = primitive('stride '+position,(source,),f'@0[{position}]',
                             lambda a,i=offset,k=stride:a[i::k],source.type)
            for method,cue,op in (
                    ('sorted','sort|ascending|increasing','ascending'),
                    ('descending','descending|decreasing','descending'),
                    ('reversed','revers','reverse')):
                support = search.score(cue)
                if not support:
                    continue
                def scatter(a,values,start=offset,step=stride):
                    out = a.copy()
                    out[start::step] = values
                    return out
                root = primitive('scatter '+position,(source,apply(part,op)),
                                 f'out = @0.copy()\nout[{position}] = @1\nreturn out',
                                 scatter,source.type,statements=True)
                flow = Flow(root,inputs,(f'slice {position}',method,'scatter'))
                yield Proposal(flow,support+period+parity)


def locate(search,view):
    """Project a filtered extremum and its first position in the original sequence."""
    if not (view.tracks_input and search.supports(0,list) and search.score('index|position|indice')
            and all(type(y) is list and len(y) in (0,2) for y in search.target)):
        return
    for fn,cue in ((min,'smallest|lowest|minimum|least'),(max,'largest|highest|maximum|greatest')):
        if not search.score(cue):
            continue
        name = fn.__name__
        for reverse in (False,True):
            fields = '@0.index(value), value' if reverse else 'value, @0.index(value)'
            body = (f'values = @1\nif not values:\n    return []\n'
                    f'value = {name}(values)\nreturn [{fields}]')
            def pair(a,xs,pick=fn,swap=reverse):
                if not xs:
                    return []
                value = pick(xs)
                result = [value,a.index(value)]
                return result[::-1] if swap else result
            source = arguments(view.inputs)[0]
            root = primitive('locate '+name,(source,view.root),body,pair,
                             seq(element(view.root.type)),statements=True)
            flow = Flow(root,view.inputs,(*view.steps,name,fields.replace('@0','a')))
            yield Proposal(flow,view.support+search.score(cue))


def proposals(search):
    yield from reorder(search)
    for view in views(search):
        yield from locate(search,view)
        for label,root,score in terminals(search,view):
            flow = Flow(root,view.inputs,(*view.steps,label))
            yield Proposal(flow,view.support+score)
