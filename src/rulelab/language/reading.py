"""Input syntax is separate from choosing and evaluating an interpretation."""
from dataclasses import dataclass
from functools import lru_cache
import re

from rulelab.language.observe import observe


@dataclass(frozen=True)
class Request:
    text: str
    stem: str
    choices: tuple = ()
    mode: str = 'text'
    grammar: dict | None = None


def read(text,mode='text',choices=(),grammar=None):
    if not isinstance(text,str):
        raise ValueError('Expected text.')
    t = text.strip()
    if mode=='options' and (len(t)>10000 or not isinstance(choices,list)
            or not 2<=len(choices)<=36 or any(not isinstance(v,str) or len(v)>2000 for v in choices)):
        raise ValueError('Check question and options')
    if mode in ('entailment','equivalence','options') or choices:
        return Request(t,t,tuple(choices),mode,grammar)
    stem = t.partition('\nGive only the final answer')[0].strip()
    parts = re.split(r'(?:^|\n)\s*(?:\([A-Z]\)|[A-Z][.):])\s*',stem)
    if len(parts)>=3:
        stem = parts[0].partition('\nOptions:')[0].strip()
        choices = tuple(o.strip() for o in parts[1:])
    return Request(t,stem,choices,mode,grammar)


def pair(data):
    if (not isinstance(data,dict) or set(data)!={'left','right','relation'}
            or data['relation'] not in ('entailment','equivalence')
            or any(not isinstance(data[k],str) or not 1<=len(data[k].strip())<=4096
                   for k in ('left','right'))):
        raise ValueError('Compare two short texts for entailment or equivalence.')
    return read(data['left'],data['relation'],(data['right'],))


@dataclass(frozen=True)
class Bound:
    request: Request
    route: str
    programs: tuple = ()
    reason: str = ''
    changes: tuple = ()
    operation: str = ''
    reports: tuple = ()

    @property
    def reading(self):
        """Every request has one, including those no compiler recognizes."""
        return observe(self.request.text)


def bind(world,request):
    """Only a compiler can introduce a reading. Failure never invokes a ranker."""
    from rulelab.language.records import ground
    from rulelab.language.events import narrative, ledger
    from rulelab.language.expressions import compile_request
    if request.mode in ('entailment','equivalence'):
        return Bound(request,'pair')
    if request.text.split(maxsplit=1)[:1]==['/call'] and request.mode=='text':
        return Bound(request,'unknown')
    bound = ground(world,request)
    if bound is not None:
        return bound
    if request.mode=='world' or (request.mode!='understand' and (world.facts or world.scene)
                                and len(request.stem)<=1200 and request.stem.endswith('?')):
        if world.unread and (claimed:=claim(world,request)).route=='claims':
            # The story answers first. Claims can only fill its silence.
            from copy import copy
            story = copy(world).respond(None,question=request.stem,options=request.choices)
            if story['answer'] is None and 'unread' not in story:
                return claimed
        return Bound(request,'world')
    if len(request.text)>(14000 if request.mode=='understand' else 10000) or len(request.choices)>36:
        return Bound(request,'unknown',reason='Request exceeds the interpretation budget.')
    try:
        if compiled:=compile_request(request):
            name,program = compiled
            return Bound(request,'flow',(program,),operation=name)
        text = request.stem.removeprefix('/understand ').removeprefix('/读 ')
        if program:=narrative(text):
            return Bound(request,'events',(program,))
        if re.search(r'\bhow (?:many|much)\b',text,re.I) and (program:=ledger(text)):
            return Bound(request,'flow',(program,),operation='ledger')
    except (ValueError,KeyError,IndexError,TypeError,SyntaxError,ArithmeticError,StopIteration,AttributeError,RecursionError):
        return Bound(request,'incomplete',reason='Incomplete or unsupported operands.')
    return claim(world,request)


def claim(world,request):
    """Consult word rules last. A question without an answer keeps the unknown route."""
    from rulelab.language.claims import compile_question
    question,reason = compile_question(world,request)
    if question:
        return Bound(request,'claims',(question,))
    return Bound(request,'unknown',reason=reason or 'No grounded interpretation.')


@lru_cache(maxsize=1)
def semantic_memory():
    from concepts.memory import Memory
    return Memory('full')


def abstain(reason):
    return dict(answer=None,status='unknown',source='rulelab',reason=reason)


def selection(request,index,**result):
    return dict(result,index=index,answer=('('+chr(65+index)+')'
                if request.mode=='text' else request.choices[index]))


def present(request,value,**result):
    if request.choices:
        return choose(request,value,**result)
    return dict(result,answer=str(value))


