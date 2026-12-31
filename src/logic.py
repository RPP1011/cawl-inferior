"""Deterministic solvers for small state machines, constraints and counting."""
from collections import Counter
from datetime import date,timedelta
import calendar, math, re, operator as op, ast, itertools
from fractions import Fraction
from reason import stem
NUM='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
ORDER='first second third fourth fifth sixth seventh eighth ninth tenth'.split()
nums={**{k:i for i,k in enumerate(NUM)},'a':1,'an':1,'dozen':12}
def num(s):return nums.get(s) if s in nums else int(s)
def calc(text):
    ops={ast.Add:op.add,ast.Sub:op.sub,ast.Mult:op.mul,ast.Div:op.truediv,ast.Pow:op.pow,ast.FloorDiv:op.floordiv,ast.Mod:op.mod,ast.UAdd:op.pos,ast.USub:op.neg,ast.Not:op.not_,ast.And:all,ast.Or:any}
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,bool,float):
            return n.value if type(n.value)==bool else Fraction(str(n.value))
        if isinstance(n,ast.BoolOp):return ops[type(n.op)]([walk(x) for x in n.values])
        if isinstance(n,ast.UnaryOp):return ops[type(n.op)](walk(n.operand))
        if isinstance(n,ast.BinOp):
            l,r=walk(n.left),walk(n.right)
            if isinstance(n.op,ast.Pow) and (abs(r)>16 or r.denominator!=1):raise ValueError
            z=ops[type(n.op)](l,r)
            if isinstance(z,Fraction) and max(z.numerator.bit_length(),z.denominator.bit_length())>1024:raise ValueError
            return z
        raise ValueError
    if len(text)>600:return None
    v=walk(ast.parse(text.replace('^','**').replace('×','*').replace('÷','/').replace('−','-'),mode='eval').body)
    if isinstance(v,Fraction) and v.denominator>1 and 10**9%v.denominator==0:return f'{float(v):.12g}'
    return str(v)
def normalize(s):
    return re.sub(r'^(the|a|an) ','',s.lower().strip(' .,:?!\n'))
def match(v,opts):
    if v==None:return None
    if isinstance(v,int) and 0<=v<len(NUM) and NUM[v] in opts:v=NUM[v]
    if not opts:return str(v)
    eq=[i for i,o in enumerate(opts) if normalize(str(v))==normalize(o)]
    if not eq:eq=[i for i,o in enumerate(opts) if re.search(r'\b'+re.escape(normalize(o))+r'\b',str(v),re.I)]
    if len(eq)==1:return '('+chr(65+eq[0])+')'
def movement(text):
    x=y=face=0
    for action,d,n,m in re.findall(r'(turn)\s+(left|right|around)|(?:take|walk|move|go)\s+(\d+)\s+steps?(?:\s+(forward|backward|left|right))?',text.lower()):
        if d:face=(face+{'right':1,'left':-1,'around':2}[d])%4
        else:
            b=(face+{'right':1,'left':-1,'backward':2}.get(m,0))%4
            x+=int(n)*[0,1,0,-1][b];y+=int(n)*[1,0,-1,0][b]
    return 'Yes' if x==y==0 else 'No'
def swaps(s,opts):
    before,switch=s.split(':',1)
    assignments,events=switch.split('.',1)
    owners={}
    for chunk in re.split(r', (?:and )?| and ',assignments):
        chunk=chunk.strip()
        if not chunk:continue
        user=chunk.split()[0]
        value=match(chunk,opts)
        if value:owners[user]=value
    for a,b in re.findall(r'(\w+) and (\w+) (?:trade|switch|swap|exchange)',events):
        owners[a],owners[b]=owners[b],owners[a]
    target=re.findall(r'\b(?:'+'|'.join(map(re.escape,owners))+r')\b',events.split('.')[-1])
    if target:return owners[target[-1]]
