"""Choose a named primitive during interpretation. Failure is terminal."""
import re
import logic


def primitive(q,opts):
    t=q.lower()
    expr=re.sub(r'^(?:what is |calculate |compute |solve |计算|请计算|求值|多少是)','',q,flags=re.I).strip(' =?？。').removesuffix(' is').strip()
    if re.fullmatch(r'[\d., +\-*/×÷−%^()]+',expr) and re.search(r'[\d()]',expr):
        return 'calc',(expr.replace(',',''),)
    if re.fullmatch(r'(?:True|False|and|or|not|\s|[()])+',expr):
        return 'calc',(expr,)
    if 'alphabetical' in t and ':' in t:
        return 'alphabetical',(q,)
    if re.search('close|bracket|parenthe',t) and (m:=re.search(r'([({<\[\]}> )]{2,})$',t)):
        return 'close',(m[1],)
    if 'return to' in t and 'step' in t:
        return 'movement',(q,)
    if 'tells the truth' in t or ' lies.' in t:
        return 'beliefs',(q,)
    if re.search(r'\b(?:swap|trade|switch|exchange)\b',t) and ':' in q and opts:
        return 'swaps',(q,opts,)
    if 'arranged' in t and ':' in q and opts and 'fixed order' in t:
        return 'arrange',(q,opts,)
    if 'closed after' in t and 'woke up' in t:
        return 'timeline',(q,opts,)
    if '<path' in t:
        return 'geometry',(q,)
    if 'what is the date' in t:
        return 'dates',(q,)
    if ('color' in t or 'colour' in t or len(set(re.findall(r'\w+',t))&set(logic.COLORS))>=2) and ('there is' in t or ' see ' in t or 'arranged' in t):
        return 'colored',(q,)
    if re.search('how many',t) and ',' in t and ('i have ' in t or 'there are ' in t):
        return 'count_inventory',(q,)
    if 'adjective order' in t:
        return 'adjective_order',(opts,)


OPERATORS = {
    'calc':logic.calc,
    'alphabetical':logic.alphabetical,
    'close':logic.close,
    'beliefs':logic.beliefs,
    'movement':logic.movement,
    'swaps':logic.swaps,
    'arrange':logic.arrange,
    'timeline':logic.timeline,
    'geometry':logic.geometry,
    'dates':logic.dates,
    'colored':logic.colored,
    'count_inventory':logic.count_inventory,
    'adjective_order':logic.adjective_order,
}


def evaluate(plan):
    name,arguments = plan
    try:
        return OPERATORS[name](*arguments)
    except (ValueError,KeyError,IndexError,TypeError,SyntaxError,ArithmeticError,StopIteration,AttributeError,RecursionError):
        return None