def calculate(world,bound):
    from rulelab.language.derivation import Calculation
    program, = bound.programs
    if type(program) is not Calculation:
        raise ValueError('Expected a typed calculation.')
    value,proof = program.execute(world)
    info = dict(source='logic',operator=bound.operation,derivation=proof)
    if value is None:
        return dict(info,answer=None,status='unknown',reason='Missing or ambiguous reference.')
    if program.presentation=='unique':
        if (type(value) is not list or len(value)!=len(bound.request.choices)
                or not all(type(v) is bool for v in value) or value.count(True)!=1):
            return dict(info,answer=None,status='unknown',reason='No unique supported option.')
        return selection(bound.request,value.index(True),**info)
    if program.presentation=='yesno' and type(value) is bool:
        value = 'Yes' if value else 'No'
    elif program.presentation.startswith('date:') and type(value) is int:
        from datetime import date
        pattern = {'mm/dd/yyyy':'%m/%d/%Y','dd/mm/yyyy':'%d/%m/%Y','yyyy-mm-dd':'%Y-%m-%d'}
        value = date.fromordinal(value).strftime(pattern[program.presentation[5:]])
    elif program.presentation!='text':
        raise ValueError('Unknown presentation.')
    if type(value) is float:
        value = f'{value:.12g}'
    return present(bound.request,value,**info)


def execute(world,bound):
    """Closed execution boundary. No solver receives authority to supply a final answer."""
    from rulelab.language.events import Narrative
    if type(bound) is not Bound:
        raise ValueError('Expected a bound language query.')
    r = bound.request
    if bound.route=='pair':
        from rulelab.language.comparison import compare
        right, = r.choices
        try:
            result = compare(world,r.stem,right,semantic_memory(),r.mode)
        except FileNotFoundError as exc:
            raise ValueError('Install the semantic tables to compare text pairs.') from exc
    elif bound.route=='records':
        from rulelab.language.records import decide
        result = decide(world,bound)
    elif bound.route=='world':
        result = world.respond(None,question=r.stem,options=r.choices)
        if result['answer'] is not None:
            if not result.get('steps') or not result.get('evidence'):
                return abstain('No grounded world steps.')
            result['derivation'] = dict(kind='spatial',query=r.stem)
    elif bound.route in ('flow','events'):
        try:
            if bound.route=='flow':
                result = calculate(world,bound)
            else:
                story, = bound.programs
                if type(story) is not Narrative:
                    raise ValueError('Expected event frames.')
                result = story.execute(world)
                if r.choices:
                    result = choose(r,result.pop('answer'),**result)
        except (ValueError,KeyError,IndexError,ArithmeticError,RecursionError):
            return abstain('No supported result for the bound operations.')
    elif bound.route=='claims':
        from rulelab.language.claims import execute as fill
        question, = bound.programs
        result = fill(r,question)
    elif bound.route in ('unknown','incomplete'):
        return abstain(bound.reason or 'No grounded interpretation.')
    else:
        raise ValueError('Unknown language interpretation.')
    if result['answer'] is not None and bound.route not in ('pair','claims'):
        facts = result.get('evidence')
        if unread := world.unread_about(r.text,result['answer'],
                                        *(facts.values() if isinstance(facts,dict) else ())):
            return dict(abstain('An unread fact may change this answer.'),unread=list(unread))
    if bound.reports or (bound.route=='records' and bound.reason and world.reports):
        result['perspective'] = dict(selected=list(bound.reports),
                                     reports=[r.describe() for r in world.reports])
    if r.grammar:
        result = dict(result,grammar=r.grammar)
    return result


def choose(request,value,source,**evidence):
    """Bind a computed answer to one choice, without letting the options alter the computation."""
    from logic import NUM, normalize
    raw = str(value)
    forms = {normalize(raw)}
    if type(value)==int and 0<=value<len(NUM):
        forms.add(NUM[value])
    matches = [i for i,v in enumerate(request.choices) if normalize(v) in forms]
    result = dict(evidence,source=source,value=value)
    if len(matches)!=1:
        return dict(result,answer=None,status='unknown',reason='No unique choice matches the computed answer.')
    i, = matches
    return selection(request,i,**result)


def verify(world,request,result):
    """Rebuild from the staged input, never from supplied answer fields or proof tags."""
    from copy import copy
    import json
    if result['answer'] is None:
        if 'index' in result:
            raise ValueError('An abstention cannot select an option.')
        if 'observed_union' not in result:
            return
    scratch = copy(world)
    scratch.tables = world.tables.copy()
    reading = bind(scratch,request)
    expected_kind = {'flow':'flow','pair':'flow','world':'spatial','records':'records',
                     'events':'events','claims':'claims'}.get(reading.route)
    if not expected_kind or result.get('derivation',{}).get('kind')!=expected_kind:
        raise ValueError('Missing language derivation.')
    replay = execute(scratch,reading)
    # Compare the wire types as well as the values (False, 0 and 0.0 differ).
    def canonical(data):
        return json.dumps(data,sort_keys=True,allow_nan=False)
    if canonical(replay)!=canonical(result):
        raise ValueError('Language derivation does not replay.')


def counterfactual(world,story,question,remove):
    from copy import copy
    if (not isinstance(story,list) or not all(isinstance(s,str) for s in story)
            or not isinstance(question,str) or not isinstance(remove,list)
            or any(type(i) is not int or not 1<=i<=len(story) for i in remove)):
        raise ValueError('Supply statements, a question and one-based removal indices.')
    def run(excluded):
        text = '\n'.join([s for i,s in enumerate(story,1) if i not in excluded]+[question])
        state = copy(world)
        state.tables = world.tables.copy()
        request = read(text,'understand')
        result = execute(state,bind(state,request))
        verify(world,request,result)
        return result
    a,b = run([]),run(remove)
    return dict(original=a,changed=b,different=a['answer']!=b['answer'])
