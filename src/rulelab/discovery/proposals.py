"""Propose bounded projection, permutation and factorization plans."""
from rulelab.discovery.support import equal
from rulelab.flow.expression import Flow
from rulelab.discovery.terms import Proposal, decompose
from rulelab.discovery.pairs import candidates as pair_plans
from rulelab.discovery.views import terminals, views

STRIDES = ("two|second", "three|third", "four|fourth", "five|fifth",
           "six|sixth", "seven|seventh", "eight|eighth")


def compositions(search):
    from rulelab.composition import signature
    inputs = signature(search.values)
    for label,term in decompose(search):
        yield Proposal.typed(Flow(term.root,inputs,(label,term.code)),term.support)
    yield from pair_plans(search)


def reorder(search):
    """Infer a strided projection, permutation and scatter back to original positions."""
    if search.n != 1 or not search.supports(0, list) or not search.score('sort|order|revers'):
        return
    if not all(type(y) is list and len(x)==len(y) for (x,),y in search.cases):
        return
    if all(equal(x,y) for (x,),y in search.cases):
        return
    for stride,words in enumerate(STRIDES,2):
        period = search.score(rf'\b(?:{stride}|{words})\b')
        for offset in range(stride):
            parity = search.score('odd' if offset else 'even') if stride==2 else 0
            position = f'{offset}::{stride}'
            for method, cue, permute in (
                    ('sorted', 'sort|ascending|increasing', sorted),
                    ('descending', 'descending|decreasing', lambda xs: sorted(xs, reverse=True)),
                    ('reversed', 'revers', lambda xs: xs[::-1])):
                support = search.score(cue)
                if not support:
                    continue
                def scatter(a, start=offset, step=stride, op=permute):
                    out = a.copy()
                    out[start::step] = op(a[start::step])
                    return out
                expr = (f'sorted(a[{position}], reverse=True)' if method=='descending'
                        else f'{method}(a[{position}])')
                body = f'out = a.copy()\nout[{position}] = {expr}\nreturn out'
                yield Proposal((f'slice {position}',method,'scatter'),body,scatter,support+period+parity)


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
            fields = 'a.index(value), value' if reverse else 'value, a.index(value)'
            body = (f'values = {view.code}\nif not values:\n    return []\n'
                    f'value = {name}(values)\nreturn [{fields}]')
            def pair(a,pick=fn,swap=reverse):
                xs = view.evaluate(a)
                if not xs:
                    return []
                value = pick(xs)
                result = [value,a.index(value)]
                return result[::-1] if swap else result
            yield Proposal((*view.steps,name,fields),body,pair,view.support+search.score(cue))


def proposals(search):
    yield from reorder(search)
    for view in views(search):
        yield from locate(search,view)
        for label,root,score in terminals(search,view):
            flow = Flow(root,view.inputs,(*view.steps,label))
            yield Proposal.typed(flow,view.support+score)
