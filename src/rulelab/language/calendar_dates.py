"""Represent relative days as differences from an explicitly dated event."""
import calendar
from datetime import date
import re

from logic import num, ORDER
from rulelab.language.derivation import Inputs, op


OFFSETS = {'yesterday':-1,'today':0,'tomorrow':1,'the day before yesterday':-2,
           'the day after tomorrow':2}
MONTH = {name.lower():k for names in (calendar.month_name,calendar.month_abbr)
         for k,name in enumerate(names) if k}


def calendar_day(text,day_first):
    if m:=re.fullmatch(r'(\d{4})-(\d\d)-(\d\d)',text):
        return date(*map(int,m.groups()))
    if m:=re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})',text):
        a,b,y = map(int,m.groups())
        return date(y,b,a) if day_first else date(y,a,b)
    if m:=re.fullmatch(r'([a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})',text):
        return date(int(m[3]),MONTH[m[1]],int(m[2]))
    if m:=re.fullmatch(r'the (\w+) day of the (\w+) month of (\d{4})',text):
        return date(int(m[3]),ORDER.index(m[2])+1,ORDER.index(m[1])+1)
    raise ValueError('Expected one explicit calendar date.')


def delta(inputs,phrase):
    if phrase in OFFSETS:
        return inputs.observe(phrase,OFFSETS[phrase])
    m = re.fullmatch(r'(\w+) (day|week)s? (ago|before|after|from now|from today|later)(?: today)?',phrase)
    if not m:
        raise ValueError('Unknown calendar offset.')
    amount = inputs.observe('quantity',num(m[1]))
    unit = inputs.observe(m[2],7 if m[2]=='week' else 1)
    direction = inputs.observe(m[3],-1 if m[3] in ('ago','before') else 1)
    return op('*',op('*',amount,unit),direction)


def relative_day(text):
    context,question = re.split(r'\b(?:what|which) (?:is|was|will be) the date\b',text)
    q = question.strip(' .?')
    fmt = re.search(' in (mm/dd/yyyy|dd/mm/yyyy|yyyy-mm-dd)$',q)
    if fmt:
        q = q[:fmt.start()]
    day_first = bool(re.search(r'\b(?:day before (?:the )?month|day first|dd/mm/yyyy|uk format)\b',context))
    # Anchor the assertion. A second date or reported opinion cannot silently
    # supply a preferred answer.
    clauses = re.split(r'\.\s+',context.strip(' .'))
    markers = '|'.join(OFFSETS)
    found = []
    for clause in clauses:
        clause = re.sub(r'^(?:therefore|so|thus),? ','',clause).removesuffix(' to them')
        m = re.fullmatch(f'({markers}) (?:is|was|will be) (.+)',clause)
        n = re.fullmatch(f'it (?:is|was|will be) (.+) ({markers})',clause)
        if m:
            found.append(m.groups())
        elif n:
            found.append((n[2],n[1]))
        elif re.search(r'\d{4}|\b(?:today|tomorrow|yesterday)\b',clause):
            raise ValueError('Conflicting or unsupported date reference.')
    (relative,absolute), = found
    inputs = Inputs()
    ordinal = inputs.observe(absolute,calendar_day(absolute,day_first).toordinal())
    anchor = op('-',ordinal,delta(inputs,relative))
    return inputs.finish(op('+',anchor,delta(inputs,q)),'date:'+(fmt[1] if fmt else 'mm/dd/yyyy'))
