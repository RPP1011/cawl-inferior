"""Represent a counted inventory as observations and a sum over the retained groups."""
import re

from logic import COLORS, num, nums
from world_data import Table
from world_program import Plan


def groups(description):
    for phrase in re.split(r',\s*(?:and\s+)?|\s+and\s+',description):
        words = phrase.strip().split()
        if not words:
            continue
        for i,word in enumerate(words):
            if word in COLORS and i and i+1<len(words):
                yield num(words[i-1]),word,' '.join(words[i+1:])
                break


def singular(word):
    if word.endswith('ies'):
        return word[:-3]+'y'
    if word.endswith(('ses','xes','zes','ches','shes')):
        return word[:-2]
    return word[:-1] if word.endswith('s') and not word.endswith(('ss','us','is')) else word


def inventory(text,source):
    before,sep,question = text.lower().partition('.')
    if not sep or 'how many' not in question or not any(c in before.split() for c in COLORS):
        return
    if 'left of' in question or 'right of' in question:
        return  # relative position is a separate operation
    if not re.search(r'\b(?:there (?:is|are)|i (?:see|have))\b',before):
        return
    rows = observations(before)
    if not rows:
        return
    changes,_,goal = question.partition('how many')
    filters = []
    def attributes(phrase,op):
        words = phrase.split()
        if words and words[0] in COLORS:
            filters.append(('color',op,words.pop(0)))
        if words and words[0] not in ('objects','things','items'):
            name = singular(' '.join(words))
            if not any(row['item']==name for row in rows):
                raise ValueError('Unresolved object type.')
            filters.append(('item',op,name))
    if changes.strip():
        change = re.fullmatch(r'\s*(?:if i |after i )?(?:remove|discard|exclude) (?:all )?(?:the )?(.+?)(?: from [\w ]+)?[, ]*',changes)
        if not change:
            raise ValueError('Unresolved inventory change.')
        attributes(change[1],'!=')
        if len(filters)!=1:
            raise ValueError('Expected one exclusion.')
    query = goal.strip(' ?')
    if not query or re.search(r'\b(?:and|or|except|unless|if|not|without|above|below|than)\b',query):
        raise ValueError('Unresolved inventory qualifier.')
    target = re.split(r'\s+(?:are|remain|do|will)\b',query)[0]
    attributes(target,'=')
    return Table.observe(source,rows,'inventory'),Plan(source,tuple(filters),'sum','qty')


def observations(before):
    start = re.split(r'\b(?:there (?:is|are)|(?:i|you) (?:see|have))\b|:',before)[-1].strip()
    items = list(groups(start))
    if not items:
        return
    rows = [dict(qty=q,color=c,item=singular(w)) for q,c,w in items]
    # Do not silently omit an unparsed group.
    parts = re.split(r',\s*(?:and\s+)?|\s+and\s+',start.strip())
    if len(parts)!=len(rows) or any(not p.strip() or not (
            p.split()[0].isdigit() or p.split()[0] in nums) for p in parts):
        raise ValueError('Incomplete inventory.')
    return rows


def relative(text):
    """Select by identity or position in an ordered inventory of single items."""
    from rulelab.composition import literal, item
    from rulelab.language.derivation import Inputs, op, every
    from rulelab.language.expressions import lookup

    before,sep,question = text.partition('.')
    if not sep or not set(before.split()).intersection(COLORS):
        return
    query = question.strip(' ?')
    count = re.fullmatch(r'how many (?:(non-)?(\w+) )?(?:things|objects|items) '
                         r'(?:do you see |are (?:there )?)?(?:to the )?(left|right) of (?:the )?(.+)',query)
    attribute = re.fullmatch(r'what (?:is the colou?r of|colou?r is) (?:the )?(.+)',query)
    compare = re.fullmatch(r'is (?:the )?(.+) (\w+)',query)
    if not (count or attribute or compare):
        return
    rows = observations(before)
    if not rows or any(r['qty']!=1 for r in rows):
        raise ValueError('Expected individual objects.')
    inputs = Inputs()
    colors = inputs.observe('color',[r['color'] for r in rows])
    target = count[4] if count else (attribute or compare)[1]
    far = re.fullmatch(r'(?:object|thing|item) (?:furthest|farthest) from (?:the )?(.+)',target)
    if far:
        target = far[1]
    named = re.fullmatch(r'(\w+) (?:object|thing|item)',target)
    column = colors if named else inputs.observe('item',[r['item'] for r in rows])
    key = inputs.observe('reference',named[1] if named else singular(target))
    unique = op('==',op('count',column,key),literal(1))
    index = op('index',column,key)
    if count:
        positions = op('range',literal(0),op('size',colors))
        i = item(positions)
        tests = [op('<' if count[3]=='left' else '>',i,index)]
        if count[2]:
            color = op('==',lookup(colors,i),inputs.observe('color qualifier',count[2]))
            tests.append(op('not',color) if count[1] else color)
        value = op('size',op('filter',positions,every(*tests)))
    else:
        if far:
            end = op('-',op('size',colors),literal(1))
            other = op('-',end,index)
            unique = every(unique,op('not',op('==',index,other)))
            index = op('if',op('<',index,other),end,literal(0))
        value = lookup(colors,index)
        if compare:
            value = op('==',value,inputs.observe('color qualifier',compare[2]))
    from rulelab.flow.expression import Expr
    guarded = op('if',unique,value,Expr('missing'))
    return inputs.finish(guarded,'yesno' if compare else 'text')
