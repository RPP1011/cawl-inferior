"""One candidate representation for every RuleLab program source."""
from dataclasses import dataclass

from rulelab.flow.expression import Flow
from rulelab.verification import assess


@dataclass(frozen=True)
class Proposal:
    """Every candidate has a single source for execution, tracing and rendering."""
    program: Flow
    support: float

    @property
    def steps(self):
        return self.program.labels

    @property
    def body(self):
        return self.program.body()

    def evaluate(self,*args):
        return self.program.run(*args)

    def verify(self,cases,**options):
        return assess(self.program.run,cases,**options)
