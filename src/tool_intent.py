"""Conservative English matching for functions without host-supplied phrases."""

import re

from reason import bag
from action_grammar import folded, Lexicon
from offered_words import fit, rank


GENERIC = bag("please calculate compute determine return retrieve provide information data "
              "function method lookup check show tell given value number list math api")
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?(?!\w)")
QUOTED = re.compile(r"""(?<!\w)(["'])(.+?)\1(?!\w)""")



# Learn the argument projection from small demonstrations. The schema supplies
# the field name and type. Only value tokenization uses regular expressions.
NUM_LABELS = Lexicon(("field", text, "width") for text in (
    "width of", "width is", "width =", "width :", "width to"))
NAMED = Lexicon(("named", text, "name Rome") for text in (
    "name = Rome", "name : Rome", "name is Rome", "name of Rome"))
LOCATIONS = Lexicon(("proper", text, "Rome") for text in (
    "in Rome", "of Rome", "for Rome", "from Rome", "at Rome", "to Rome", "about Rome", "on Rome"))


def _label(prefix, keys):
    words=folded(prefix).replace("="," = ").replace(":"," : ").split()
    labels=[]
    for key in keys:
        expected=folded(key).replace("_"," ").split()
        for suffix in (words[-len(expected):],words[-len(expected)-1:]):
            match=NUM_LABELS.match(" ".join(suffix))
            candidate=match[1][0].split() if match else suffix
            if candidate==expected:
                labels.append(key)
                break
    return labels


def _named(text,field):
    words=text.replace("="," = ").replace(":"," : ").split()
    words=[w.strip(".,;?!") for w in words]
    places=[]
    for i,word in enumerate(words):
        if word.casefold()==field.split("_")[0].casefold():
            pair=NAMED.match(" ".join(words[i:]))
            if pair and folded(pair[1][0])==folded(field.replace("_"," ")):
                return pair[1][1]
        if i+1<len(words) and words[i+1][:1].isupper() and LOCATIONS.match(" ".join(words[i:i+2])):
            end=i+2
            while end<len(words) and words[end][:1].isupper():
                end+=1
            places.append(" ".join(words[i+1:end]))
    return places[0] if len(places)==1 else None


def _number(s):
    return float(s) if "." in s or "e" in s.lower() else int(s)


def _numbers(text, keys):
    """Bind labeled numbers first. Use order only if the remaining counts agree."""
    if not keys:
        return {}
    values = {}
    remaining = []
    start = 0
    for match in NUMBER.finditer(text):
        value = _number(match[0])
        prefix = text[start:match.start()].strip()
        start = match.end()
        labels = _label(prefix,keys)
        if len(labels) > 1 or (labels and labels[0] in values):
            return {}
        if labels:
            values[labels[0]] = value
        else:
            remaining.append(value)
    unbound = [k for k in keys if k not in values]
    if len(remaining) == len(unbound):
        values.update(zip(unbound, remaining))
    return values


def _extract(text, fields, required):
    values = {}
    for key, spec in fields.items():
        if spec["type"] == "string" and "enum" in spec:
            found = [s for s in spec["enum"] if s and re.search(
                r"(?<!\w)" + re.escape(s) + r"(?!\w)", text, re.I)]
            if len(found) == 1:
                values[key] = found[0]

    quoted = [m[2] for m in QUOTED.finditer(text)]
    plain = QUOTED.sub(" ", text)
    numeric = [k for k in required if fields[k]["type"] in ("integer", "number")]
    values.update(_numbers(plain, numeric))
    strings = [k for k in required if fields[k]["type"] == "string" and k not in values]
    if quoted and len(quoted) == len(strings):
        values.update(zip(strings, quoted))
    elif len(strings) == 1 and not quoted:
        if value:=_named(plain,strings[0]):
            values[strings[0]]=value

    arrays = [k for k in required if fields[k]["type"] == "array"]
    if len(arrays) == 1:
        key = arrays[0]
        item = fields[key]["items"]
        if item["type"] in ("number", "integer") and not numeric:
            numbers = [_number(m[0]) for m in NUMBER.finditer(plain)]
            if numbers:
                values[key] = numbers
        elif item["type"] == "string" and quoted and not strings:
            values[key] = quoted
    return values


def infer(text, functions):
    """Use the shared learned vocabulary, with ties preserved for clarification."""
    if not functions:
        return []
    offered={f["name"]:f for f in functions}
    model=fit(tuple((name,fn.get("description","")) for name,fn in offered.items()))
    candidates=[]
    for score,name,shared in rank(text,model,ignore=GENERIC):
        schema=offered[name].get("parameters",{})
        args=_extract(text,schema.get("properties",{}),schema.get("required",[]))
        candidates.append((name,args))
    return candidates
