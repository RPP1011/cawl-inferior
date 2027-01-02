"""Run the existing typed expression algebra on request-local world observations."""
from dataclasses import dataclass

from rulelab.flow.expression import Expr, Flow
from rulelab.relational.algebra import shape
from world_data import Table


@dataclass(frozen=True)
class Calculation:
    flow: Flow
    table: Table
    presentation: str

    def execute(self, world):
        # A private snapshot is supplied by Execution. Never read a user table as
        # the compiler's evidence, or leave temporary operands in the session.
        if type(self.flow) is not Flow or type(self.table) is not Table:
            raise ValueError('Expected a Flow over observed records.')
        name = 'language_operands'
        world.tables[name] = self.table
        rows = world.tables[name].rows
        columns = [[] for _ in self.flow.inputs]
        for row in rows:
            columns[row['slot']].append(row['value'])
        values = []
        for t,cells in zip(self.flow.inputs,columns):
            if t.kind=='sequence':
                value = cells
            else:
                value, = cells
            if shape(value)!=t:
                raise ValueError('Observation type changed.')
            values.append(value)
        root = self.flow.root
        nodes = list(root.walk())
        if (not rows or len(nodes)>4096 or not root.children
                or any(type(n) is not Expr or n.primitive or n.program for n in nodes)
                or not any(n.op=='argument' for n in root.walk(free_only=True))):
            raise ValueError('Expected a grounded expression without callbacks.')
        result = self.flow.run(*values)
        return result,dict(kind='flow',expression=root.describe(),inputs=list(map(str,self.flow.inputs)),
                           output=str(root.type),observations=list(rows),result=result,
                           presentation=self.presentation)


class Inputs:
    """Bind observed scalar fields and columns to Flow arguments, in encounter order."""
    def __init__(self):
        self.rows = []
        self.types = []

    def observe(self,field,value):
        cells = value if isinstance(value,list) else [value]
        if not cells or len(self.rows)+len(cells)>512:
            raise ValueError('Missing or excessive observations.')
        for cell in cells:
            self.rows.append(dict(slot=len(self.types),field=field,value=cell))
        self.types.append(shape(value))
        return Expr('argument',declared=self.types[-1],value=len(self.types)-1)

    def finish(self,root,presentation='text'):
        return Calculation(Flow(root,tuple(self.types)),
                           Table.observe('language_operands',self.rows,'language'),presentation)


def op(name,*children):
    return Expr(name,children)


def every(*children):
    return op('all',op('flags',*children))


def some(*children):
    return op('any',op('flags',*children))
