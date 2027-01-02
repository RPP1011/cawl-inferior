"""Lower recognized input syntax to existing Flow expressions. No answer functions."""
import ast
import re

from rulelab.composition import literal
from rulelab.language.derivation import Inputs, op, every, some

BINARY = {ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/',ast.FloorDiv:'//',
          ast.Mod:'%',ast.Pow:'**'}


def arithmetic(text):
    expr = re.sub(r'^(?:what is |calculate |compute |solve |计算|请计算|求值|多少是)','',
                  text,flags=re.I).strip(' =?？。').removesuffix(' is').strip()
    if not (re.fullmatch(r'[\d., +\-*/×÷−%^()]+',expr) and re.search(r'\d',expr)
            or re.fullmatch(r'(?:True|False|and|or|not|\s|[()])+',expr)):
        return
    if len(expr)>600 or (',' in expr and re.search(r'(?<!\d),|,(?!\d{3}\b)',expr)):
        raise ValueError('Invalid arithmetic input.')
    inputs = Inputs()
    def lower(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,bool,float):
            return inputs.observe('operand',n.value)
        if isinstance(n,ast.BoolOp):
            return (every if isinstance(n.op,ast.And) else some)(*(lower(x) for x in n.values))
        if isinstance(n,ast.UnaryOp):
            x = lower(n.operand)
            if isinstance(n.op,ast.UAdd):
                return op('+',literal(0),x)
            return op({ast.USub:'negate',ast.Not:'not'}[type(n.op)],x)
        if isinstance(n,ast.BinOp):
            return op(BINARY[type(n.op)],lower(n.left),lower(n.right))
        raise ValueError('Unsupported expression.')
    source = expr.replace(',','').replace('^','**').replace('×','*').replace('÷','/').replace('−','-')
    root = lower(ast.parse(source,mode='eval').body)
    return inputs.finish(root)


def lookup(column,index):
    return op('first',op('after',column,index))


def movement(text):
    inputs = Inputs()
    angle = {'right':1,'left':-1,'around':2,'backward':2,'forward':0,'':0}
    horizontal = inputs.observe('horizontal unit',[0,1,0,-1])
    vertical = inputs.observe('vertical unit',[1,0,-1,0])
    heading = literal(0)
    x,y = [],[]
    steps = re.findall(r'\b(turn)\s+(left|right|around)|\b(?:take|walk|move|go)\s+(\d+)\s+steps?'
                       r'(?:\s+(forward|backward|left|right))?',text)
    if not 1<=len(steps)<=48 or len(steps)!=len(re.findall(r'\b(?:turn|take|walk|move|go)\b',text)):
        raise ValueError('Incomplete motion.')
    for _,turn,n,d in steps:
        delta = inputs.observe(turn or d or 'forward',angle[turn or d])
        direction = op('%',op('+',heading,delta),literal(4))
        if turn:
            heading = direction
        else:
            count = inputs.observe('steps',int(n))
            x.append(op('*',count,lookup(horizontal,direction)))
            y.append(op('*',count,lookup(vertical,direction)))
    def zero(terms):
        return op('==',op('sum',op('stack',*terms)),literal(0))
    return inputs.finish(every(zero(x),zero(y)),'yesno')


def testimony(text):
    inputs = Inputs()
    known = {}
    for speaker,subject,statement in re.findall(r'(?:(\w+) says )?(\w+) (lies|tells the truth)',text):
        claim = inputs.observe((speaker+' about ' if speaker else '')+subject,statement!='lies')
        name = speaker or subject
        if name in known:
            raise ValueError('Repeated assertion.')
        known[name] = op('==',claim,known[subject]) if speaker else claim
    target = re.search(r'Does (\w+) tell the truth',text)
    if not target:
        raise ValueError('Missing target.')
    return inputs.finish(known[target[1]],'yesno')


def order_words(text):
    inputs = Inputs()
    words = inputs.observe('words',text.rsplit(':',1)[1].replace(',',' ').split())
    from rulelab.composition import item
    sorted_words = op('by ascending',words,op('casefold',item(words)))
    return inputs.finish(op('join_by',sorted_words,literal(' ')))


def intervals(text,options):
    inputs = Inputs()
    def time(s):
        return inputs.observe(s,int(s[:-2])%12+12*(s.endswith('pm')))
    def spans(s):
        return [(time(a),time(b)) for a,b in re.findall(r'(\d+[ap]m) to (\d+[ap]m)',s)]
    begin = time(re.search(r'woke up at (\d+[ap]m)',text)[1])
    end = time(re.search(r'closed after (\d+[ap]m)',text)[1])
    busy = spans(text)
    valid = []
    for option in options:
        (a,b), = spans(option.lower())
        valid.append(every(op('<',a,b),op('>=',a,begin),op('<=',b,end),
                           *(some(op('>=',a,d),op('<=',b,c)) for c,d in busy)))
    return inputs.finish(op('flags',*valid),'unique')


