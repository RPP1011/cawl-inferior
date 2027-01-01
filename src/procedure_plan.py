"""Bounded search over explicit facts. Actions describe possible transitions only."""
from dataclasses import dataclass
from heapq import heappop, heappush


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value)>128:
        raise ValueError("Expected a nonempty action or fact up to 128 characters.")
    return value


def facts(values, limit=1024):
    if not isinstance(values,list) or len(values)>limit:
        raise ValueError("Supply a bounded list of fact names.")
    return frozenset(map(label,values))


@dataclass(frozen=True)
class Action:
    name: str
    requires: frozenset
    adds: frozenset
    removes: frozenset

    @classmethod
    def parse(cls, step):
        if isinstance(step, str):
            step = sentence(step)
        if not isinstance(step,dict) or step.keys()-{"name","requires","adds","removes"}:
            raise ValueError("Supply name, requires, adds and optional removes.")
        action = cls(label(step.get("name")), facts(step.get("requires"),64),
                     facts(step.get("adds"),64), facts(step.get("removes",[]),64))
        if action.adds & action.removes:
            raise ValueError("A step cannot both add and remove a fact.")
        return action

    def apply(self, state):
        if not self.requires <= state:
            raise ValueError("Prerequisite not satisfied.")
        return (state-self.removes) | self.adds


def sentence(text):
    """Controlled form: Pack when inspected and paid. Add packed. Remove loose."""
    import re
    match = re.fullmatch(r"([^.\n]+?) when ([^.\n]+)\. Add ([^.\n]+)\.(?: Remove ([^.\n]+)\.)?",text)
    if not match:
        raise ValueError("Use 'Action when fact and fact. Add fact. Remove fact.'")
    name, need, add, remove = match.groups()
    return dict(name=name, requires=need.split(" and "), adds=add.split(" and "),
                removes=remove.split(" and ") if remove else [])


def relaxed(state, goal, actions):
    """Estimate distance by counting shared supporting actions, ignoring deletes.

    Failure even without deletes proves unreachability. A heuristic success still
    requires a concrete search and replay with every removal in effect.
    """
    known = set(state)
    support = {}
    while not goal <= known:
        new = {}
        for action in actions:
            if action.requires <= known:
                for fact in action.adds-known:
                    new.setdefault(fact,action)
        if not new:
            return None, goal-known
        support.update(new)
        known.update(new)
    used = set()
    needed = set(goal-state)
    while needed:
        step = support[needed.pop()]
        if step not in used:
            used.add(step)
            needed.update(step.requires-state)
    return len(used),set()


def plan(start, goal, actions, budget):
    """Greedy best-first search. The first executable plan need not be shortest."""
    if goal <= start:
        return [], "satisfied", 0, []
    # Remove actions that cannot contribute to a positive goal or any prerequisite.
    relevant = set(goal)
    previous = -1
    while len(relevant)!=previous:
        previous = len(relevant)
        for action in actions:
            if action.adds & relevant:
                relevant.update(action.requires)
    actions = [a for a in actions if a.adds & relevant]
    cost, absent = relaxed(start,goal,actions)
    if absent:
        return None, "unreachable", 0, sorted(absent)
    parents = {start:None}
    queue = [(cost,0,0,start)]
    while queue:
        _,depth,_,state = heappop(queue)
        for action in actions:
            if not action.requires <= state or action.adds <= state:
                continue
            nxt = action.apply(state)
            if nxt in parents:
                continue
            if len(parents)>=budget:
                return None,"budget",len(parents),[]
            parents[nxt] = state,action
            if goal <= nxt:
                path = []
                while parents[nxt]:
                    nxt,step = parents[nxt]
                    path.append(step.name)
                return path[::-1],"planned",len(parents),[]
            estimate,missing = relaxed(nxt,goal,actions)
            if not missing:
                heappush(queue,(estimate,depth+1,len(parents),nxt))
    return None,"unreachable",len(parents),[]
