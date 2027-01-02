"""Bind grammatical subjects and the scope of a proposition before reading its content."""
from dataclasses import dataclass, asdict
from functools import lru_cache
import json
from pathlib import Path
import re

import language
from logic import COLORS, num, nums
from rulelab.rewrite import Grammar
from world_data import Table


@lru_cache(maxsize=1)
def grammar():
    examples = json.loads(Path(__file__).with_suffix('.json').read_text())
    return Grammar([(x.split(),y.split()) for x,y in examples],identity=('robin','sam'))


@dataclass(frozen=True)
class Scope:
    predicate: str
    agent: str = ''
    believer: str = ''


@dataclass(frozen=True)
class Group:
    qty: int
    color: str
    item: str


@dataclass(frozen=True)
class Report:
    scope: Scope
    source: str
    path: str
    groups: tuple = ()
    events: tuple = ()

    def describe(self):
        return dict(**asdict(self.scope),source=self.source,path=self.path)


def collection(reports):
    """Project the same scope and provenance onto every observable quantity or event."""
    rows,paths = [],[]
    for i,report in enumerate(reports):
        shared = dict(report=i,**asdict(report.scope))
        for group in report.groups:
            rows.append(dict(shared,**asdict(group)))
            paths.append((report.path,))
        for frame in report.events:
            rows.append(dict(shared,relation=frame.op,item=frame.args[0],target=frame.args[1]))
            paths.append((report.path,))
    table = Table.observe('perspectives',rows,'perspectives')
    return Table(table.origin,table.rows,tuple(paths))


def head(words):
    """The learned rewrite exchanges subject and predicate, including in questions."""
    g = grammar()
    for width in (3,2):
        part = words[:width]
        if len(part)!=width:
            continue
        who = part[1] if part[0] in ('can','do','does') else part[0]
        if not re.fullmatch(r'[^\W\d_][\w-]*',who) or who in ('he','she','they','it','we','who','there'):
            continue
        if width==3 and not (part[0] in ('can','do','does') or part[1]=='can'):
            continue
        value = g.predict(part,variables=(who,))
        if (value and len(value)==2 and value[0] in ('observes','owns','believes')
                and ('can' not in part or value[0]=='observes')):
            return Scope(*value),words[width:]


def scope(words):
    """A belief encloses a proposition. Its subject may differ from the observer."""
    believer = ''
    first = head(words)
    if first and first[0].predicate=='believes':
        believer,words = first[0].agent,first[1]
        if words[:1]==['that']:
            words = words[1:]
        first = head(words)
    if words[:2] in (['there','is'],['there','are'],['are','there']):
        return Scope('exists','',believer),words[2:]
    if first:
        inner,rest = first
        if inner.predicate=='believes':
            raise ValueError('Nested belief requires another scope.')
        return Scope(inner.predicate,inner.agent,believer),rest
    if believer:
        return Scope('asserts','',believer),words


def groups(body):
    from rulelab.language.inventory import singular
    result = []
    for part in re.split(r',\s*(?:and\s+)?|\s+and\s+',body):
        words = part.split()
        if len(words)<2 or not (words[0] in nums or words[0].isdigit() or words[0]=='no'):
            return ()
        count = words.pop(0)
        color = words.pop(0) if words[0] in COLORS else ''
        if not words or len(words)>5 or any(not re.fullmatch(r'[^\W\d_][\w-]*',w)
                or w in ('but','except','or','not','if','then','with','in','on','at','from',
                         'more','less','than','only','of','to','each','is','are') for w in words):
            return ()
        qty = 0 if count=='no' else num(count)
        if qty>10**12:
            raise ValueError('Quantity exceeds the observation budget.')
        result.append(Group(qty,color,singular(' '.join(words))))
    return tuple(result)


def report(line,path):
    text = language.clean(line)
    # A leading location or list introduction belongs to the report, not the subject.
    text = re.sub(r'^(?:on|in|at) [^,]+,\s*','',text)
    parsed = scope(text.split())
    if not parsed:
        return
    context,rest = parsed
    body = ' '.join(rest)
    if ':' in body:
        intro,body = body.split(':',1)
        if context.predicate!='observes' or not re.search(r'\b(?:row|line|things|objects|items)\b',intro):
            raise ValueError('Unsupported list introduction.')
    if context.predicate!='asserts' and (items:=groups(body.strip())):
        return Report(context,line,path,groups=items)
    if context.predicate=='owns' and not context.believer:
        return  # ordinary possession events still belong to the event grammar
    if context.predicate=='observes':
        body = body.removeprefix('that ')
        if ' is ' not in body:
            body = re.sub(r' (in|on|at|inside) ',r' is \1 ',body,count=1)
    if context.predicate in ('asserts','observes'):
        frames,missed = language.parse([body])
        if frames and not missed and all(f.op in ('at','inside') for f in frames):
            return Report(context,line,path,events=tuple(frames))
    raise ValueError('Incomplete scoped observation.')


def reports(line,path):
    """Split coordinated clauses only when the next group has its own subject and verb."""
    parts = re.split(r'\s+(?:and|while|but)\s+(?=[\w-]+ (?:can )?\w+\b)',line,flags=re.I)
    clauses = [parts[0]]
    for part in parts[1:]:
        if scope(part.lower().split()) and part.lower().split()[0] not in nums:
            clauses.append(part)
        else:
            clauses[-1] += ' and '+part
    parsed = tuple(report(part,path) for part in clauses)
    if any(parsed) and not all(parsed):
        raise ValueError('Incomplete coordinated observation.')
    return parsed if all(parsed) else ()
