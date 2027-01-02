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
    items = list(groups(before))
    if not items:
        return
    rows = [dict(qty=q,color=c,item=singular(w)) for q,c,w in items]
    # Do not silently omit an unparsed group.
    start = re.split(r'\b(?:there (?:is|are)|i (?:see|have))\b',before)[-1]
    parts = re.split(r',\s*(?:and\s+)?|\s+and\s+',start.strip())
    if len(parts)!=len(rows) or any(not p.strip() or not (
            p.split()[0].isdigit() or p.split()[0] in nums) for p in parts):
        raise ValueError('Incomplete inventory.')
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