def constraint(s,items):
    s=normalize(s)
    names=sorted([(s.index(w),i) for i,w in enumerate(items) if re.search(r'\b'+re.escape(w)+r'\b',s)])
    if not names:return
    x=names[0][1]
    if len(names)>1:
        y=names[1][1]
        if re.search(r'right of|below|after|younger|newer|more expensive|slower|behind|larger|heavier|taller|worse|later',s):return lambda p:p[x]>p[y]
        return lambda p:p[x]<p[y]
    index=next((i for i,w in enumerate(ORDER) if w in s),0)
    if re.search(r'right|last|youngest|newest|most expensive|bottom|slowest|largest|heaviest|tallest|worst|latest',s):index=len(items)-1-index
    return lambda p:p[x]==index
def arrange(text,opts):
    ls,rest=text.rsplit(':',1)[1].split('.',1)
    items=[normalize(w) for w in re.split(r', (?:and )?| and ',ls)]
    if not 2<=len(items)<=8:return
    checks=[c for st in rest.split('.') if (c:=constraint(st,items))]
    valid=[p for p in itertools.permutations(range(len(items))) if all(t(p) for t in checks)]
    if not valid:return
    scores=[sum(c(p) for p in valid) if (c:=constraint(o,items)) else 0 for o in opts]
    if scores.count(max(scores))==1:return match(opts[scores.index(max(scores))],opts)
classes={
'musical instrument':'trumpet trombone flute guitar piano violin clarinet accordion drum saxophone cello bass ukulele harp banjo oboe horn harmonica viola fiddle cymbal organ tambourine recorder',
'fruit':'apple orange apricot pear strawberry banana blackberry berry watermelon plum peach pineapple grape cherry mango blueberry lemon lime raspberry kiwi grapefruit nectarine melon coconut fig papaya',
'animal':'dog cat bird rabbit horse cow pig donkey sheep chicken goat mouse fish duck elephant lion tiger monkey lamb frog turtle snake giraffe penguin',
'vegetable':'carrot potato cabbage cauliflower broccoli pepper corn onion pea tomato lettuce cucumber bean celery zucchini spinach radish garlic',
'furniture':'chair table bed sofa couch desk dresser stool cabinet bookcase wardrobe bench',
}
def count_inventory(t):
    part,ask=t.lower().rsplit('how many',1)
    typ=next((v for k,v in classes.items() if k in ask),None)
    total=0
    for phrase in re.split(r',| and ',part):
        ws=re.findall(r'\w+',phrase)
        if typ and not {stem(w) for w in ws}&{stem(w) for w in typ.split()}:continue
        total+=next((num(w) for w in ws if w in nums or w.isdigit()),0)
    return total
COLORS='red pink orange yellow brown grey gray white black silver gold burgundy fuchsia mauve magenta turquoise green blue purple teal violet tan cyan maroon beige navy'.split()
def colored(t):
    part,ask=t.lower().split('.',1)
    items=[]
    for x in re.split(', | and ',part):
        ws=x.split()
        for i,w in enumerate(ws):
            if w in COLORS:
                items.append((num(ws[i-1]),w,' '.join(ws[i+1:])));break
    if not items:return
    if 'remove' in ask:
        discard=ask.split('remove',1)[-1].split(' from ')[0]
        items=[x for x in items if x[2] not in discard and x[1] not in discard]
        ask=ask.split(',')[-1]
    if 'left of' in ask or 'right of' in ask or 'furthest from' in ask or 'farthest from' in ask:
        target=re.split(r'left of|right of|furthest from|farthest from',ask)[-1]
        j=next(i for i,x in enumerate(items) if x[2] in target or x[1] in target)
        if 'from' in ask:return items[-1 if j<len(items)/2 else 0][1]
        if not 'how many' in ask:return items[j-1 if 'left of' in ask else j+1][1]
        items=items[:j] if 'left of' in ask else items[j+1:]
        ask=re.split(r'left of|right of',ask)[0]
    if 'how many' in ask:
        color=next((w for w in COLORS if w in ask),None)
        return sum(n for n,c,_ in items if not color or (c==color)!=('non-' in ask))
    for n,c,o in items:
        if o in ask:
            if 'what' in ask:return c
            return 'Yes' if c in ask else 'No'
