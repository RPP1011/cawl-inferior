"""Learn the number-bearing constituent, retaining the rest of the phrase."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path

from rulelab.rewrite import Grammar
from rulelab import inspection


def endings(forms):
    """Back off to a demonstrated suffix edit only when two stems support it."""
    groups = defaultdict(set)
    for word,base in forms:
        i = 0
        while i<min(len(word),len(base)) and word[i]==base[i]:
            i += 1
        for start in range(1,len(word)):
            groups[word[start:]].add((word,word[i:],base[i:]))
    rules = {}
    for suffix,rows in groups.items():
        votes = Counter((a,b) for _,a,b in rows if len(a)<=len(suffix))
        if not votes:
            continue
        edit,support = votes.most_common(1)[0]
        # Require consensus for a specific ending. A single character can
        # supply a majority default after the longer exceptions are tried.
        if support>=2 and (support==len(rows) or (len(suffix)==1 and support*2>sum(votes.values()))):
            rules[suffix] = edit
    return rules


class Nouns:
    def __init__(self,lessons):
        self.markers = frozenset(lessons['markers'])
        pairs = [(x.split(),[y]) for x,y in lessons['heads']]
        atoms = {w for x,_ in pairs for w in x}-self.markers
        for phrase,noun in lessons['descriptions']:
            pairs.append((phrase.split(),[noun]))
            atoms.add(noun)
        self.heads = Grammar(pairs,identity=atoms)
        self.heads.lessons = [(f'nouns.json#/{key}/{i}',phrase.split(),[noun])
                              for key in ('heads','descriptions')
                              for i,(phrase,noun) in enumerate(lessons[key])]
        self.forms = Grammar([([x],[y]) for x,y in lessons['forms']])
        if any(self.forms.lex[x]!=(y,) for x,y in lessons['forms']):
            raise ValueError('Conflicting noun forms.')
        self.endings = endings(lessons['forms'])
        for x,y in pairs:
            if self.heads.predict(x)!=tuple(y):
                raise ValueError('Inconsistent noun head demonstrations.')

    def head(self,words,trace=None):
        # Token positions keep repeated nouns distinct during recursive reduction.
        slots = [() if w in self.heads.silent else w if w in self.markers else (i,)
                 for i,w in enumerate(words)]
        result = inspection.reduce('noun',self.heads,slots,words,words,trace)
        if result and len(result)==1:
            return result[0]

    def mentions(self,words):
        """Prefer a complete lexical entry. Otherwise compose typed noun spans."""
        from reason import senses
        for i,word in enumerate(words[:-1]):
            if word not in self.heads.silent:
                continue
            composed = None
            for end in range(min(i+6,len(words)),i+1,-1):
                phrase = words[i+1:end]
                if any(t in self.heads.silent for t in phrase):
                    continue
                head = self.head(words[i:end])
                if head is None or head==0:
                    continue
                name = ' '.join(phrase)
                if len(phrase)>1 and any(r[1]=='noun' for r in senses(name)):
                    composed = i,end,name
                    break
                if composed is not None:
                    continue
                # A syntactic span can name a participant even if WordNet has
                # no entry for the whole phrase. This never adds a taxonomy edge.
                tags = [{r[1] for r in senses(t)} for t in phrase]
                if len(phrase)==1 or ('noun' in tags[head-1] and 'verb' not in tags[head-1]
                        and all(t & {'noun','adj'} for t in tags)):
                    composed = i,end,name
            if composed:
                yield composed

    def fallback(self,word):
        if word in self.forms.lex:
            return self.forms.lex[word][0]
        for i in range(1,len(word)):
            edit = self.endings.get(word[i:])
            if edit:
                old,new = edit
                return word.removesuffix(old)+new
        return word


@lru_cache(maxsize=1)
def nouns():
    return Nouns(json.loads(Path(__file__).with_name('nouns.json').read_text()))


def variants(text,lookup,trace=None):
    """Only change the projected head. Never discard an unrecognized modifier."""
    words = text.split()
    if len(text)>512 or not 1<=len(words)<=12:
        return ()
    i = nouns().head(words,trace)
    if i is None:
        return ()
    head = words[i]
    lemmas = {row[0].casefold() for row in lookup(head) if row[1]=='noun'}
    if not lemmas:
        lemmas = {nouns().fallback(head)}
    return tuple(' '.join([*words[:i],lemma,*words[i+1:]]) for lemma in sorted(lemmas))


def counted_forms(word):
    # A counted plural can also be an unrelated headword. Ask the existing
    # dictionary for attested inflections before accepting that literal.
    from reason import senses, dictionary_available, _entries
    if dictionary_available():
        forms = [r for r in _entries(word,inflected=True) if r[1]=='noun']
        if forms:
            return forms
        if word in nouns().forms.lex:
            return senses(nouns().forms.lex[word][0])
    return senses(word)


def singular(text,*,plural=False):
    from reason import senses
    names = {row[0].casefold() for row in senses(text) if row[1]=='noun'}
    if not names or (plural and names=={text}):
        names = variants(text,counted_forms if plural else senses)
    return next(iter(names)) if len(names)==1 else text
