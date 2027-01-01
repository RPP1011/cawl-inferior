"""Compatibility imports for clients of the former Python synthesis module."""
from rulelab.python import *
from rulelab.discovery.support import *
from rulelab.discovery.problem import Problem
from rulelab.discovery.beam import Beam as Compose, Witness
from rulelab.planner import Planner, synth


class Search(Problem):
    def generate(self):
        return Planner().synthesize(self)
