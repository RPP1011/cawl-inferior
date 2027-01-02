"""Ground explicit antecedent alternatives as competing participants."""
from functools import lru_cache
import json
from pathlib import Path
import re

from rulelab.composition import item, literal
from rulelab.language.derivation import Inputs, every, op
from rulelab.language.expressions import lookup
from rulelab.language.nouns import nouns, singular
from rulelab.rewrite import Grammar
from rulelab import inspection


class Antecedents:
    """Learn argument projections and the pronouns attested in each slot."""
    def __init__(self,examples):
        # Participants exchange grammatical roles across demonstrations.
        # A linking phrase occupies a single slot between or after them.
        atoms = {name for _,_,names in examples for name in names}
        self.grammar = Grammar([(x,y) for x,_,y in examples],identity=atoms)
        self.grammar.lessons = [(f'references.json#/{i}',x,y) for i,(x,_,y) in enumerate(examples)]
        self.terms = {}
        self.forms = {}
        for words,pronoun,expected in examples:
            position, = [i for i,w in enumerate(words) if w not in atoms]
            self.terms[words[position]] = position
            self.forms.setdefault(position,set()).add(pronoun)
            if position not in (1,2) or self.grammar.predict(words)!=tuple(expected):
                raise ValueError('Inconsistent antecedent contrasts.')

    def projections(self,link,tail,labels=('first','second')):
        for marker,position in self.terms.items():
            cue = marker.split()
            if position==1:
                # A possessive must determine its own noun. An independent
                # determiner starts a new phrase in e.g. "sent her a parcel".
                if link[-len(cue):]!=cue or not any(
                        word in self.forms[position] and following not in nouns().heads.silent
                        for word,following in zip(tail,tail[1:])):
                    continue
            else:
                if (tail[:len(cue)]!=cue or len(tail)<len(cue)+2
                        or tail[len(cue)] not in self.forms[position]):
                    continue
            slots = [(0,),(1,)]
            slots.insert(position,marker)
            words = list(labels)
            words.insert(position,marker)
            if reading:=inspection.reduce('reference',self.grammar,slots,words,labels):
                yield marker,reading


@lru_cache(maxsize=1)
def antecedents():
    return Antecedents(json.loads(Path(__file__).with_suffix('.json').read_text()))


def participants(sentence):
    words = sentence.lower().strip(' .').split()
    if len(words)>120 or any(w in ('or','not','unless','except') for w in words):
        raise ValueError('Unresolved participants.')
    mentions = list(nouns().mentions(words))
    if len(mentions)<2 or mentions[0][0]!=0:
        raise ValueError('Expected two explicit participants.')
    _,end,subject = mentions[0]
    readings = []
    for start,stop,other in mentions[1:]:
        if end>=start or subject==other:
            continue
        for marker,order in antecedents().projections(words[end:start],words[stop:],(subject,other)):
            if len(order)>1 and any(singular(v)!=v for v in (subject,other)):
                continue
            readings.append(([subject,other],marker,order))
    if len(readings)!=1:
        raise ValueError('Unsupported or competing reference frames.')
    return readings[0]


def references(sentence,choices):
    """Bind the source before comparing the surviving participants to choices."""
    entities,marker,order = participants(sentence)
    inputs = Inputs()
    names = inputs.observe('participants',entities)
    indices = inputs.observe(marker,list(order))
    feasible = op('map',indices,lookup(names,item(indices)))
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
