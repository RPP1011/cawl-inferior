"""Ground explicit antecedent alternatives as competing participants."""
import re

from rulelab.composition import item, literal
from rulelab.language.derivation import Inputs, every, op
from rulelab.language.inventory import singular


def references(sentence,choices):
    """Two participants, possessive reference or an object of a shared subject."""
    sentence = sentence.lower().strip(' .')
    # Only bind participants mentioned independently in the source. Option
    # positions do not introduce entities or determine their grammatical role.
    match = re.fullmatch(r'the ([\w-]+) (.+?)\bthe ([\w-]+) (.+)',sentence)
    if not match:
        raise ValueError('Expected two explicit participants.')
    subject,link,other,tail = match.groups()
    if subject==other or 'the ' in link or re.search(r'\b(?:or|not|unless|except)\b',link+tail):
        raise ValueError('Unresolved participants.')
    entities = [subject,other]
    inputs = Inputs()
    names = inputs.observe('participants',entities)
    if re.match(r'and (?:gave|told|sent|offered|showed|paid|lent|handed|mailed) (?:her|him|them) ',tail):
        # The shared subject would require a reflexive in the local object slot.
        actor = inputs.observe('shared subject',subject)
        feasible = op('filter',names,op('not',op('==',item(names),actor)))
    elif (re.search(r'\b(?:his|her|their)\s+[\w-]+',tail)
          and (link.strip()=='and' or link.strip().endswith('with'))
          and all(singular(v)==v for v in entities)):
        feasible = op('unique',names)
    else:
        raise ValueError('Unsupported reference frame.')
    checks = []
    covered = set()
    for choice in choices:
        if choice.lower().strip(' .')=='ambiguous':
            checks.append(op('>',op('size',feasible),literal(1)))
            continue
        entity, = [name for name in entities if re.search(r'\b'+re.escape(name)+r'\b',choice.lower())]
        covered.add(entity)
        checks.append(every(op('==',op('size',feasible),literal(1)),
                            op('contains',feasible,inputs.observe('candidate',entity))))
    if covered!=set(entities):
        raise ValueError('Incomplete antecedent alternatives.')
    return inputs.finish(op('flags',*checks),'unique')
