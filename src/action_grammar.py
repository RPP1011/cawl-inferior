"""Learn span rewrites with the projection operator used by rulelab.grammar."""
from dataclasses import dataclass
from functools import lru_cache

from rulelab.rewrite import apply, project, mark


def folded(text):
    return text.casefold().replace("’","'")


def tokens(text):
    return tuple(text.replace(",", " , ").split())


@dataclass(frozen=True)
class Construction:
    intent: str
    frame: tuple
    program: tuple
    example: str

    def match(self, words, keys):
        """Capture up to two nonempty spans separated by learned literal words."""
        f = self.frame
        if len(keys)<len(f):
            return
        slots = [i for i,t in enumerate(f) if type(t) is int]
        if not slots:
            return () if keys==f else None
        start, end = slots[0], len(keys)-(len(f)-slots[-1]-1)
        if keys[:start]!=f[:start] or keys[end:]!=f[slots[-1]+1:]:
            return
        if len(slots)==1:
            values = (words[start:end],)
        else:
            middle = f[start+1:slots[1]]
            if not middle:
                return
            for i in range(start+1,end-len(middle)):
                if keys[i:i+len(middle)]==middle:
                    values = words[start:i], words[i+len(middle):end]
                    break
            else:
                return
        return apply(self.program,tuple((" ".join(v),) for v in values))

    def trace(self):
        return dict(intent=self.intent,example=self.example,program=mark(self.program))


def learn(intent, phrase, output):
    """Align the copied demonstration values. Order is learned from the target."""
    source = tokens(folded(phrase))
    target = tokens(folded(output))
    args = [(t,) for t in source if t in target]
    if (len(args)>2 or len(set(args))!=len(args) or set(target)-set(source)
            or any(t in target for t in source if source.count(t)>1)):
        raise ValueError("Use distinct landmark words in a demonstration.")
    frame = tuple(args.index((t,)) if t in target else t for t in source)
    program = next(project(args,target)) if args else ()
    return Construction(intent,frame,program,phrase)


class Lexicon:
    def __init__(self, examples):
        self.rules = sorted((learn(*e) for e in examples),
                            key=lambda r:sum(type(t) is str for t in r.frame),reverse=True)

    def match(self, text):
        words=tokens(text)
        keys=tuple(map(folded,words))
        for rule in self.rules:
            result=rule.match(words,keys)
            if result is not None:
                return rule,result


# All copied words below are ordinary training values. No verb is reserved.
PREFIX = Lexicon(("prefix",p,"inspect") for p in (
    "please inspect","first inspect","firstly inspect","then inspect","next inspect",
    "finally inspect","lastly inspect","after that inspect","once done inspect",
    "once complete inspect","you must inspect","you should inspect","you inspect"))
SERIES = Lexicon(("sequence",p,"inspect seal") for p in (
    "inspect then seal","inspect and then seal","inspect after that seal",
    "inspect finally seal","inspect next , seal"))
COORDINATION = Lexicon(("coordinate",p,"inspect seal") for p in (
    "inspect and seal","inspect also seal","inspect next seal"))
CLAUSE = Lexicon([
    ("guard","do not ship until paid","ship paid"),
    ("guard","don't ship until paid","ship paid"),
    ("guard","when paid , ship","ship paid"),("guard","once paid , ship","ship paid"),
    ("guard","ship only when paid","ship paid"),("guard","ship only once paid","ship paid"),
    ("guard","ship only after paid","ship paid"),("guard","ship when paid","ship paid"),
    ("guard","ship once paid","ship paid"),
    ("order","before ship , inspect","inspect ship"),
    ("dependency","after inspect , ship","inspect ship"),
    ("order","inspect before ship","inspect ship"),
    ("dependency","ship after inspect","inspect ship"),
    ("dependency","ship depends on inspect","inspect ship"),
])


def clean(text):
    text=text.strip(" ,.!?")
    for _ in range(8):
        pair=PREFIX.match(text)
        if not pair:
            break
        text=pair[1][0].strip(" ,.!?")
    return text


def sentences(text):
    """Separate lists and punctuation, preserving decimal numbers and file names."""
    for line in text.replace(";","\n").splitlines():
        words=line.split()
        if words and (words[0] in ("-","*") or words[0][-1] in ".)" and words[0][:-1].isdigit()):
            words.pop(0)
        buf=[]
        for word in words:
            buf.append(word)
            if word[-1] in ".!?":
                yield " ".join(buf)
                buf=[]
        if buf:
            yield " ".join(buf)


def taught_span(world,phrase):
    """Reuse notebook order operators even when the operands are new phrases."""
    if world is None or world.notebook.g is None:
        return
    g=world.notebook.g
    words=tokens(phrase)
    keys=tuple(map(folded,words))
    patterns=sorted(g.programs,key=lambda f:(g.priority.get(f,0),len(f)),reverse=True)
    for pattern in patterns:
        program=g.programs[pattern]
        if program not in ((0,1),(1,0)) or len(pattern)<3:
            continue
        frame=tuple(folded(w) if isinstance(w,str) else w for w in pattern)
        rule=Construction("order",frame,program," ".join(map(str,pattern)))
        if result:=rule.match(words,keys):
            return rule,result


def clauses(text, catalog=False, world=None):
    for sentence in sentences(text):
        pending=[(sentence,False)]
        count=0
        while pending:
            phrase,ordered=pending.pop()
            phrase=clean(phrase)
            if not phrase:
                continue
            count+=1
            if count>128:
                raise ValueError("Too many clauses.")
            learned=taught_span(world,phrase)
            split=not learned and (SERIES.match(phrase) or (catalog and COORDINATION.match(phrase)))
            if split:
                rule,(left,right)=split
                pending.extend(((right,rule.intent=="sequence"),(left,ordered)))
                continue
            pair=learned or CLAUSE.match(phrase)
            if pair:
                rule,values=pair
                yield phrase,rule.intent,tuple(clean(v) for v in values),ordered,rule.trace()
            else:
                yield phrase,"atom",(phrase,),ordered,None


def taught(world,text):
    """A positive notebook prediction outranks the bootstrap demonstrations."""
    if world is None or not world.notebook.g or len(text)>1200:
        return
    result=world.notebook.predict(text)
    if result["known"] or result.get("clarify"):
        return dict(result,input=text)


@lru_cache(maxsize=1)
def progress_examples():
    examples=[]
    for intent,prompts in (
        ("status",("where did we leave off", "what's next","what is next","what do we need to know")),
        ("remaining",("what remains","what's left","what is left")),
        ("completed",("what have we done","what have we completed")),
        ("status",tuple(f"{start} {prefix}progress" for start in ("what's","what is","show","show me")
                        for prefix in ("","the ","our ")))):
        for phrase in prompts:
            examples.append((intent,phrase,""))
            for prep in ("for","on","in"):
                for noun in ("","plan "):
                    examples.append((intent,f"{phrase} {prep} {noun}shipment","shipment"))
    return Lexicon(examples)


def progress_intent(world,text):
    result=taught(world,text)
    if result:
        if not result["known"]:
            return
        fields=result["answer"].split()
        if len(fields) in (1,2) and fields[0] in ("progress","remaining","completed","status","next"):
            return fields[0],fields[1] if len(fields)>1 else None,result
        return
    pair=progress_examples().match(text.strip().rstrip("?"))
    if pair:
        rule,values=pair
        name=values[0].lower() if values else None
        if not name or len(name.split())==1:
            return rule.intent,name,rule.trace()
