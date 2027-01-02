"""Combine words into claims with rules stored as data.

A rule gives a word a category and a meaning. The category X/Y takes a Y on
its right and X\\Y takes one on its left. The meaning is an expression over the
fixed operators below, so a rule file cannot supply executable code. Three
combinations are built in: forward, backward and forward composition.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re

from rulelab import inspection
from rulelab.language.observe import observe

MAX_WORDS = 32
MAX_ITEMS = 200
ATOMS = frozenset('S NP N Q SQ BS PS BY OF'.split())
# The number of operands each meaning operator accepts.
OPERATORS = dict(thing=0,same=2,about=3,event=2,tag=3,gap=1,amount=2,group=2)
OPERATORS.update({'not':1,'with':2})


def category(text):
    """Parse a category. Slashes associate to the left."""
    tokens = re.findall(r'[A-Z]+|[()/\\]',text)
    if ''.join(tokens)!=text:
        raise ValueError(f'Invalid category {text}.')
    def atom():
        token = tokens.pop(0) if tokens else ''
        if token=='(':
            inner = full()
            if not tokens or tokens.pop(0)!=')':
                raise ValueError(f'Invalid category {text}.')
            return inner
        if token not in ATOMS:
            raise ValueError(f'Invalid category {text}.')
        return token
    def full():
        left = atom()
        while tokens and tokens[0] in '/\\':
            slash = tokens.pop(0)
            left = (slash,left,atom())
        return left
    result = full()
    if tokens:
        raise ValueError(f'Invalid category {text}.')
    return result


def arity(c):
    return 0 if isinstance(c,str) else 1+arity(c[1])


def stem(word):
    """A key shared by regular inflections. It is not always a dictionary form."""
    for suffix,end in (('ies','y'),('sses','ss'),('ed',''),('es','e'),('s','')):
        if word.endswith(suffix) and len(word)-len(suffix)>2 and not word.endswith('ss'):
            word = word[:-len(suffix)]+end
            break
    return word[:-1] if word.endswith('e') and len(word)>3 else word


def titled(word):
    return word[:1].isupper() and word[1:].islower()


def check(body,names):
    if body is None or isinstance(body,str) and (body in names or body=='$word'):
        return
    if isinstance(body,list) and body and body[0]=='call' and len(body)>2:
        operands = body[1:]
    elif isinstance(body,list) and body and len(body)-1==OPERATORS.get(body[0],-1):
        # The second operand of these operators is a label.
        operands = [x for i,x in enumerate(body[1:])
                    if not (body[0] in ('tag','about') and i==1 or body[0]=='amount' and i==0)]
    else:
        raise ValueError(f'Invalid meaning {body}.')
    for operand in operands:
        check(operand,names)


def evaluate(body,env,word):
    if body is None or isinstance(body,str):
        return word if body=='$word' else env.get(body,body)
    op,*operands = body
    xs = [evaluate(x,env,word) for x in operands]
    if op=='call':
        value = xs[0]
        for x in xs[1:]:
            value = value(x)
        return value
    if op=='thing':
        return 'thing',stem(word),frozenset()
    if op=='event':
        return 'event',stem(word),*xs
    if op=='same':
        return 'same',frozenset(xs)
    if op=='group':
        return 'group',frozenset(xs)
    if op=='tag':
        thing,label,value = xs
        tag = (label,value)
        return (*thing[:2],thing[2]|{tag}) if thing[0]=='thing' else ('tag',thing,tag)
    return op,*xs


def curry(names,body,env,word):
    if not names:
        return evaluate(body,env,word)
    return lambda x:curry(names[1:],body,{**env,names[0]:x},word)


def symbol(c,depth):
    """A placeholder argument, so that functions can be compared by behavior."""
    if isinstance(c,str):
        return ('thing',f'_{depth}',frozenset()) if c in ('N','NP','BY','OF') else ('slot',depth)
    def function(x):
        return ('apply',depth,x) if isinstance(c[1],str) else symbol(c[1],depth+50)
    return function


def extension(c,meaning):
    depth = 0
    while callable(meaning):
        meaning = meaning(symbol(c[2],depth))
        c,depth = c[1],depth+1
    return meaning


def show(t):
    """Write a claim as text. Unordered parts are sorted."""
    if t is None:
        return '-'
    if isinstance(t,str):
        return t
    if isinstance(t,frozenset):
        return ', '.join(sorted(map(show,t)))
    op = t[0]
    if op=='thing':
        tags = sorted(' '.join(show(x) for x in tag if x is not None) for tag in t[2])
        return t[1]+('['+', '.join(tags)+']' if tags else '')
    if op=='event':
        return f'{t[1]}(agent={show(t[2])}, object={show(t[3])})'
    if op in ('same','group'):
        return f'{op}({show(t[1])})'
    if op=='not':
        return 'NOT '+show(t[1])
    if op=='gap':
        return '?'+('' if t[1] is None else show(t[1]))
    if op=='amount':
        return f'{t[1]}({show(t[2])})'
    if op=='about':
        return f'{show(t[1])} @'+' '.join(show(x) for x in t[2:] if x is not None)
    return f'{op}('+', '.join(map(show,t[1:]))+')'


def bare(t):
    """A thing without the clauses attached to it."""
    if isinstance(t,frozenset):
        return frozenset(map(bare,t))
    if isinstance(t,tuple):
        return bare(t[1]) if t and t[0]=='with' else tuple(map(bare,t))
    return t


def claims(t):
    """Separate attached clauses, then state a group's event for each member."""
    found = []
    def visit(x):
        if isinstance(x,frozenset) or isinstance(x,tuple) and (not x or x[0]!='with'):
            for child in x:
                visit(child)
        elif isinstance(x,tuple):
            visit(x[1])
            found.append(bare(x[2]))
            visit(x[2])
    visit(t)
    result = set()
    def spread(c):
        if c[0]=='event':
            for i in (2,3):
                if isinstance(c[i],tuple) and c[i][0]=='group':
                    for member in c[i][1]:
                        spread((*c[:i],member,*c[i+1:]))
                    return
        result.add(c)
    for c in [bare(t),*found]:
        spread(c)
    return frozenset(result)


