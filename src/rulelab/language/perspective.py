"""Bind grammatical subjects and the scope of a proposition before reading its content."""
from dataclasses import dataclass, asdict
import re

import language
from logic import nums
from rulelab.language.roles import Scope, roles
from world_data import Table


def grammar():
    return roles().grammar


def scope(words,notebook=None):
    return roles().scope(words,notebook)


@dataclass(frozen=True)
class Group:
    qty: int
    color: str
    item: str
    surface: str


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


def report(line,path,notebook):
    from rulelab.language.inventory import groups
    text = language.clean(line)
    # A leading location or list introduction belongs to the report, not the subject.
    text = re.sub(r'^(?:on|in|at) [^,]+,\s*','',text)
    parsed = scope(text.split(),notebook)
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


def reports(line,path,notebook=None):
    """Split coordinated clauses only when the next group has its own subject and verb."""
    parts = re.split(r'\s+(?:and|while|but)\s+(?=[\w-]+ (?:can )?\w+\b)',line,flags=re.I)
    clauses = [parts[0]]
    for part in parts[1:]:
        if part.lower().split()[0] not in nums and scope(part.lower().split(),notebook):
            clauses.append(part)
        else:
            clauses[-1] += ' and '+part
    parsed = tuple(report(part,path,notebook) for part in clauses)
    if any(parsed) and not all(parsed):
        raise ValueError('Incomplete coordinated observation.')
    return parsed if all(parsed) else ()


def ground_reports(world,request):
    """Use a private snapshot for prose and the same view for durable world facts."""
    from rulelab.language.events import scoped_narrative
    from rulelab.language.inventory import inventories
    from rulelab.language.reading import Bound
    lines = language.clauses(request.stem)
    if not lines or len(lines)>240:
        return
    question = language.clean(lines.pop())
    if not lines and not world.reports:
        return
    # Existing grammars own the query. A report can restrict its inputs only.
    query = language.query(question)
    event = question.startswith('where ') and (query or scope(question.split()[1:],world.notebook))
    size = any(r.name=='size' and r.start==0 for r in
               world.relation_grammar().read(tuple(question.rsplit(',',1)[-1].split())))
    if not event and not size and not question.startswith(('is ','what ')):
        return
    plain,local = [],[]
    for i,line in enumerate(lines):
        claims = reports(line,f'/input/{i}',world.notebook)
        if claims:
            local.extend(claims)
        else:
            plain.append(line)
    if not local and (lines or not world.reports):
        return
    if local and all(r.scope==Scope('owns',r.scope.agent) for r in local) and (
            plain or not size):
        return  # preserve the event and quantity readers for transfers
    world.reports += tuple(local)
    collection(world.reports)
    if event:
        return scoped_narrative(world,request,question,plain)
    if plain:
        raise ValueError('Unresolved statement alongside a scoped report.')
    if reading:=inventories(world,request,question):
        return reading
    if local:
        return Bound(request,'records',reason='Unresolved query over scoped observations.')
