"""Induce projections between utterances, world scopes and supporting evidence."""
from dataclasses import astuple, dataclass, fields
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path

from rulelab.rewrite import Grammar, apply, project
from rulelab import inspection
from rulelab.relational.grammar import Grammar as Relations


@dataclass(frozen=True)
class Scope:
    predicate: str
    agent: str = ''
    believer: str = ''


FIELDS = tuple(f.name for f in fields(Scope))


def unique(options):
    if len(options)!=1:
        raise ValueError('Inconsistent or insufficient contrasts.')
    return next(iter(options))


# Keep the existing scalar world columns. Each name is a single lexical atom.
SEPARATOR = ' > '


def arguments(*scopes):
    return [tuple(value.split(SEPARATOR)) if value else ()
            for scope in scopes for value in astuple(scope)]


def projections(examples):
    """Induce each output column from whole argument sequences. An absent
    argument contributes nothing but must still reproduce the target exactly."""
    for column in range(len(FIELDS)):
        candidates = {program for args,target in examples
                      for program in project(args,target[column])}
        yield unique([p for p in candidates
                      if all(apply(p,args)==target[column] for args,target in examples)])


def evidence_key(pairs):
    """Find the unique subset of equal fields separating support from counterexamples."""
    return unique([key for n in range(len(FIELDS)+1) for key in combinations(FIELDS,n)
                   if all(matches(a,b,key)==result for a,b,result in pairs)])


def matches(a,b,key):
    return all(getattr(a,k)==getattr(b,k) for k in key)