def compile_request(request):
    text = request.stem
    t = text.lower()
    if '<path' in text and re.search(r'\b(?:shape|figure|draws|depicts|polygon)\b',t):
        from rulelab.language.paths import identify
        return 'boundary',identify(text)
    if request.choices and (m:=re.search(
            r'\b(movie|film|book|album|song|novel) similar to (.+?)[:?]?$',text,re.I)):
        from rulelab.language.features import similarity
        return 'shared features',similarity(m[1].lower(),m[2],request.choices)
    if 'plausible' in t and (m:=re.search('["“]([^"”]+)["”]',text)):
        from rulelab.language.features import compatibility
        return 'domain compatibility',compatibility(m[1])
    if request.choices and (m:=re.search(
            r'\bsource:\s*(.+?)\s+(?:translation|revision|target):\s*(.+)',text,re.I|re.S)):
        from rulelab.language.contrasts import alignment
        return 'alignment',alignment(m[1],m[2],request.choices)
    if request.choices and re.search(r'\b(?:wordplay|pun|humorous edit|lexical edit)\b',t):
        from rulelab.language.contrasts import lexical_edit
        phrase, = re.findall(r"""['"“](.+)['"”]\s*[?.!]*$""",text)
        return 'lexical contrast',lexical_edit(phrase,request.choices)
    if request.choices and 'pronoun' in t and 'sentence:' in t:
        from rulelab.language.references import references
        return 'reference',references(t.rsplit('sentence:',1)[1],request.choices)
    if 'valid or invalid' in t and 'argument' in t:
        from rulelab.language.implication import entailment
        return 'entailment',entailment(t)
    if ' the date ' in t:
        from rulelab.language.calendar_dates import relative_day
        return 'relative day',relative_day(t)
    if delimiters:=delimiter_reading(t):
        return 'paired symbols',delimiters
    if calc:=arithmetic(text):
        return 'arithmetic',calc
    if 'alphabetical' in t and ':' in text:
        return 'ordering',order_words(text)
    if 'return to' in t and 'step' in t:
        return 'displacement',movement(t)
    if 'tells the truth' in t or ' lies.' in t:
        return 'assertions',testimony(text)
    if 'closed after' in t and 'woke up' in t and request.choices:
        return 'availability',intervals(t,request.choices)
    from rulelab.language.ordering import arrangement, exchanges, modifiers
    if request.choices and re.search(r'\b(?:adjective|modifier) (?:order|sequence)\b',t):
        return 'precedence',modifiers(request.choices)
    if re.search(r'\b(?:swap|trade|switch|exchange)\b',t) and ':' in text:
        return 'assignment',exchanges(text)
    if 'arranged' in t and 'fixed order' in t and ':' in text and request.choices:
        return 'constraints',arrangement(text,request.choices)


def delimiter_reading(text):
    """Use a rolling record of position, pending closures and prefix validity."""
    from rulelab.composition import bind_value
    from rulelab.flow.expression import Expr
    m = re.fullmatch(r'([^()\[\]{}<>]+?)([()\[\]{}<>\s]+)\??',text)
    if not m:
        return
    instruction,sequence = m.groups()
    check = bool(re.search(r'\b(?:is|are)\b.*\b(?:balanced|valid|properly closed)\b',instruction))
    if not check and not re.search(r'\b(?:complete|close|finish|balance)\b',instruction):
        return
    if not re.search(r'\b(?:brackets?|parenthes[ie]s|delimiters?|braces?|sequence)\b',instruction):
        return
    inputs = Inputs()
    symbols = inputs.observe('symbols',''.join(sequence.split()))
    opening = inputs.observe('openers','([{<')
    closing = inputs.observe('closers',')]}>')
    zero,one = literal(0),literal(1)
    seed = op('stack',op('record',zero,literal(''),Expr('boolean',value=True)))
    previous = op('first',Expr('item',declared=seed.type))
    index,pending,valid = (op(k,previous) for k in ('first','second','last'))
    token = lookup(symbols,index)
    push = op('contains',opening,token)
    expected = lookup(closing,op('index',opening,token))
    remaining = op('if',push,op('concat',expected,pending),op('after',pending,one))
    matched = some(push,op('==',token,op('before',pending,one)))
    step = op('record',op('+',index,one),remaining,every(valid,matched))
    states = op('roll',seed,op('+',op('size',symbols),one),step)
    def result(final):
        valid,pending = op('last',final),op('second',final)
        if check:
            return every(valid,op('==',op('size',pending),zero))
        joiner = literal(' ' if ' ' in sequence.strip() else '')
        return op('if',valid,op('join_by',pending,joiner),Expr('missing'))
    return inputs.finish(bind_value(op('last',states),result),'yesno' if check else 'text')
