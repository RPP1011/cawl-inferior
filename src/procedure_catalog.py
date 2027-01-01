"""Propose catalog actions from English clauses. The caller supplies all action names."""
from collections import Counter
from functools import lru_cache
import math
import re

from procedure_plan import label


# General word families. No action IDs, example answers or service names.
FAMILIES = ("send sent deliver delivery", "get obtain fetch retrieve retrieval",
            "make create creation produce generate generation", "find locate search look",
            "pay payment", "buy purchase shop shopping", "reserve reservation book booking",
            "watch play listen", "translate translation translator", "transcribe transcription",
            "summarize summarise summary summarization synopsis summarizer",
            "identify recognize recognition detect detection detector",
            "classify classification classifier categorize category",
            "answer answering", "write writing written", "estimate estimation",
            "change changer changing modify modification adjust", "reduce reduction remove removal",
            "join combine merge concatenate splice", "convert conversion transform transformation",
            "extract extraction extractor", "analyze analysis analyse", "explain explanation",
            "notify notification alert", "synchronize synchronization align sync",
            "picture image photo photograph", "film movie", "sound audio", "message messaging",
            "email mail", "spoken speech", "document paperwork", "voice vocal",
            "approve approval", "compress compression", "download downloader",
            "upload uploader", "fast faster slow speed pace", "discuss discussion",
            "compare comparison similarity similar", "cancel cancellation")
EQUIV={word:group.split()[0] for group in FAMILIES for word in group.split()}
STOP=set("""a an and at be by can could did do does file for from given has have help here how i
if in into is it its like me my need of on or out please provide service specific that the then
these this to tool use user using want what which will with would you your also just online
am up about are as been some there was been assist data example something result""".split())


def stem(word):
    if word in EQUIV:
        return EQUIV[word]
    if word.endswith("ies") and len(word)>5:
        word=word[:-3]+"y"
    elif word.endswith("s") and not word.endswith("ss") and len(word)>3:
        word=word[:-1]
    if word in EQUIV:
        return EQUIV[word]
    for suffix in ("ing","ed","er","ion"):
        if word.endswith(suffix) and len(word)>len(suffix)+3:
            word=word[:-len(suffix)]
            if len(word)>1 and word[-1]==word[-2]:
                word=word[:-1]
            break
    return EQUIV.get(word,word)


def words(text):
    pieces=re.findall(r"[a-z]{2,}",re.sub(r"(?<=[a-z])(?=[A-Z])"," ",text).lower())
    return frozenset(stem(w) for w in pieces if w not in STOP)


def types(items):
    if not isinstance(items,list) or len(items)>32:
        raise ValueError("Supply short lists of input and output types.")
    return tuple(label(s).casefold() for s in items)


def entries(catalog):
    if not isinstance(catalog,list) or not 1<=len(catalog)<=128:
        raise ValueError("Expected 1 to 128 offered actions.")
    for entry in catalog:
        if not isinstance(entry,dict) or entry.keys()-{"name","description","inputs","outputs"}:
            raise ValueError("Use name, description and optional inputs and outputs.")
        desc=entry.get("description","")
        if not isinstance(desc,str) or len(desc)>3000:
            raise ValueError("Use a short action description.")
        yield (label(entry.get("name")),desc,types(entry.get("inputs",[])),types(entry.get("outputs",[])))


@lru_cache(maxsize=16)
def index(catalog):
    tools={name:(words(name),words(desc),inputs,outputs) for name,desc,inputs,outputs in catalog}
    if len(tools)!=len(catalog):
        raise ValueError("Use unique action names.")
    freq=Counter(w for keys,desc,_,_ in tools.values() for w in keys|desc)
    weights={w:1+math.log((len(tools)+1)/(count+1)) for w,count in freq.items()}
    return tools,weights


def choose(phrase,context,tools,weights):
    cue=words(phrase)
    scored=[]
    for name,(keys,desc,_,_) in tools.items():
        direct=keys&cue
        detail=(desc-keys)&cue
        if not direct and len(detail)<2:
            continue
        # Distinguish meanings by the rarity of shared terms in this catalog.
        # Context may help disambiguate a local cue but cannot trigger an action.
        main=sum(weights[w] for w in sorted(direct))
        extra=sum(weights[w] for w in sorted(detail))
        support=sum(weights[w] for w in sorted((keys&context)-cue))
        score=(main+0.32*support)/math.sqrt(max(len(keys),1))
        score+=0.64*extra/math.sqrt(max(len(desc)/5,1))
        if len(direct)==1 and not detail and len(keys)>1 and main<1.6:
            continue
        if not direct and score<1.2:
            continue
        scored.append((round(score,6),name,sorted(direct|detail)))
    scored.sort(reverse=True)
    if not scored or len(scored)>1 and scored[0][0]==scored[1][0]:
        return None
    score,name,shared=scored[0]
    return dict(name=name,phrase=phrase[:320],rule="catalog",matched=shared,score=score)


BREAK=re.compile(r"\s*(?:[.!?;]\s+|[\n]+|,\s+(?=(?:please|can|could|would|i |next|finally))|"
                 r"\b(?:and then|then|after that|and|also|finally|next)\b)\s*",re.I)


def match(text,catalog,conditions):
    tools,weights=index(tuple(entries(catalog)))
    if re.search(r"\b(?:never|unless|do not|don't|don’t|until|if|except|without|instead|otherwise|"
                 r"only after|only when|only once)\b",text,re.I):
        raise ValueError("Use explicit conditions for a negative or conditional catalog request.")
    if conditions:
        raise ValueError("Declare measured gates as explicit procedure steps.")
    context=words(text)
    nodes,links={},{}
    unmatched=[]
    start=0
    connector=""
    for boundary in [*BREAK.finditer(text),None]:
        clause=text[start:boundary.start() if boundary else None]
        sequential=bool(re.search(r"\b(?:then|next|after that|finally)\b",connector,re.I))
        if boundary:
            connector=boundary[0]
            start=boundary.end()
        clause=clause.strip(" ,.!?\n")
        if not words(clause):
            continue
        pair=re.fullmatch(r"(before|after) (.+?),\s*(.+)",clause,re.I)
        if pair:
            parts=[pair[2],pair[3]] if pair[1].lower()=="after" else [pair[3],pair[2]]
        elif pair:=re.fullmatch(r"(.+?) (after|before) (.+)",clause,re.I):
            parts=[pair[1],pair[3]] if pair[2].lower()=="before" else [pair[3],pair[1]]
        else:
            parts=[clause]
        for i,phrase in enumerate(parts):
            selected=choose(phrase,context,tools,weights)
            if selected:
                if nodes and (sequential or i) and selected["name"] not in nodes:
                    links[next(reversed(nodes)),selected["name"]]="explicit order"
                nodes.setdefault(selected["name"],selected)
            else:
                unmatched.append(phrase[:320])
    prior=[]
    for name in nodes:
        inputs=tools[name][2]
        for kind in inputs:
            source=next((p for p in reversed(prior) if kind in tools[p][3]),None)
            if source:
                links.setdefault((source,name),"input "+kind)
        if prior and not inputs:
            links.setdefault((prior[-1],name),"sequence")
        prior.append(name)
    return list(nodes.values()),links,{},unmatched