class Roles:
    def __init__(self,data):
        self.lessons = None
        # Contrast complete utterances to infer lexical meanings. Actor-free
        # utterances are ground constructions, with no variable to project.
        self.fixed = {}
        self.slots = {}
        rows = []
        for text,predicate,*actors in data['heads']:
            if not any(actors):
                self.fixed[tuple(text.split())] = Scope(predicate)
                continue
            slot = unique([k for k,v in zip(FIELDS[1:],actors) if v])
            if self.slots.setdefault(predicate,slot)!=slot:
                raise ValueError('Inconsistent grammatical role.')
            rows.append((text.split(),(predicate,*filter(bool,actors))))
        lex = Grammar(rows).lex

        # Learn order over word identities so a marker shared by synonymous
        # verbs cannot itself acquire their meaning.
        orders = []
        self.support = {}
        for text,*values in data['forms']:
            rows.append((text.split(),tuple(filter(bool,values))))
        for words,values in rows:
            output = [unique([w for w in words if lex.get(w)==(v,)]) for v in values]
            orders.append((words,output))
            markers = tuple(w for w in words if w not in lex)
            self.support.setdefault(markers,set()).add(values[0])
        self.grammar = Grammar(orders,identity=lex)
        if set(self.grammar.lex)!=set(lex):
            raise ValueError('Need more contrasts to distinguish markers from arguments.')
        self.grammar.lex = lex
        self.markers = {m for markers in self.support for m in markers}
        self.width = max(map(len,self.grammar.programs))

        # Learn both the licensed transitions and how they combine records.
        self.links = set()
        self.transitions = set()
        examples = []
        for text,*target in data['joined']:
            outer,rest = self.head(text.split())
            i,inner = unique([(i,p[0]) for i in range(len(rest))
                              if (p:=self.head(rest[i:])) and not p[1]])
            self.links.add((outer.predicate,tuple(rest[:i])))
            self.transitions.add((outer.predicate,inner.predicate))
            examples.append((arguments(outer,inner),arguments(Scope(*target))))
        if not examples:
            raise ValueError('Missing composition examples.')
        self.compose = tuple(projections(examples))
        for text,*target in data['heads']+data['forms']+data['joined']:
            if self.read(text)!=Scope(*target):
                raise ValueError('Scope does not reproduce its demonstration.')
        pairs = [(self.read(q),self.read(r),result) for q,r,result in data['support']]
        self.keys = {mode:evidence_key([(a or Scope(''),b,y) for a,b,y in pairs
                                        if bool(a)==mode]) for mode in (False,True)}
        # A fallback may bound a set without directly answering the query.
        # A contrast between observers identifies which fields may vary.
        bounded = [(self.read(q),self.read(r),y) for q,r,y in data['bounded']]
        self.fallback = unique({q for q,_,y in bounded if y})
        self.prototype = next(r for _,r,y in bounded if y)
        self.bound_key = evidence_key([(self.prototype,r,y) for q,r,y in bounded
                                       if q==self.fallback])
        if any(self.can_bound(q,r)!=y for q,r,y in bounded):
            raise ValueError('Conflicting evidence for bounds.')
        counts,bounds = zip(*data['observed_union'])
        self.bounds = tuple(unique(Relations.identify(counts,ys)) for ys in zip(*bounds,strict=True))

        # Install origins after validating training contrasts. A diagnostic
        # intervention must never affect the singleton grammar being learned.
        self.grammar.lessons = [(f'perspective.json#/{key}/{i}',text.split(),tuple(filter(bool,values)))
                                for key in ('heads','forms')
                                for i,(text,*values) in enumerate(data[key]) if any(values[1:])]
        self.lessons = data

    def head(self,words,notebook=None):
        for phrase,value in self.fixed.items():
            if tuple(words[:len(phrase)])==phrase:
                return value,words[len(phrase):]
        g = self.grammar
        lex = notebook.g.lex if notebook and notebook.g else {}
        part,variables = [],[]
        for word in words[:self.width]:
            if word not in g.lex and word not in self.markers:
                alias = lex.get(word,())
                if len(alias)==1 and alias[0] in g.lex:
                    word = alias[0]
                elif word.isalpha() and word not in ('he','she','they','it','we','who','there','not'):
                    variables.append(word)
            part.append(word)
        for start,pattern,value in g.actions(g.pieces(part,variables)):
            if start or len(value)!=2:
                continue
            predicate,actor = value
            supported = self.support[tuple(t for t in pattern if isinstance(t,str))]
            if (predicate in self.slots and predicate not in variables and actor not in self.slots
                    and (len(supported)>1 or predicate in supported)):
                if (audit:=inspection.current.get()) and self.lessons is not None:
                    if audit.without==inspection.rule_id('scope',pattern):
                        continue
                    if audit.record:
                        inspection.projection(audit,'scope',g,pattern,words[:len(pattern)],value)
                return Scope(predicate,**{self.slots[predicate]:actor}),words[len(pattern):]

    def scope(self,words,notebook=None):
        first = self.head(words,notebook)
        if not first:
            return
        # Consume heads before reducing from the innermost clause out.
        # Validate each adjacent pair before any reduction hides a head.
        current,rest = first
        stack = []
        while True:
            link = max((m for p,m in self.links if current.predicate==p
                        and tuple(rest[:len(m)])==m),key=len,default=None)
            if link is None:
                break
            rest = rest[len(link):]
            second = self.head(rest,notebook)
            if not second:
                break
            inner,rest = second
            if (current.predicate,inner.predicate) not in self.transitions:
                raise ValueError('Undemonstrated scope transition.')
            stack.append(current)
            current = inner
        for outer in reversed(stack):
            args = arguments(outer,current)
            inner = current
            current = Scope(*(SEPARATOR.join(apply(p,args)) for p in self.compose))
            if (audit:=inspection.current.get()) and self.lessons is not None:
                if audit.without=='scope.compose':
                    raise ValueError('Withheld scope.compose.')
                if audit.record:
                    names = [f'{side}.{field}' for side in ('outer','inner') for field in FIELDS]
                    expression = ', '.join(
                        field+'='+SEPARATOR.join(names[i] for i in program)
                        for field,program in zip(FIELDS,self.compose))
                    rows = (dict(source=f'perspective.json#/joined/{i}',split='examples',
                                 input=text,target=str(Scope(*values)))
                            for i,(text,*values) in enumerate(self.lessons['joined']))
                    audit.observe('scope.compose','outer inner',expression,rows,
                                  f'{outer} + {inner}',str(current))
        return current,rest

    def read(self,text):
        if text:
            result,rest = self.scope(text.split())
            if rest:
                raise ValueError('Incomplete training scope.')
            return result

    def can_bound(self,query,report):
        return (query is None or query==self.fallback) and matches(self.prototype,report,self.bound_key)

    def accepts(self,query,report):
        keys = self.keys[bool(query)]
        requested = query or Scope('')
        result = matches(requested,report,keys)
        if (audit:=inspection.current.get()) and self.lessons is not None:
            name = 'scope.support' if query else 'scope.implicit'
            if audit.without==name:
                return False
            if audit.record:
                rows = (dict(source=f'perspective.json#/support/{i}',split='examples',
                             input=f'{q} | {r}',target=y)
                        for i,(q,r,y) in enumerate(self.lessons['support']) if bool(q)==bool(query))
                failed = [k for k in keys if getattr(requested,k)!=getattr(report,k)]
                audit.observe(name,'query | report','equal('+', '.join(keys)+')',rows,
                              f'{requested} | {report}',result,failed=', '.join(failed))
        return result


@lru_cache(maxsize=1)
def roles():
    return Roles(json.loads(Path(__file__).with_name('perspective.json').read_text()))
