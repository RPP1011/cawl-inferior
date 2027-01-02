"""Induce vocabulary and operations from grounded observations, offline.

The frozen payload contains identifiers from a finite algebra. It cannot
supply executable code, renderer templates, URLs to fetch or prompt rules.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
from collections import defaultdict
from copy import deepcopy

from rulelab.relational.algebra import NUMBER, FLAG, Operation, Program, Step, seq
from rulelab.flow.binder import OPS_FLOW, BOUNDS, SCANS, Scan, vocabulary
from rulelab.relational.grammar import Grammar, tokens
from world_data import Table


@dataclass(frozen=True)
class Hypothesis:
    operator: Operation
    cost: int = 1
    definition: object = None

    @property
    def kind(self):
        if isinstance(self.definition,Program):
            return 'composition'
        if isinstance(self.definition,Scan):
            return 'procedure'
        return 'lexical'


@lru_cache(maxsize=1)
def hypotheses():
    reducers = ('sum','mean','high','low','product','size')
    out = {k:Hypothesis(OPS_FLOW[k]) for k in (*reducers,*SCANS)}
    for phrase,(symbol,fn) in BOUNDS.items():
        name = 'compare '+symbol
        if name not in out:
            op = Operation(('record',),FLAG,lambda pair,f=fn:f(*pair),'')
            out[name] = Hypothesis(op,1,phrase)

    # Search over a common numeric domain. Each optional stage is typed before
    # any example output is inspected. Prefer the shortest consistent program.
    for ref,transform,reduce,final in product(
            (None,*reducers),(None,'abs','square'),reducers,(None,'sqrt','abs','square')):
        steps = tuple(filter(None,(Step(ref,'center') if ref else None,
                       Step(transform,'map') if transform else None,
                       Step(reduce),Step(final) if final else None)))
        if len(steps)==1:
            continue
        program = Program('input',steps)
        t = seq(NUMBER)
        for step in steps:
            t = step.infer(t)
            if not t:
                break
        if t==NUMBER:
            name = ' / '.join(map(str,steps))
            out[name] = Hypothesis(Operation(('sequence',),t,program.run,''),len(steps),program)

    states = (*SCANS,'size')
    for left,right,symbol in product(states,states,('/','-','+')):
        if left==right or (symbol=='+' and left>right):
            continue
        scan = Scan(left,right,symbol)
        name = f'scan {left} {symbol} {right}'
        out[name] = Hypothesis(Operation(('sequence',),seq(NUMBER),scan.run,''),3,scan)
    return out


def induce(examples,checks,*,options=None):
    """Held-out observations can veto a unique choice, never break a tie."""
    if len(examples)<2 or not checks or {repr(x) for x,_ in examples}&{repr(x) for x,_ in checks}:
        raise ValueError('Use separate demonstrations and verification inputs.')
    if options is None:
        options = hypotheses()
    xs,ys = zip(*examples)
    matches = Grammar.identify(xs,ys,{k:v.operator for k,v in options.items()})
    cost = min((options[k].cost for k in matches),default=None)
    winners = [k for k in matches if options[k].cost==cost]
    if len(winners)!=1:
        return ('ambiguous' if winners else 'unsupported'),'',len(matches)
    name, = winners
    xs,ys = zip(*checks)
    if not Grammar.identify(xs,ys,{name:options[name].operator}):
        return 'contradicted','',len(matches)
    return 'verified',name,len(matches)


def expand(grammar,forms,attested):
    """Transfer a modifier only if at least three distinct heads agree.

    For example, an expanding window can acquire the modifier used with
    other known scans. Require shared types for alternate names of the head.
    """
    heads = {form[0]:next(iter(ops)) for form,ops in grammar.lexicon.items()
             if len(form)==1 and len(ops)==1}
    frames = defaultdict(dict)
    for form,names in grammar.lexicon.items():
        if len(form)==2 and form[1] in heads and len(names)==1:
            frames[form[0]][heads[form[1]]] = next(iter(names))
    extended = defaultdict(set)
    for phrase,name in forms.items():
        words = tokens(phrase)
        if len(words)!=2 or words[1] not in heads:
            continue
        modifier,head = words
        key = heads[head]
        if isinstance(hypotheses()[name].definition,Scan) or name in SCANS:
            extended[modifier,key].add(name)
    for (modifier,key),names in extended.items():
        if len(names)!=1:
            continue
        name, = names
        correspondence = {k:next(iter(v)) for (m,k),v in extended.items()
                          if m==modifier and len(v)==1}
        prefixes = {modifier}
        for prefix,frame in frames.items():
            shared = frame.keys() & correspondence.keys()
            if len(shared)>=3 and all(frame[k]==correspondence[k] for k in shared):
                prefixes.add(prefix)
        for word,op in sorted(heads.items()):
            if (word in attested and op==key and seq(NUMBER) in grammar.domains.get((key,word),set())):
                for prefix in sorted(prefixes):
                    yield f'{prefix} {word}',name,modifier


def learn(world,lessons):
    """Read source-backed examples, stage the accepted and declined interpretations."""
    grammar = deepcopy(vocabulary(stock=True))
    findings,forms,origins,attested = [],{},{},set()
    for record,examples,checks in lessons:
        status,name,count = induce(examples,checks)
        finding = dict(record,status=status,operation=name,matches=count,
                       kind=hypotheses()[name].kind if name else '',
                       examples=len(examples),checks=len(checks))
        findings.append(finding)
        if status!='verified':
            continue
        for phrase in record['phrases'].split(' | '):
            if not phrase or ' '.join(tokens(phrase))!=phrase or len(tokens(phrase))>6:
                raise ValueError('Invalid reference phrase')
            attested.add(tokens(phrase)[-1])
            if tokens(phrase) in grammar.lexicon:
                continue
            if phrase in forms and forms[phrase]!=name:
                forms[phrase] = None
                continue
            forms[phrase] = name
            origins[phrase] = record['id']
    forms = {p:n for p,n in forms.items() if n}
    derived = {}
    for phrase,name,modifier in expand(grammar,forms,attested):
        if phrase in forms or tokens(phrase) in grammar.lexicon:
            continue
        source = next(p for p,n in forms.items() if n==name and p.startswith(modifier+' '))
        if phrase in derived and derived[phrase][0]!=name:
            derived[phrase] = (None,None)
        else:
            derived[phrase] = name,source
    bindings = [dict(phrase=p,operation=n,evidence=origins[p],via='reference')
                for p,n in sorted(forms.items())]
    bindings += [dict(phrase=p,operation=n,evidence=origins[source],via='analogy')
                 for p,(n,source) in sorted(derived.items()) if n]
    payload = dict(evidence=findings,bindings=bindings)
    restore(grammar,payload)
    return world.stage(tables=tables(payload)),payload


def tables(payload):
    return {'grammar_'+key:Table.observe('grammar_'+key,rows,'numeric grammar')
            for key,rows in payload.items()}


def restore(grammar,payload):
    verified = {row['id']:row['operation'] for row in payload['evidence']
                if row['status']=='verified'}
    grammar.unresolved = {tokens(p) for row in payload['evidence'] if row['status']!='verified'
                          for p in row['phrases'].split(' | ')}
    for binding in payload['bindings']:
        phrase,name,source = (binding[k] for k in ('phrase','operation','evidence'))
        if (tokens(phrase) in grammar.lexicon or ' '.join(tokens(phrase))!=phrase
                or not 1<=len(tokens(phrase))<=6 or verified.get(source)!=name):
            raise ValueError('Invalid or conflicting frozen binding')
        definition = hypotheses()[name].definition
        if definition is not None:
            grammar.definitions[name] = definition
        grammar.bind(phrase,name)
        if not isinstance(definition,tuple):
            grammar.domains[name,phrase].add(seq(NUMBER))
        grammar.evidence[phrase] = source


@dataclass(frozen=True)
class Lesson:
    """Comparable, user-labeled cases for one reading of a phrase in one domain."""
    paths: tuple
    samples: tuple
    status: str = 'collecting'
    winner: object = None

    def summary(self,phrase,inputs):
        return dict(phrases=phrase,domain=', '.join(map(str,inputs))[:160],
                    status=self.status,operation=self.winner.operation if self.winner else '',
                    examples=len(self.samples)-int(bool(self.winner)),checks=int(bool(self.winner)))


def with_lessons(payload,lessons):
    """Expose pending, verified and withdrawn lessons in the existing grammar views."""
    rows = {k:list(v) for k,v in payload.items()}
    for i,((phrase,inputs),lesson) in enumerate(lessons.items()):
        label = f'session:{i}'
        rows['evidence'].append(dict(id=label,kind='dictionary',**lesson.summary(phrase,inputs)))
        if lesson.winner:
            rows['bindings'].append(dict(phrase=phrase,operation=lesson.winner.operation,
                                         evidence=label,via=lesson.winner.source))
    return rows


def confirmed(grammar,lessons,inputs):
    view = grammar.overlay()
    for (phrase,domain),lesson in lessons.items():
        if (not lesson.winner or (inputs is not None and tuple(inputs)!=domain)
                or tokens(phrase) in view.lexicon):
            continue
        lesson.winner.install(view)
        view.confirmed[phrase] = lesson.winner
    return view


def accumulate(old,options,cases,selected):
    """Hold out the last distinct label. Never use generated probes as supervision."""
    from rulelab.flow.definitions import operation
    from rulelab.verification import equal
    paths = tuple(f.root.describe() for f,m in options)
    if old and old.paths!=paths:
        return old  # A different composition is a different experiment.
    samples = list(old.samples if old else ())
    for args,y in cases:
        x, = args
        for previous,label in samples:
            if repr(previous)==repr(x):
                if not equal(y,label):
                    return Lesson(paths,tuple(samples),'contradicted')
                break
        else:
            if len(samples)>=16 or len(repr((x,y)))>1024:
                return old
            samples.append(deepcopy((x,y)))
    samples = tuple(samples)
    if len(samples)<3 or all(equal(y,samples[0][1]) for _,y in samples):
        return Lesson(paths,samples)
    pool = {path:Hypothesis(operation(f)) for path,(f,_) in zip(paths,options)}
    status,name,_ = induce(samples[:-1],samples[-1:],options=pool)
    if status=='verified':
        if not selected or selected.root.describe()!=name:
            return Lesson(paths,samples,'unresolved')
        return Lesson(paths,samples,status,options[paths.index(name)][1])
    return Lesson(paths,samples,status)


def record(world,reading,cases,result,trace,*,relation=False):
    """Stage lexical observations with the pending synthesis record, scoped to this session."""
    from dataclasses import replace
    from rulelab.verification import assess
    from rulelab.relational.search import Candidate
    trials = [dict(row) for row in reading.trials]
    lessons = world.word_lessons.copy()
    flows = (reading.flow,) if reading.flow else tuple(c.program for c in reading.branches)
    # Never attribute a joint success to individual gaps.
    options = tuple((flow,group[0]) for flow,group in zip(flows,reading.meanings) if len(group)==1)
    supported = True
    for flow,m in options:
        if not cases:
            continue
        verdict = assess(flow.run,cases,variable='meaning',branch=Candidate(flow,1.,(),()))
        for row in trials:
            if row['phrase']==m.phrase and row['operation']==m.operation:
                row.update(checks=verdict['checks'],verification=verdict['status'])
        key = (m.phrase,reading.inputs)
        if reading.confirmed and verdict['status']=='contradicted':
            lessons[key] = replace(lessons[key],status='contradicted',winner=None)
        if verdict['status']=='unresolved':
            supported = False
    if (cases and options and supported and len(reading.inputs)==1 and not reading.taught
            and len({m.phrase for _,m in options})==1 and 'unknown' not in str(reading.inputs)):
        key = (options[0][1].phrase,reading.inputs)
        old = lessons.get(key)
        if not reading.confirmed and (not old or old.status!='contradicted') and (old or len(lessons)<32):
            updated = accumulate(old,options,cases,result)
            if updated:
                lessons[key] = updated
        if key in lessons:
            trace['rulelab']['lesson'] = lessons[key].summary(*key)
    trace['rulelab']['meanings'] = trials
    if relation:
        state = world.stage()
    else:
        table = Table.observe('synthesis_meanings',trials,'dictionary interpretation')
        state = world.stage(tables={'synthesis_meanings':table})
    state.word_lessons = lessons
    trace['revision'] = state.revision
    return state
