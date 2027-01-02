"""Estimate operation preferences from the outcomes of primitive demonstrations.

Training observes phrases, inputs and expected values only. A fixed operator
catalog supplies possible actions, never their desired labels. Every execution
is counted as success or failure. The model is fitted once per process.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from rulelab.discovery.keys import FINISH, TRANSFORMS, apply_key, candidates, kind, observe_finish


STOP = frozenset("a an the of from in for to with by and at on as is its".split())


def words(text):
    tokens = [w for w in re.findall(r"[a-z]+",text.lower()) if w not in STOP]
    return frozenset(tokens) | {a+" "+b for a,b in zip(tokens,tokens[1:])}


def domain(values):
    kinds = {kind(v) for v in values}
    return next(iter(kinds)) if len(kinds)==1 else "mixed"


def same(x,y):
    if type(x)!=type(y):
        return False
    if type(x) in (list,tuple):
        return len(x)==len(y) and all(same(a,b) for a,b in zip(x,y))
    return x==y


@dataclass(frozen=True)
class Signal:
    evidence: tuple
    prior: float

    @property
    def score(self):
        return sum(v for _,v in self.evidence)+self.prior


@dataclass(frozen=True)
class Ranked:
    program: object
    signals: tuple
    score: float
    probability: float

    def explain(self):
        return [dict(operation=name, log_prior=round(signal.prior,4),
                     terms={word:round(weight,4) for word,weight in signal.evidence})
                for name,signal in zip(self.program.steps,self.signals)]


class Policy:
    def __init__(self):
        self.outcomes = defaultdict(Counter)
        # Preserve the complete demonstrated wording alongside ranking features.
        self.phrases = defaultdict(set)
        self.trials = 0
        self.lessons = 0

    def observe(self,role,items,expected,phrases,keys=None):
        """Derive supervision by trying every operation, rejecting ambiguous lessons."""
        if role=="transform":
            choices = TRANSFORMS
            def evaluate(name):
                return apply_key(name,items)
        elif role=="finish" and keys is not None and len(keys)==len(items):
            choices = FINISH
            def evaluate(name):
                return observe_finish(name,items,keys)
        else:
            raise ValueError("Unknown lesson or mismatched keys")
        winners = []
        for name in choices:
            try:
                if same(evaluate(name),expected):
                    winners.append(name)
            except (TypeError,ValueError,ArithmeticError,IndexError,AttributeError):
                continue
        if len(winners)!=1 or not phrases:
            raise ValueError(f"Need one unambiguous demonstration, found {winners}")
        shape = domain(items if keys is None else keys)
        for phrase in phrases:
            form = tuple(re.findall(r'[^\W_]+',phrase.casefold()))
            if form:
                self.phrases[form].add((role,winners[0]))
        for name in choices:
            won = name==winners[0]
            self.outcomes[role,name,"shape",shape][won] += 1
            for phrase in phrases:
                self.outcomes[role,name,"all"][won] += 1
                for word in words(phrase):
                    self.outcomes[role,name,"word",word][won] += 1
        self.trials += len(choices)
        self.lessons += 1
        return winners[0]

    def signal(self,role,name,shape,tokens):
        # Bernoulli likelihood ratio with a half-count prior. Keep positive
        # evidence so unrelated words do not veto a step in a longer request.
        total = self.outcomes[role,name,"all"]
        observations = self.outcomes.get((role,name,"shape",shape),{})
        prior = math.log((observations.get(True,0)+1)/(sum(observations.values())+2))
        features = []
        for token in sorted(tokens):
            counts = self.outcomes.get((role,name,"word",token))
            if not counts or not counts[True]:
                continue
            pos = (counts[True]+0.5)/(total[True]+1)
            neg = (counts[False]+0.5)/(total[False]+1)
            if pos>neg:
                features.append((token,math.log(pos/neg)))
        return Signal(tuple(features),prior)

    def rank(self,search,*,uniform=False,limit=24):
        """Factorize path scores by operation. Only the top K get example checks."""
        tokens = words(search.text)
        signals = {}
        def signal(role,name,shape):
            if uniform:
                return Signal((),0.)
            key = role,name,shape
            if key not in signals:
                signals[key] = self.signal(role,name,shape,tokens)
            return signals[key]

        scored = []
        values = [x for args,_ in search.cases for x in args[0]] if (
            search.n==1 and search.supports(0,list,tuple)) else []
        columns = {():values}
        shapes = {():domain(values)}
        for program in candidates(search.cases):
            path = program.path
            steps = []
            try:
                for i,name in enumerate(path):
                    before = columns[path[:i]]
                    steps.append(signal("transform",name,shapes[path[:i]]))
                    if path[:i+1] not in columns:
                        columns[path[:i+1]] = apply_key(name,before)
                        shapes[path[:i+1]] = domain(columns[path[:i+1]])
                steps.append(signal("finish",program.finish,shapes[path]))
            except (ValueError,ArithmeticError,TypeError,IndexError,AttributeError):
                continue
            if not uniform:
                # Each word can support at most one transform. A superlative
                # can still describe both the key and the finishing action.
                if not all(s.evidence for s in steps):
                    continue
                if len(path)==2:
                    left,right = (dict(s.evidence) for s in steps[:2])
                    for term in left.keys() & right.keys():
                        (right if left[term]>=right[term] else left).pop(term)
                    if not left or not right:
                        continue
                    steps[:2] = [Signal(tuple(d.items()),s.prior)
                                 for d,s in zip((left,right),steps)]
            # A shared word contributes once, even across different roles.
            weights = {}
            for step in steps:
                for term,weight in step.evidence:
                    weights[term] = max(weight,weights.get(term,0))
            score = 0. if uniform else sum(weights.values())+sum(s.prior for s in steps)
            scored.append((score,program,tuple(steps)))
        if not scored:
            return []
        scored.sort(key=lambda x:-x[0])
        high = scored[0][0]
        denominator = sum(math.exp(v-high) for v,_,_ in scored)
        return [Ranked(p,s,v,math.exp(v-high)/denominator) for v,p,s in scored[:limit]]


def fit(data):
    model = Policy()
    for role,blocks in data.items():
        for block in blocks:
            for outcome,phrases in block["lessons"]:
                model.observe(role,block["items"],outcome,phrases,block.get("keys"))
    return model


@lru_cache(maxsize=1)
def trained():
    return fit(json.loads(Path(__file__).with_name("operator_lessons.json").read_text()))


def teach(session,lesson):
    """Apply a bounded, unambiguous observation to a private world revision."""
    from copy import deepcopy
    from world_data import Table, scalar
    if (not isinstance(lesson,dict) or not {"phrase","items","expected"}<=lesson.keys()
            or lesson.keys()-{"phrase","items","expected","keys"}):
        raise ValueError("Supply phrase, items, expected and optionally keys.")
    phrase = lesson["phrase"]
    items,keys = lesson["items"],lesson.get("keys")
    def small(v,depth=0):
        if type(v) is list and depth<2:
            return len(v)<=24 and all(small(x,depth+1) for x in v)
        return type(v) in (int,float,str) and scalar(v)
    if (not isinstance(phrase,str) or not 1<=len(phrase)<=96 or not words(phrase)
            or type(items) is not list or not items or not small(items)
            or not small(lesson["expected"]) or "keys" in lesson and
            (type(keys) is not list or not small(keys))):
        raise ValueError("Use a short phrase and small flat or nested arrays.")
    world = session.world
    history = world.tables.get("operator_history")
    rows = list(history.rows) if history else []
    if len(rows)>=64:
        raise ValueError("Reset before teaching more than 64 operations.")
    model = deepcopy(world.operator_policy or trained())
    role = "finish" if keys is not None else "transform"
    previous = model.trials
    winner = model.observe(role,items,lesson["expected"],[phrase],keys)
    row = dict(phrase=phrase,role=role,operation=winner,items=len(items),
               trials=model.trials-previous)
    table = Table.observe("operator_history",rows+[row],"python/demonstration")
    state = world.stage(tables={"operator_history":table})
    state.operator_policy = model
    session.world = state
    return dict(source="operator",answer=winner,revision=state.revision,trace=row)
