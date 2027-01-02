"""Lower a controlled fragment of unary predication to a finite Flow model check."""
import re

from rulelab.composition import item, literal
from rulelab.language.derivation import Inputs, every, some, op


def clauses(text):
    quoted = re.findall(r'["“]([^"”]+)["”]',text)
    if quoted:
        body, = quoted
    else:
        body = re.sub(r'\s*is (?:this|the) argument .*valid or invalid\?\s*$','',text)
    # A colon can introduce the premises or follow a conclusion marker.
    body = re.sub(r'\b(?:we may conclude|from this follows|conclusion):\s*','',body)
    if ':' in body:
        intro,body = body.split(':',1)
        if not re.search(r'\b(?:argument|premises|reasoning)\b',intro):
            raise ValueError('Unexpected argument introduction.')
    body = re.sub(r'\b([a-z])\. ',r'\1 ',body)
    parts = re.split(r'\.\s+|\.(?=finally,)|;\s*',body.strip(' .'))
    if not 2<=len(parts)<=12:
        raise ValueError('Expected premises and a conclusion.')
    for part in parts:
        part = re.sub(r'^(?:(?:to begin with|to start with|first of all|first|second|third|'
                      r'finally|now|moreover|therefore|thus|hence|so|necessarily|in consequence),\s*)+','',part)
        part = re.sub(r'^(?:it follows|we may conclude|all this entails) that ','',part)
        yield part.strip().removesuffix(', too')


def entailment(text):
    """Universal unary rules plus facts about at most one individual.

    Each possible membership vector is a possible type of that individual.
    A universal conclusion with ground facts needs a separate witness domain.
    """
    inputs = Inputs()
    masks = {}
    subject = None
    # Use the same numeric item type as the eventual range of valuations.
    row = item(op('range',literal(0),literal(1)))

    def property_test(value):
        value = value.removeprefix('however ').strip()
        if value.startswith('neither '):
            left,right = value[8:].split(' nor ')
            return op('not',some(property_test(left),property_test(right)))
        for link,combine in [(' or ',some),(' and ',every)]:
            if link in value:
                return combine(*(property_test(part) for part in value.split(link)))
        if value.startswith('not '):
            return op('not',property_test(value[4:]))
        key = re.sub(r'^(?:a|an|the) ','',value)
        if (not re.fullmatch(r'[\w-]+(?: [\w-]+){0,15}',key)
                or re.search(r'\b(?:is|are|every|some|no|not|if|only|neither|nor|unless|all)\b',key)):
            raise ValueError('Unsupported predicate.')
        if key not in masks:
            if len(masks)>=9:
                raise ValueError('Too many independent properties.')
            masks[key] = inputs.observe(key,2**len(masks))
        return op('==',op('%',op('//',row,masks[key]),literal(2)),literal(1))

    def implies(a,b):
        return some(op('not',a),b)

    def statement(clause):
        nonlocal subject
        clause = clause.replace(' or, otherwise, ',' or ')
        if clause.startswith('it is not the case that '):
            value,universal = statement(clause.removeprefix('it is not the case that '))
            if universal:
                raise ValueError('Negated quantifier requires a witness.')
            return op('not',value),False
        m = re.fullmatch(r'((?:not )?being .+) is (necessary|sufficient) for ((?:not )?being .+)',clause)
        if m:
            a,b = (property_test(v.replace('being ','',1)) for v in (m[1],m[3]))
            return (implies(b,a) if m[2]=='necessary' else implies(a,b)),True
        m = re.fullmatch(r'(every|no|(?:whoever|whatever|everyone who|anyone who) is) (.+?) is (.+)',clause)
        if m:
            left,right = m[2],property_test(m[3])
            if m[1]=='no':
                left = left.replace(' and no ',' or ')
                right = op('not',right)
            return implies(property_test(left),right),True
        name,predicate = clause.split(' is ')
        if (not re.fullmatch(r'[\w-]+(?: [\w-]+){0,3}',name) or subject not in (None,name)
                or re.search(r'\b(?:all|some|each|no|every|nothing|nobody|any|there|or|and)\b',name)):
            raise ValueError('Expected one named subject.')
        subject = name
        return property_test(predicate),False

    formulas = [statement(c) for c in clauses(text)]
    conclusion,universal = formulas.pop()
    if universal and subject:
        raise ValueError('Mixed witness domains.')
    domain = op('range',literal(0),literal(2**len(masks)))
    premises = every(*(v for v,_ in formulas))
    holds = op('all',op('map',domain,implies(premises,conclusion)))
    return inputs.finish(op('if',holds,literal('valid'),literal('invalid')))