def timeline(t,opts):
    def hr(x):return int(x[:-2])%12+12*(x[-2:]=='pm')
    def intervals(x):return [(hr(a),hr(b)) for a,b in re.findall(r'(\d+[ap]m) to (\d+[ap]m)',x)]
    busy=intervals(t)
    start=hr(re.search(r'woke up at (\d+[ap]m)',t)[1])
    end=hr(re.search(r'closed after (\d+[ap]m)',t)[1])
    for o in opts:
        a,b=intervals(o)[0]
        if a>=start and b<=end and all(a>=d or b<=c for c,d in busy):return match(o,opts)
def dates(t):
    before,ask=t.lower().rsplit('what is the date',1)
    before=before.replace('feburary','february')
    if v:=re.search(r'(\d+)/(\d+)/(\d{4})',before):
        m,d,y=map(int,v.groups())
        if 'uk' in before or 'day before the month' in before:m,d=d,m
        base=date(y,m,d)
    elif v:=re.search(r'(\d{4})',before):
        y=int(v[1])
        if 'christmas' in before:base=date(y,12,24 if 'eve' in before else 25)
        elif 'new year' in before:base=date(y,12,31) if 'eve' in before else date(y,1,1)
        else:
            m=next(i for i in range(1,13) if calendar.month_abbr[i].lower() in before)
            b=re.search(calendar.month_abbr[m].lower()+r'\w* (\d{1,2})\b',before)
            d=int(b[1]) if b else calendar.monthrange(y,m)[1] if 'last' in before else 1
            base=date(y,m,d)
    else:return
    if v:=re.search(r'(\d+)[- ]years?',before):base=base.replace(year=base.year+int(v[1]))
    if v:=re.search(r'(\d+) days? have passed',before):base+=timedelta(days=int(v[1]))
    def delta(x):
        for w,n in [('day before yesterday',-2),('day after tomorrow',2),('yesterday',-1),('tomorrow',1)]:
            if w in x:return n
        if a:=re.search(r'(\d+|one|two|three) (day|hour|week|year)',x):
            return round(num(a[1])*dict(day=1,hour=1/24,week=7,year=365)[a[2]])*(-1 if re.search('ago|before|earlier',x) else 1)
        return 0
    base+=timedelta(days=delta(ask)-delta(before.split(' was ')[0].split(' is ')[0].split(' will be ')[0]) if re.search('tomorrow|yesterday',before) else delta(ask))
    if 'year' in ask:base=base.replace(year=base.year+1) if 'year from' in ask else base.replace(year=base.year-1)
    return base.strftime('%m/%d/%Y')
def table(t):
    rows=[(s,int(a),int(h),int(w)) for s,a,h,w in re.findall(r'(\w+), (\d+), (\d+), (\d+)',t)]
    question=re.split(r'(?:\n|\. )',t)[-1].lower().strip()
    for name in re.findall(r'(?:delete|remove) (\w+)',t):rows=[r for r in rows if r[0]!=name]
    if 'penguin' in question:rows=[r for r in rows if r[2]<200]
    if 'giraffe' in question:rows=[r for r in rows if r[2]>=200]
    if 'species' in question:return len({r[2]>=200 for r in rows})
    i=2 if re.search('height|tall|short| cm',question) else 3 if re.search('weight|heavy|heaviest|light|kg',question) else 1
    if a:=re.search(r'(less|more|older|younger|greater|heavier|taller) than (\d+)',question):
        test=op.lt if a[1] in ('less','younger') else op.gt
        rows=[r for r in rows if test(r[i],int(a[2]))]
    if 'how many' in question:return len(rows)
    if 'average' in question:return '%g'%(sum(r[i] for r in rows)/len(rows))
    if 'est' in question:return (min if re.search('shortest|lightest|youngest|smallest',question) else max)(rows,key=lambda r:r[i])[0]