@dataclass(frozen=True)
class Program:
    claims: frozenset
    rules: frozenset

    def describe(self):
        return '; '.join(sorted(map(show,self.claims)))


def tokens(text):
    """Words with source offsets, or None where punctuation has no rule yet."""
    spans = list(observe(text).spans)
    while spans and (spans[-1].kind=='space' or spans[-1].text in ('.','?','!')):
        spans.pop()
    found,i = [],0
    while i<len(spans):
        s = spans[i]
        joined = i+1<len(spans) and spans[i+1].kind=='word'
        if s.kind=='word':
            found.append([s.start,s.end,s.text.lower()])
        elif s.text=="'" and found and joined and spans[i+1].text.lower()=='s':
            found.append([s.start,spans[i+1].end,"'s"])
            i += 1
        elif s.text=='-' and found and joined and found[-1][1]==s.start:
            found[-1][1:] = spans[i+1].end,found[-1][2]+'-'+spans[i+1].text.lower()
            i += 1
        elif s.kind!='space' and s.text!=',':
            return
        i += 1
    return tuple(map(tuple,found))


class Lexicon:
    def __init__(self,data):
        if set(data)!={'unread','rules'}:
            raise ValueError('Supply unread words and rules.')
        self.data = data
        self.unread = frozenset(data['unread'])
        self.rules = {}
        self.words = {}
        for rule in data['rules']:
            key,names = rule['id'],rule['args']
            if key in self.rules or not re.fullmatch(r'[a-z]+(?:\.[a-z]+)*',key):
                raise ValueError(f'Invalid or repeated rule {key}.')
            if ('words' in rule)==bool(rule.get('open')) or not rule['demos']:
                raise ValueError(f'Give {key} its words or mark it open, with demonstrations.')
            c = category(rule['category'])
            if len(set(names))!=len(names) or len(names)>arity(c):
                raise ValueError(f'Invalid arguments for {key}.')
            check(rule['meaning'],set(names))
            self.rules[key] = rule,c
            for word in rule.get('words',()):
                self.words.setdefault(word,[]).append(key)
        if self.unread & self.words.keys():
            raise ValueError('A word cannot be unread and have a rule.')
        self.open = [k for k,(rule,_) in self.rules.items() if rule.get('open')]
        self.chart = lru_cache(maxsize=512)(self._chart)

    def entries(self,text,words,i,without):
        """Rules for one word, limited by its spelling and the word after it."""
        start,end,word = words[i]
        if word in self.unread:
            return
        name = i>0 and text[start].isupper()
        # "said Bob" is not a kind of Bob. Acronyms such as DNA can be modified.
        before_name = text[start].islower() and i+1<len(words) and titled(text[slice(*words[i+1][:2])])
        for key in self.words.get(word,self.open):
            rule,c = self.rules[key]
            if ('word.'+key==without or (rule.get('number') is False and word[0].isdigit())
                    or (rule.get('name') is False and name) or (rule.get('uniform') and before_name)
                    or (rule.get('suffix') and not word.endswith(tuple(rule['suffix'])))
                    or word.endswith(tuple(rule.get('without',())))):
                continue
            yield c,curry(rule['args'],rule['meaning'],{},word),frozenset([key])

    def _chart(self,text,without):
        words = tokens(text)
        if not words or len(words)>MAX_WORDS:
            return
        cells,mixed = {},False
        def add(cell,c,build,rules):
            try:
                meaning = build()
                key = c,extension(c,meaning)
            except (TypeError,IndexError):
                return  # the operator does not apply to this argument
            if key not in cell:
                if len(cell)>=MAX_ITEMS:
                    raise OverflowError
                cell[key] = c,meaning,rules
                if c=='N' and not (mixed and any(self.rules[r][0].get('uniform') for r in rules)):
                    add(cell,'NP',lambda:meaning,rules)
        try:
            for i in range(len(words)):
                cell = cells[i,i+1] = {}
                for c,meaning,rules in self.entries(text,words,i,without):
                    add(cell,c,lambda m=meaning:m,rules)
            for width in range(2,len(words)+1):
                for i in range(len(words)-width+1):
                    cell = cells[i,i+width] = {}
                    # Without an article, "Ann almost" is no phrase but "Ann Smith" is.
                    mixed = len({text[a].isupper() for a,_,_ in words[i:i+width] if text[a].isalpha()})>1
                    for j in range(i+1,i+width):
                        for a,f,p in cells[i,j].values():
                            for b,g,q in cells[j,i+width].values():
                                if a[0]=='/' and a[2]==b:
                                    add(cell,a[1],lambda:f(g),p|q)
                                if b[0]=='\\' and b[2]==a:
                                    add(cell,b[1],lambda:g(f),p|q)
                                if a[0]=='/' and b[0]=='/' and a[2]==b[1]:
                                    add(cell,('/',a[1],b[2]),lambda:lambda x,f=f,g=g:f(g(x)),p|q)
        except OverflowError:
            return
        return words,cells

    def read(self,text,goal='S'):
        """All programs for a text, in a stable order. None chosen."""
        audit = inspection.current.get()
        chart = self.chart(text,audit.without if audit else None)
        if not chart:
            return ()
        words,cells = chart
        found = {}
        for c,meaning,rules in cells[0,len(words)].values():
            if c==goal:
                program = Program(claims(meaning),rules)
                found.setdefault(program.claims,program)
        return tuple(sorted(found.values(),key=Program.describe))

    def things(self,text):
        """Each noun phrase in a text and the shortest words that express it."""
        audit = inspection.current.get()
        chart = self.chart(text,audit.without if audit else None)
        found = {}
        if chart:
            words,cells = chart
            for (i,j),cell in sorted(cells.items(),key=lambda x:(x[0][1]-x[0][0],x[0])):
                for c,meaning,_ in cell.values():
                    if c=='NP':
                        found.setdefault(bare(meaning),text[words[i][0]:words[j-1][1]])
        return found

    def programs(self,text):
        goal = 'Q' if text.rstrip().endswith('?') else 'S'
        return tuple(p.describe() for p in self.read(text,goal))

    def check_demo(self,demo):
        """Does some reading state exactly what the demonstration says it means?"""
        text = demo['text']
        goal = 'Q' if text.endswith('?') else 'S'
        found = self.read(text,goal)
        if 'claims' in demo:
            return any({show(c) for c in p.claims}==set(demo['claims']) for p in found)
        targets = {frozenset()}
        for sentence in re.split(r'(?<=[.?!])\s+',demo['like']):
            targets = {t|p.claims for t in targets for p in self.read(sentence,goal)}
        return any(p.claims in targets for p in found)

    def demonstrations(self,key):
        for i,demo in enumerate(self.rules[key][0]['demos']):
            yield dict(source=f'word_rules.json#/{key}/{i}',split='examples',input=demo['text'],
                       target=demo.get('like') or '; '.join(demo['claims']))

    def observe(self,program,text):
        """Report the rules behind a program to the current inspection."""
        audit = inspection.current.get()
        if audit and audit.record:
            for key in sorted(program.rules):
                rule = self.rules[key][0]
                audit.observe('word.'+key,rule['category'],json.dumps(rule['meaning']),
                              self.demonstrations(key),text,program.describe())

    def revise(self,add=(),remove=()):
        """A new lexicon. Added rules replace rules with the same id."""
        if missing:=set(remove)-self.rules.keys():
            raise ValueError(f'Unknown rules {sorted(missing)}.')
        replaced = set(remove)|{r['id'] for r in add}
        rules = [r for r in self.data['rules'] if r['id'] not in replaced]+list(add)
        ruled = {w for r in rules for w in r.get('words',())}
        return Lexicon(dict(unread=[w for w in self.data['unread'] if w not in ruled],rules=rules))

    def texts(self):
        """Every sentence used as a demonstration."""
        found = []
        for rule in self.data['rules']:
            for demo in rule['demos']:
                found.append(demo['text'])
                found.extend(re.split(r'(?<=[.?!])\s+',demo.get('like','')) if 'like' in demo else ())
        return tuple(dict.fromkeys(found))


def difference(old,new,texts=()):
    """Only what a revision changes: programs lost or gained, and demonstrations broken."""
    changed = []
    for text in dict.fromkeys([*texts,*new.texts(),*old.texts()]):
        a,b = old.programs(text),new.programs(text)
        if a!=b:
            changed.append(dict(text=text,lost=[x for x in a if x not in b],gained=[x for x in b if x not in a],
                                kept=[x for x in a if x in b]))
    broken = [dict(rule=key,text=demo['text']) for lexicon in (old,new) for key,(rule,_) in lexicon.rules.items()
              for demo in rule['demos'] if not new.check_demo(demo)]
    return dict(changed=changed,broken=[x for i,x in enumerate(broken) if x not in broken[:i]])


@lru_cache(maxsize=1)
def lexicon():
    return Lexicon(json.loads(Path(__file__).with_suffix('.json').read_text()))
