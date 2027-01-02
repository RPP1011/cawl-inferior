"""Observe simple SVG boundaries and express their metric tests in Flow."""
import re

from rulelab.composition import literal
from rulelab.flow.expression import Expr
from rulelab.language.derivation import Inputs, every, op, some
from rulelab.language.expressions import lookup


POLYGONS = {3:'triangle',5:'pentagon',6:'hexagon',7:'heptagon',8:'octagon',
            9:'nonagon',10:'decagon',11:'hendecagon',12:'dodecagon'}
NUMBER = r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?'


def boundary(source):
    """One connected chain. Repeated moves must preserve the previous endpoint."""
    _,path = re.findall(r"""<path\s+d\s*=\s*(["'])([^"']+)\1\s*/?>""",source)[0]
    if source.count('<path')!=1:
        raise ValueError('Expected one boundary.')
    tokens = re.findall(NUMBER+r'|[^\s,]',path)
    points,arcs = [],{}
    i = 0
    def number():
        nonlocal i
        value = float(tokens[i])
        i += 1
        if not abs(value)<=1_000_000:
            raise ValueError('Unbounded coordinate.')
        return value
    while i<len(tokens):
        command = tokens[i]
        i += 1
        if command in ('Z','z') and i==len(tokens) and points:
            if points[0]!=points[-1]:
                points.append(points[0])
            break
        if command not in ('M','L','A') or not points and command!='M':
            raise ValueError('Unsupported path command.')
        if command=='A':
            rx,ry,rotation,large,sweep = (number() for _ in range(5))
            if rx<=0 or rx!=ry or large not in (0,1) or sweep not in (0,1):
                raise ValueError('Expected a circular arc.')
            arcs[len(points)-1] = rx,large,sweep
        point = number(),number()
        if command=='M' and points:
            if point!=points[-1]:
                raise ValueError('Disconnected boundary.')
        else:
            points.append(point)
        if len(points)>65:
            raise ValueError('Boundary exceeds the observation budget.')
    if len(points)<2 or len(set(points[:-1]))!=len(points)-1:
        raise ValueError('Repeated or missing vertices.')
    if len(points)==2 and points[0]!=points[1] and not arcs:
        return points,arcs
    if points[0]!=points[-1] or len(points)<4:
        raise ValueError('Expected closed boundary.')
    points.pop()
    if arcs:
        if len(arcs)!=1 or len(points)!=3 or len(set(points))!=3:
            raise ValueError('Unsupported curved boundary.')
        start = next(iter(arcs))+1
        return points[start:]+points[:start],arcs
    def turn(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    edges = list(zip(points,points[1:]+points[:1]))
    for i,(a,b) in enumerate(edges):
        if turn(points[i-1],a,b)==0:
            raise ValueError('Degenerate vertex.')
        for c,d in edges[i+2:]:
            if d!=a and turn(a,b,c)*turn(a,b,d)<=0 and turn(c,d,a)*turn(c,d,b)<=0:
                raise ValueError('Crossing or collinear segments.')
    return points,arcs


def identify(source):
    points,arcs = boundary(source)
    inputs = Inputs()
    xs = inputs.observe('vertex x',[x for x,y in points])
    ys = inputs.observe('vertex y',[y for x,y in points])
    def length(i,j):
        return op('+',*(op('square',op('-',lookup(axis,literal(i)),lookup(axis,literal(j))))
                        for axis in (xs,ys)))
    def near(a,b):
        # Relative tolerance for rounded coordinates, applied to squared lengths.
        return op('<=',op('abs',op('-',a,b)),op('/',op('+',a,b),literal(400)))
    if arcs:
        radius,large,sweep = next(iter(arcs.values()))
        r2 = op('square',inputs.observe('arc radius',radius))
        def delta(axis,i):
            return op('-',lookup(axis,literal(i)),lookup(axis,literal(1)))
        cross = op('-',op('*',delta(xs,2),delta(ys,0)),op('*',delta(ys,2),delta(xs,0)))
        direction = op('==',inputs.observe('large arc',large),inputs.observe('sweep',sweep))
        compatible = op('if',direction,op('<=',cross,literal(0)),op('>=',cross,literal(0)))
        valid = every(compatible,near(length(0,1),r2),near(length(1,2),r2))
        result = op('if',valid,literal('sector'),Expr('missing'))
    elif len(points)==2:
        result = op('if',op('>',length(0,1),literal(0)),literal('line'),Expr('missing'))
    elif len(points)==4:
        a,b,c,d = [length(i,(i+1)%4) for i in range(4)]
        rectangular = every(near(a,c),near(b,d),near(length(0,2),length(1,3)))
        kite = some(every(near(a,b),near(c,d)),every(near(a,d),near(b,c)))
        result = op('if',rectangular,literal('rectangle'),
                    op('if',kite,literal('kite'),literal('quadrilateral')))
    else:
        counts = inputs.observe('number of sides',list(POLYGONS))
        names = inputs.observe('polygon name',list(POLYGONS.values()))
        result = lookup(names,op('index',counts,op('size',xs)))
    return inputs.finish(result)