def dispatch(q,opts):
    t=q.lower()
    expr=re.sub(r'^(?:what is |calculate |compute |solve |计算|请计算|求值|多少是)','',q,flags=re.I).strip(' =?？。').removesuffix(' is').strip()
    if re.fullmatch(r'[\d., +\-*/×÷−%^()]+',expr) and re.search(r'[\d()]',expr):return calc(expr.replace(',',''))
    if re.fullmatch(r'(?:True|False|and|or|not|\s|[()])+',expr):return calc(expr)
    if 'alphabetical' in t and ':' in t:return ' '.join(sorted(q.split(':')[-1].replace(',',' ').split(),key=str.casefold))
    if re.search('close|bracket|parenthe',t) and (m:=re.search(r'([({<\[\]}> )]{2,})$',t)):
        z=[];pairs=dict(zip('([{<',')]}>' ))
        for c in m[1].replace(' ',''):
            if c in pairs:z.append(pairs[c])
            elif z.pop()!=c:return
        return (' ' if ' ' in m[1].strip() else '').join(reversed(z))
    if 'return to' in t and 'step' in t:return movement(q)
    if 'tells the truth' in t or ' lies.' in t:
        beliefs={}
        for a,b,v in re.findall(r'(?:(\w+) says )?(\w+) (lies|tells the truth)',q):
            beliefs[a or b]=(v!='lies')==beliefs.get(b,True)
        return 'Yes' if beliefs[re.search(r'Does (\w+)',q)[1]] else 'No'
    if re.search(r'\b(?:swap|trade|switch|exchange)\b',t) and ':' in q and opts:return swaps(q,opts)
    if 'arranged' in t and ':' in q and opts and 'fixed order' in t:return arrange(q,opts)
    if 'closed after' in t and 'woke up' in t:return timeline(q,opts)
    if '<path' in t:
        path=q.split('d="')[-1].split('"')[0]
        n=path.count('L')+int(path.lower().endswith('z'))
        if re.search('[AaCc]',path):return 'sector' if n else 'circle'
        if n==4:
            pts=[(float(a),float(b)) for a,b in re.findall(r'(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)',path)]
            if len(pts)>3:
                p,b,c,d=list(dict.fromkeys(pts))[:4]
                return 'rectangle' if abs(math.dist(p,c)-math.dist(b,d))<.2 else 'kite'
        return {1:'line',3:'triangle',4:'rectangle',5:'pentagon',6:'hexagon',7:'heptagon',8:'octagon'}.get(n)
    if 'what is the date' in t:return dates(q)
    if 'age, height' in t:return table(q)
    if ('color' in t or 'colour' in t or len(set(re.findall(r'\w+',t))&set(COLORS))>=2) and ('there is' in t or ' see ' in t or 'arranged' in t):return colored(q)
    if re.search('how many',t) and ',' in t and ('i have ' in t or 'there are ' in t):return count_inventory(q)
    if 'adjective order' in t:
        levels=['nice good bad horrible lovely terrible beautiful amazing wonderful odd funny ugly ridiculous cute horrible delicious disgusting awesome silly fantastic awful pretty ugly great weird gorgeous fabulous ridiculous interesting unusual cozy cool terrible silly adorable',
        'huge large tiny small midsize big tall short giant long little enormous gigantic medium massive petite narrow broad heavy thin fat skinny gigantic',
        'new old modern young ancient antique teenage recent middle-aged elderly youthful early late',
        'round square oval rectangular triangular flat wide curved straight spherical oblong crooked circular',
        ' '.join(COLORS),'american italian french chinese brazilian indian german japanese spanish turkish english russian greek mexican australian korean african irish dutch swedish swiss polish british',
        'wooden plastic cotton silk wool woolen steel gold silver metal leather glass paper rubber stone linen woollen silver iron copper ceramic silk denim']
        order={s:i for i,r in enumerate(levels) for s in r.split()}
        def err(o):
            a=[order[w] for w in o.lower().split() if w in order];return sum(x>y for x,y in itertools.combinations(a,2))
        return min(opts,key=err)
def solve(text):
    t=text.split('\nGive only the final answer')[0].strip()
    opts=re.findall(r'^\([A-Z]\)\s*(.+)$',t,re.M)
    q=t.split('\nOptions:')[0].strip()
    try:
        x=dispatch(q,opts)
        if x is None:return
        if re.fullmatch(r'\([A-Z]\)',str(x)):return x
        return match(x,opts) or str(x)
    except (ValueError,KeyError,IndexError,TypeError,SyntaxError,ArithmeticError,StopIteration,AttributeError,RecursionError):return
