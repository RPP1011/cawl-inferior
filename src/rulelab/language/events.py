"""Turn a narrative into event frames and a query over the staged story."""
from dataclasses import dataclass
import language
from scene import World


@dataclass(frozen=True)
class Narrative:
    clauses: tuple
    frames: tuple
    query: tuple

    def execute(self,world):
        world.story = World()
        for frame in self.frames:
            world.story.apply(frame)
        answer = world.story.resolve(*self.query)
        if not answer or not answer.proof:
            raise ValueError('No supporting events.')
        facts = [dict(source=self.clauses[f.line-1],**vars(f)) for f in self.frames]
        return dict(answer=answer.value,source='world',engine='scene',support=answer.proof,
                    kind=self.query[0],confidence=answer.reliability,missing=[],
                    query=self.query,question=self.clauses[-1],facts=facts,
                    steps=[f.render() for f in self.frames if f.line in answer.proof]+[answer.how],
                    state=world.story.snapshot(),
                    derivation=dict(kind='events',query=self.query,support=answer.proof))


def narrative(text):
    lines = language.clauses(text)
    if not 2<=len(lines)<=240:
        return
    query = language.query(lines[-1])
    if not query:
        return
    frames,missing = language.parse(lines[:-1])
    if missing or {f.line for f in frames}!=set(range(1,len(lines))):
        return
    return Narrative(tuple(lines),tuple(frames),query)


def ledger(text):
    """Use the existing quantity parser for observations only."""
    import quantity_next
    from rulelab.language.derivation import Inputs, op
    if len(text)>1800 or not (parts:=quantity_next.narrative(text)):
        return
    parsed = quantity_next.stock_frame(*parts)
    if not parsed:
        return
    frame,owners,items = parsed
    if (frame.target!='final' or len(owners)!=1 or len(items)!=1
            or len(frame.events)<2 or frame.events[0].op!='snapshot'):
        return
    inputs = Inputs()
    for i,e in enumerate(frame.events):
        if (e.value.denominator!=1 or e.owner!=owners[0] or e.item!=items[0]
                or e.other or i and e.op not in ('in','out')):
            return
        term = inputs.observe(f'{e.op} {e.owner} {e.item}',int(e.value))
        root = term if not i else op('+' if e.op=='in' else '-',root,term)
    return inputs.finish(root)
