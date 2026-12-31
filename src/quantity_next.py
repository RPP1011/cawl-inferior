"""Read small everyday quantity stories as constraints, then solve only identifiable targets.

The parser records explicit snapshots, transfer endpoints, comparisons and rate scope.
The solver works with rational numbers and the parsed events only. All state is local.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction as F
import re


def match(pattern, text):
    return re.search(pattern, text, re.I)


def show(v):
    v = F(v)
    return (
        str(v.numerator)
        if v.denominator == 1
        else f"{float(v):.10f}".rstrip("0").rstrip(".")
    )


_NUM = r"(?<![\w.])\d+(?:[./]\d+)?(?!\w)"
_WORDS = {
    x: i
    for i, x in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
_WORDS.update(
    {
        x: 10 * i
        for i, x in enumerate(
            "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
        )
        if i > 1
    }
)
_Q = r"\b(?:how (?:many|much|few|long|far|old)|what (?:is|was|will|would|did|does|do|amount|number|price|total|are|should|quantity)|find the|calculate (?:the|their)|determine (?:the|their)|give the total)\b"
_NEG = r"\b(?:destroy(?:s|ed)?|cut(?:s)?(?: down)?|gave|give[sn]?|giv[ei]ng|lost|lose[sd]?|donate[ds]?|use[ds]?|spent|spends?|sold|sells?|sent|sends?|offer(?:s|ed)?|hand(?:s|ed)?(?: over)?|lend[s]?|lent|ate|eats?|consume[ds]?|remove[ds]?|drop(?:s|ped)?|discard(?:s|ed)?|return(?:s|ed)?|pass(?:es|ed)?|transfer(?:s|red)?|ship(?:s|ped)?|share[ds]?|post(?:s|ed)?|deliver(?:s|ed)?|breaks?|broke|toss(?:ed|es)?|throw[s]?|threw|put[s]? aside|set[s]? aside|paid|pays?|gift(?:ed|s)?|take[s]? away|took away|leaves?|left|gave away|move[ds]?|pour(?:s|ed)?|trade[ds]?|mail(?:s|ed)?|withdraws?|withdrew)\b"
_POS = r"\b(?:got|gets?|receiving|receive[ds]?|gain(?:s|ed)?|win[s]?|won|finds?|found|earn(?:s|ed)?|bought|buys?|purchase[sd]?|borrow(?:s|ed)?|collect(?:s|ed)?|picked(?: up)?|pick[s]?(?: up)?|take[s]?|took|add(?:s|ed)?|bring[s]?|brought|acquire[ds]?|grew|grows?|made|makes?|bake[ds]?|produce[ds]?|deposit(?:s|ed)?|obtain(?:s|ed)?|order(?:s|ed)?|save[ds]?|fetch(?:es|ed)?|put[s]? (?:in|into)|gather(?:s|ed)?|pack(?:s|ed)?|increas(?:ed|es))\b"
_HAVE = r"\b(?:own(?:s|ed)?|have|has|had|holds?|held|carr(?:y|ies|ied)|contains?|contained|starts?|started|began|begins?|began with|opening|keeps?|kept|is|are|were|was|left|ends?|ended|stand[s]? at|remaining|count(?:ed|s)?|stores?|stocked|counts?|weighs?|measures?|costs?)\b"
_UNIT_END = set(
    "how what calculate remain remains taken hold contain does per each give given used also a an the for on in of from to out then there now at from left remaining after before behind today yesterday back last next each every per is are has had have will and do does did more fewer less greater extra another additional total altogether together combined all than times as that which with by among off between some goes go away new other remaining only were was still both again so into when as after one he him her she they it them his their this that through onto passed given if while during other plus net also already over now previously spent buys bought objects items things".split()
)
_ART = set(
    "some additional other another extra more fewer less new small big fresh total different separate remaining only own same still whole entire many us".split()
)
_UNITS = {
    "money": "dollar",
    "amount": "dollar",
    "pennies": "penny",
    "mice": "mouse",
    "feet": "foot",
    "people": "person",
    "children": "child",
    "teeth": "tooth",
    "loaves": "loaf",
    "shelves": "shelf",
    "knives": "knife",
    "boxes": "box",
    "tomatoes": "tomato",
    "potatoes": "potato",
    "fish": "fish",
    "geese": "goose",
    "leaves": "leaf",
    "candies": "candy",
    "buses": "bus",
    "men": "man",
    "women": "woman",
    "inches": "inch",
}
_IGNORE = set(
    "the a an on next then afterward afterwards later now originally initially at first before after one finally when though as if in each every for afterwards earlier yesterday tomorrow last this today already only until both all how what calculate determine find there they he she his her their it my we i some of two but while during including without with suppose from once new per means at and by given together plus thanks each every yesterday total start currently another meanwhile so following between each several per once since these morning day end halfway by still imagine later this where them instead here question answer besides apart answer provide please did over three four at out than which costs adding including includes exact answer return tell money final just initially bought gave add now yesterday each earlier however again subsequently afterwards each charges a another just what when next originally after that five at earlier these during only first monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december rate instead".split()
)
_IGNORE.update(_WORDS)


def normalize(s):
    s = s.replace("’", "'").replace("−", "-").replace("–", "-").replace("％", "%")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(
        r"(?i)\b(one|a)[ -](?:half|quarter)\b",
        lambda m: "1/2" if m[0].endswith("half") else "1/4",
        s,
    )
    s = re.sub(
        r"(?i)\b(?:one[- ]time|one[- ]off|one single|only once|just once)\b", "flat", s
    )
    s = re.sub(r"(?i)\b(?:each one|every one)\b", "each", s)
    s = re.sub(r"(?i)\b(?:twice|double)\b", "2 times", s)
    s = re.sub(r"(?i)\b(?:thrice|triple)\b", "3 times", s)
    s = re.sub(r"(?i)\bhalf as many", "1/2 times as many", s)
    s = re.sub(
        r"(?i)\b(" + "|".join(_WORDS) + r")\b", lambda m: str(_WORDS[m[1].lower()]), s
    )
    s = re.sub(
        r"(?i)\b(?:(\d+|a) )?dozen\b",
        lambda m: str(12 * (int(m[1]) if m[1] and m[1].isdigit() else 1)),
        s,
    )
    s = re.sub(r"\b([2-9]0)[ -]([1-9])\b", lambda m: str(int(m[1]) + int(m[2])), s)
    s = re.sub(r"(?i)(\d+)\s*(?:cents?|¢)\b", lambda m: "$" + show(F(m[1]) / 100), s)
    s = re.sub(r"(?i)\b(\d+)\s*(kg|g|km|m|cm|ml|lbs?|mph|mins?|hrs?)\b", r"\1 \2", s)
    return re.sub(r"\s+", " ", s).strip()


def unit(word):
    t = word.lower().strip("., '")
    if t in _UNITS:
        return _UNITS[t]
    if t.endswith("ies") and not t.endswith(("kies", "pies", "ovies", "dies")):
        return t[:-3] + "y"
    if t.endswith(("ches", "xes", "sses", "shes")):
        return t[:-2]
    if t.endswith("s") and not t.endswith(("ss", "ous", "us")):
        return t[:-1]
    return t


def after_unit(s, names=()):
    out = []
    for w in re.findall("[a-z]+", s.lower())[:5]:
        if w in _ART and not out:
            continue
        if w in _UNIT_END or w in names or match(_NEG + "|" + _POS + "|" + _HAVE, w):
            break
        out.append(unit(w))
        if len(out) >= 2:
            break
    return " ".join(out)


def narrative(text):
    # Keep commas and clause boundaries inside the story, including conditional quantities.
    s = normalize(text)
    s = re.sub(
        r"(?i)\b(?:a|the) (?:first|second|third|fourth) (?=\w+ (?:had|has|owns|possesses))",
        "another ",
        s,
    )
    s = re.sub(r"(?i)\bwhat (?:total|amount|quantity) did", "what did", s)
    requests = list(re.finditer(_Q, s, re.I))
    if not requests:
        return None
    i = requests[-1].start()
    body, q = s[:i].strip(" ,"), s[i:].strip(" .?")
    if (
        not body
        or not q
        or match(
            r"\b(?:explain|translate|rewrite|debug|summarize|program|poem|riddle|recipe|story about|algebraic)\b",
            s,
        )
    ):
        return None
    if match(
        r"(?i)\b(?:actually|but not|never|did not|does not|didn.t|didnt|hasn.t|instead of|without giving|unless)\b",
        body,
    ):
        return None
    if len(s) > 520 or len(re.findall(_NUM, s)) > 9:
        return None
    if match(
        r"\b(?:half(?! as many)|quarter|thirds?|fourths?|fifths?|halves|percentage|percent|ratio|remainder|repeatedly|equal number|last year|next year|years? ago|perimeter|area|square (?:meters?|feet)|twice the length|remaining balance)\b|%",
        s,
    ):
        return
    if match(r"\b(?:1/2|1/4|[0-9]+/[0-9]+)(?! times as)\b", s):
        return
    return body, q


@dataclass
class Event:
    op: str
    source: str
    value: F
    owner: str = ""
    other: str = ""
    item: str = ""
    scope: str = ""

    def as_dict(self):
        return dict(
            op=self.op,
            source=self.source,
            quantity=show(self.value),
            **{
                k: v
                for k, v in (
                    ("owner", self.owner),
                    ("other", self.other),
                    ("unit", self.item),
                    ("scope", self.scope),
                )
                if v
            },
        )


@dataclass
class Frame:
    kind: str
    question: str
    events: list = field(default_factory=list)
    target: str = ""
    level: str = "high"

    def result(self, v, steps):
        if abs(v) > 10**15:
            return
        if self.kind not in ("comparison", "price", "rate") and v < 0:
            return
        return dict(
            answer=show(v),
            kind=self.kind,
            confidence=self.level,
            facts=[e.as_dict() for e in self.events],
            steps=steps,
        )


# --- Price scope. A handling fee can be charged once or with every purchased item.
_FLAT = r"\b(?:flat|fixed|once|single|overall|total(?:ly)?|one[- ]time|in all|altogether|all told|entire (?:order|lot|purchase|group|batch|cart|shipment)|for (?:the )?(?:whole|entire)|(?:per|for (?:the |each )?|a |an ) ?(?:order|sale|shipment|delivery|booking|purchase|transaction|trip|bill|checkout|lot|group|package|batch)\b|regardless|no matter how many)\b"
_EACH = r"\b(?:each|every|apiece|per|individually|a piece|for (?:each|every)|on (?:each|every)|for 1|a unit|for 1 unit|a ticket|a day|a night|a month|a week|an hour|a year|daily|a person|per[- ]item|by the)\b"
_FEE = r"\b(?:fees?|charges?|service|tax|tip|postage|packing|packaging|shipping|handling|discount|coupon|off|surcharge|rebate|delivery|additional|extra|deposit|deduction|checkout|refund|plus|added)\b"
_TOTAL = r"\b(?:altogether|in total|total(?:ing)?|in all|combined|sum|together|both|between (?:them|the)|overall|all together|collectively|jointly)\b"
_PRICEQ = r"\b(?:cost|costs|price|pay|paid|money|spent|spends?|spend|bill|charged?|total|purchase|owe|owes|dollars?|comes? to|checkout|charge|change|earn(?:ed|s)?|paying|charges|amount|refund|collected|raised|made|make|income|save|savings|revenue|sales|worth|fare|altogether)\b"


def price_frame(body, q):
    if not match(_PRICEQ, q) and not match("how much", q):
        return None
    alltext = body + " " + q
    ns = list(re.finditer(_NUM, alltext))
    if len(ns) < 2:
        return
    if "%" in alltext or match(
        r"\b(?:profit|budget|over(?:time)?|interest|half|double|ratio|change|remaining|left|more than|less than)\b",
        q + " " + body,
    ):
        return
    amounts = []
    counts = []
    for i, n in enumerate(ns):
        p = alltext[ns[i - 1].end() if i else 0 : n.start()]
        t = alltext[n.end() : ns[i + 1].start() if i + 1 < len(ns) else None]
        money = bool(
            match(r"[$€£¥]\s*$", p)
            or match(r"^\s*(?:dollars?|bucks?|euros?|pounds? sterling|yuan|usd)\b", t)
        )
        if not money:
            counts.append(
                Event("count", (n[0] + t[:22]).strip(), F(n[0]), item=after_unit(t))
            )
            continue
        # Each amount claims only its own clause. A preposed unit may precede the amount.
        left = (
            re.split(
                r"(?i)(?:[,;.!?]|\b(?:and|plus|but|with|also|another|then|while|including|adds?|charges?)\b)",
                p,
            )[-1]
            .lower()
            .strip()
        )
        right = (
            re.split(
                r"(?i)(?:[,;.!?]|\b(?:and|plus|but|with|also|then|while|including|if|adds?|charges?|how|what)\b)",
                t,
            )[0]
            .lower()
            .strip()
        )
        # Splitting on "charge" would throw away a qualifier following "service charge".
        if match(
            r"^(?:\s*(?:extra|service|handling|booking|delivery|packing|shipping|convenience|additional|small|processing)\s+)*charge\b",
            t,
        ):
            right = (
                re.split(
                    r"(?i)(?:[,;.!?]|\b(?:and|plus|but|with|also|then|while|including|if|how|what)\b)",
                    t,
                )[0]
                .lower()
                .strip()
            )
        fragment = (left + " " + n[0] + " " + right).strip()
        # Narrow the left context if it belonged to a previous price.
        if (
            i
            and match(r"^\s*(?:\$|€|£|¥)\s*$", left)
            and match(
                r"\b(?:fee|charge|discount|surcharge|postage|tax)\s+(?:of\s*)?[$£€¥]\s*$",
                p,
            )
        ):
            left = (
                re.split(
                    r"(?i)[,;.!?]|\b(?:and|plus|but|with|also|then|while|including|if)\b",
                    p,
                )[-1]
                .lower()
                .strip()
            )
            fragment = (left + " " + n[0] + " " + right).strip()
        once = bool(match(_FLAT, fragment))
        if match(
            r"\bper\s+(?!order|sale|shipment|booking|purchase|transaction|trip|delivery|bill|lot|checkout|batch|group|package)\w+",
            fragment,
        ):
            once = False
        split = bool(match(_EACH, fragment))
        discount = bool(
            match(
                r"\b(?:discount|coupon|off|rebate|deduct(?:ed|s)?|saving|reduce[sd]?|subtract(?:ed|s)?|refun[ds]+)\b",
                fragment,
            )
        )
        scope = "order" if once else "unit" if split else "unmarked"
        amounts.append(
            Event(
                "price",
                fragment,
                F(n[0]) * (-1 if discount else 1),
                item="money",
                scope=scope,
            )
        )
    if not amounts:
        return
    if match(r"\b(?:minutes?|seconds?)\b", body) and match(r"\bhours?\b", body):
        return
    if match(r"\b(?:days?|weekly|weekdays?|weekends?)\b", body) and match(
        r"\b(?:months?|weeks?|years?)\b", q
    ):
        return
    if match(r"\b(?:what|how) many\b", q) and not match(
        r"\b(?:dollars?|yuan|euros?|bucks?)\b", q
    ):
        return
    if len(alltext) > 235 and not match(_FEE, body):
        return
    if len(counts) > 1:
        # E.g. 3 packs with 4 items in each, or 2 hours a day for 5 days.
        if (
            len(amounts) != 1
            or len(counts) > 2
            or re.search(r"\band\b", body, re.I)
            or not match(_EACH, body)
            or match(r"\b(?:more|less|but|another|other|times|first)\b", body)
        ):
            return
        if not match(
            r"\b(?:packs?|groups?|sets?|boxes?|cases?|cartons?|bags?|bundles?|per|a day|each|every|weeks?|days?|months?|hours?)\b",
            body,
        ):
            return
        if match(r"\b(?:minutes?|seconds?)\b", body) and match(r"\bhours?\b", body):
            return
        return Frame("price", q, counts + amounts, "extended", level="medium")
    if not counts:
        if (
            len(amounts) < 2
            or any(a.scope == "unit" for a in amounts)
            or match(
                r"\b(?:another|remaining|remaining|how much more|left|saves?|costs? more|per|debt|spends?|loans?|borrow\w*)\b",
                body,
            )
        ):
            return
        return Frame("price", q, amounts, "sum", level="medium")
    if len(amounts) > 4 or not counts[0].value:
        return
    if (
        len(amounts) > 1
        and not match(_FEE, body)
        and not all(a.scope == "unit" for a in amounts)
    ):
        return
    if len(amounts) == 1 and match(
        r"\b(?:hours?|days?|weeks?|months?|years?|miles?|liters?|kilograms?)\b", body
    ):
        costunits = set(
            unit(x)
            for x in re.findall(
                r"\b(?:hours?|days?|weeks?|months?|years?|miles?|liters?|kilograms?)\b",
                body,
            )
        )
        if len(costunits) > 1:
            return
    name = counts[0].item.split()[-1:] or [""]
    name = name[0]
    if name:
        for a in amounts:
            if a.scope == "unmarked" and match(
                r"\b(?:a|an|1) " + re.escape(name) + r"\b", a.source
            ):
                a.scope = "unit"
            if a.scope == "unmarked" and match(
                r"\b"
                + re.escape(name)
                + r"s?\s+(?:costs?|are|is|sell(?:s)? for)\s*[$€£¥]?\s*\d+",
                a.source,
            ):
                a.scope = "unit"
    if not any(x.scope == "unit" for x in amounts):
        if match(r"\b(?:each|per|apiece|every|individually)\b", body) and not match(
            _FEE, amounts[0].source
        ):
            amounts[0].scope = "unit"
        elif (
            len(amounts) > 1
            and match(_FEE, amounts[-1].source)
            and amounts[0].scope == "unmarked"
        ):
            amounts[0].scope = "unit"
        elif len(amounts) == 1 and match(
            r"\b(?:each|apiece|per|each 1|individually|1\s+\w+)\b", q
        ):
            return Frame("price", q, counts + amounts, "inverse")
        elif len(amounts) == 1 and match(r"\bat (?:a cost of )?[$£€¥]", body):
            amounts[0].scope = "unit"
        else:
            return
    for a in amounts:
        if a.scope == "unmarked":
            a.scope = "order"
    return Frame("price", q, counts + amounts, "extended")


def cost(frame):
    events = frame.events
    n = F(1)
    unit_sum = F(0)
    fixed = F(0)
    for e in events:
        if e.op == "count":
            n *= e.value
        elif e.scope == "unit":
            unit_sum += e.value
        else:
            fixed += e.value
    if frame.target == "inverse":
        if not n:
            return
        v = fixed / n
        return frame.result(v, [f"{show(fixed)} ÷ {show(n)} = {show(v)}"])
    if frame.target == "sum":
        return frame.result(
            fixed, [" + ".join(show(a.value) for a in events) + " = " + show(fixed)]
        )
    if frame.target == "extended":
        if (
            match(
                r"\b(?:per (?:unit|person|item)|each|apiece|individually)\b",
                frame.question,
            )
            and len(events) == 2
            and not match(r"\b(?:total|in all|altogether)\b", frame.question)
        ):
            return
        v = n * unit_sum + fixed
        return frame.result(
            v,
            [
                f"每单位合计 {show(unit_sum)}，整单调整 {show(fixed)}",
                f"{show(n)} × {show(unit_sum)} + {show(fixed)} = {show(v)}",
            ],
        )


# --- Inventory. Each observation describes a quantity at a point in the timeline.
def clauses(body):
    for sentence in re.split(r"(?<!\d)\.|\.(?!\d)|[;!?]", body):
        sentence = sentence.strip()
        if not sentence:
            continue
        for part in re.split(
            r",\s*(?!(?i:and|but|while|then)\b)|\b(?:and|but|while|whereas|then)\s+(?!(?i:a |the )?(?:[A-Z][a-z]+)\s+(?i:each|together)\b)",
            sentence,
        ):
            part = part.strip(" ,")
            if part:
                yield part


def actors(body, q):
    names = [
        x.lower()
        for x in re.findall(
            r"\b([A-Z][a-z]+) (?=(?:has|had|gave|owns|started|holds)\b)", body
        )
        if x.lower()
        in "january february march april may june july august september october november december".split()
    ]
    for m in re.finditer(r"\b[A-Z][a-z]+(?:-[A-Z][a-z]+)?\b|\b[A-Z]\b", body + " " + q):
        x = m[0].lower()
        if x in _IGNORE or x in names:
            continue
        if match(
            r"^(?:how|does|did|who|where|after|all|each|find|once|from|on|then|when|later|during|across|what|why|that|once|will|gave|give|initially|finally|altogether|not|every|cost|altogether|suppose|afterwards|now|previously|only|initial|altogether|split|they|you|let|today|if|several|since|starting|person|by|home|during|total|between|some|to|among|answer|together|at|whole|originally|already|next|there|yesterday|today|english|during|first|with|last|after|what|their|just|altogether|this|soon|suddenly|immediately|meanwhile|earlier|what|currently|dollars?|are|can|given|every|which|neither|later|every|after|more|now|each|many|both|jointly|half|has|do|having)$",
            x,
        ):
            continue
        if x not in names:
            names.append(x)
    # Lowercase names found in a subject position.
    for m in re.finditer(
        r"(?:^|[.;,]|\b(?:and|but|then|if|while)\b)\s*([a-z]+)\s+(?=(?:has|had|holds?|owns?|gave|gives|gets?|receives?|buys|bought|sends|lost|loses|found|sold|finds|lends)\b)",
        body,
    ):
        name = m[1].lower()
        if name not in _IGNORE and name not in names:
            names.append(name)
    return names


def mentions(names, line):
    seen = []
    for word in re.findall(r"[a-z]+(?:-[a-z]+)?", line.lower()):
        if word in names and word not in seen:
            seen.append(word)
    return seen


def _last(pat, line):
    ms = list(re.finditer(pat, line, re.I))
    return ms[-1] if ms else None


def parse_events(body, q):
    names = actors(body, q)
    speaker = names[0] if len(names) == 1 else "pool"
    topic = ""
    events = []
    weak = False
    lastop = "snapshot"
    for line in clauses(body):
        # Resolve subject and recipient separately; the recipient is never promoted automatically.
        prefix = line.lower()
        raw = list(re.finditer(_NUM, prefix))
        if not raw:
            if match(
                r"\b(?:some|several|many|unknown|few|number|couple|amount)\b", line
            ) and match(_HAVE, line):
                who = mentions(names, prefix)
                if who:
                    speaker = who[0]
                topic = (
                    after_unit(
                        re.split(r"\b(?:some|several|few|of)\s+", prefix)[-1], names
                    )
                    or topic
                )
            continue
        if len(raw) > 2:
            return
        if len(raw) == 2 and not match(
            r"\b(?:times|per|each|every|daily|a day|a week|an hour|a year|for)\b",
            prefix,
        ):
            return
        n = raw[0]
        pre = prefix[: n.start()]
        post = prefix[n.end() :].strip(" -")
        if n.start() and prefix[n.start() - 1] in "$£€¥":
            return
        if "%" in post or match(r"\b(?:between|through)\b", pre[-12:]):
            return
        v = F(n[0])
        raw_unit = after_unit(post, names)
        # A comparison is a constraint between two balances at the same time.
        cmp = match(
            r"\b(more|less|fewer|greater|further|older|younger|higher|lower|longer|shorter|larger|taller|smaller|heavier|lighter|times)\b",
            post,
        )
        is_cmp = cmp and (
            match(r"\bthan\b", post)
            or (cmp[1] == "times" and match(r"\bas\b|\bthe (?:number|amount)\b", post))
        )
        neg = _last(_NEG, pre)
        pos = _last(_POS, pre)
        have = _last(_HAVE, pre)
        action = max(
            [m for m in [neg, pos, have] if m], key=lambda t: t.start(), default=None
        )
        old = speaker
        prior = mentions(names, pre[: action.start()] if action else pre)
        if prior:
            speaker = prior[-1]
        if (
            not action
            and not prior
            and match(r"^\s*\w+\s*$", pre)
            and pre.strip() in names
        ):
            speaker = pre.strip()
        if (
            not action
            and pre.strip()
            and not prior
            and not match(
                r"\b(?:another|also|later|more|additional|more|other|only|after|before|of|finally|now|just|just then)\b",
                pre,
            )
        ):
            if not events:
                return
        if (
            action
            and action.group() in ("is", "was", "were", "are")
            and match(r"\b(?:there|remaining)\b", pre)
        ):
            speaker = "pool"
        others = mentions(names, (pre[action.end() :] if action else "") + " " + post)
        other = next((x for x in others if x != speaker), "")
        if speaker == "pool" and match("^(?:after|before|upon|by) ", prefix) and other:
            linked = [k for k in names if k != other]
            if len(linked) == 1:
                speaker = linked[0]
        if not other and match(
            r"\b(?:him|her|them)\b",
            (pre[action.end() :] if action else "") + " " + post,
        ):
            possible = [x for x in names if x != speaker]
            if len(possible) == 1:
                other = possible[0]
        if is_cmp:
            comp = cmp[1]
            after = post[cmp.end() :]
            alt = after_unit(
                re.sub(
                    r"^(?:\s*as many|\s*as much|\s*the number of|\s*the amount of)\s*",
                    "",
                    after,
                ).strip(),
                names,
            )
            item = raw_unit or alt or topic
            if not other and old != speaker:
                other = old
            if not other:
                candidates = [e.owner for e in events if e.owner != speaker]
                if candidates:
                    other = candidates[-1]
            if not other:
                return
            if comp == "times":
                op = "ratio"
            else:
                op = "difference"
                if comp in (
                    "less",
                    "fewer",
                    "younger",
                    "lower",
                    "shorter",
                    "smaller",
                    "lighter",
                ):
                    v = -v
            events.append(Event(op, line, v, speaker, other, item))
            topic = item
            continue
        if len(raw) == 2:
            # A repeated action is still a single transfer at the resulting quantity.
            if not match(
                r"\b(?:each|per|every|daily|a day|a week|an hour|a year|times|groups? of|packs? of|boxes? of|bags? of|sets? of)\b",
                prefix,
            ):
                return
            if (
                match(r"\b(?:per|daily|a day|an hour|a week)\b", prefix)
                and match(r"\b(?:minutes?|seconds?)\b", prefix)
                and match(r"\bhours?\b", prefix)
            ):
                return
            if match(
                r"\b(?:groups?|packs?|boxes?|bags?|sets?|batches?|trays?|pairs?|rows?|shelves?|cartons?|containers?)\b",
                post[:24],
            ):
                raw_unit = after_unit(prefix[raw[1].end() :].strip(), names) or raw_unit
            v *= F(raw[1][0])
            weak = True
        item = raw_unit or topic
        if item in (
            "of them",
            "of",
            "it",
            "each",
            "ones",
            "one",
            "away",
            "left",
            "back",
            "from",
            "together",
            "now",
        ):
            item = topic
        if not action:
            op = lastop if events else "snapshot"
            if match(
                r"\b(?:remaining|left|still|now|remain|remained|are left|were left)\b",
                post,
            ):
                op = "snapshot"
            elif match(
                r"\b(?:given|gave|taken|removed|lost|sold|eaten|used|sent|dropped|donated)\b",
                post,
            ):
                op = "out"
            elif match(r"\b(?:added|gained|purchased|bought|received)\b", post):
                op = "in"
        elif action == neg:
            op = "out"
        elif action == pos:
            op = "in"
        else:
            op = "snapshot"
        if match(
            r"\b(?:was|were|is|gets?|got|are|has been|had been)\s+(?:given|sent|handed|paid|offered|lent|gifted|passed|awarded|delivered)\b",
            pre,
        ):
            op = "in"
        if match(r"\b(?:was|is|were|are|has|had)\b.{0,25}\bleft\s+(?:with\s+)?$", pre):
            op = "snapshot"
        if (
            match(r"\b(?:took|takes?)\b", pre)
            and not other
            and (match(r"\b(?:away|out|from|off)\b", post) or speaker == "pool")
        ):
            op = "out"
        if (
            match(
                r"\b(?:now|originally|initially|still|previously|currently|started|ended|left with)\b",
                pre,
            )
            and not pos
            and not neg
        ):
            op = "snapshot"
        if op == "snapshot" and match("^more\\b", post) and events:
            op = "in"
        if (
            op == "snapshot"
            and match(r"\b(?:are|was|were|is)\s+(?:exactly\s+)?$", pre)
            and match(
                r"\b(?:given|lost|sold|left|removed|added|sent|delivered)\b", post
            )
        ):
            verb = match(
                r"\b(given|lost|sold|left|removed|added|sent|delivered)\b", post
            )[1]
            if verb != "left":
                op = "in" if verb in ("added", "delivered") else "out"
                if other and " to " in post:
                    op = "in"
                    speaker, other = other, ""
        if op == "snapshot" and match(_TOTAL, line) and len(set(prior + others)) >= 2:
            op = "joint"
            speaker, other = (prior + others)[:2]
        if op == "snapshot" and not item and match(r"\b(?:years? old|age)\b", body):
            item = "year"
        if (
            other
            and op in ("in", "out")
            and not match(
                r"\b(?:give[sn]?|gave|send[sn]?|sent|hand\w*|take[s]?|took|pass\w*|borrow\w*|paid|sell\w*|sold|bought|deliver\w*|receive\w*|transfer\w*|return\w*|lend\w*|lent|gift\w*|from|to|mail\w*|share\w*|offer\w*)\b",
                line,
            )
        ):
            other = ""
        if (
            other
            and op == "out"
            and match(r"\bfrom\b", post)
            and not match(r"\bto\b", post)
        ):
            op = "in"
        if (
            other
            and op == "in"
            and match(r"\bto\b", post)
            and not match(r"\bfrom\b", post)
        ):
            op = "out"
        if item and item != "them":
            topic = item
        events.append(
            Event(op, line, v, speaker, other if op != "snapshot" else "", item)
        )
        lastop = op
    # One-off creation verbs establish a stock before later debits. They add to
    # an already observed stock when they occur later in the same chain.
    seen = set()
    for e in events:
        if (
            e.op == "in"
            and e.owner not in seen
            and not e.other
            and match(
                r"\b(?:pick(?:ed|s)?|collect(?:ed|s)?|gather(?:ed|s)?|pack(?:ed|s)?|bake[sd]?|made|make[sd]?|produce[ds]?|save[sd]?|order(?:ed|s)?|harvest(?:ed|s)?)\b",
                e.source,
            )
        ):
            e.op = "snapshot"
        if e.op == "snapshot" and match(
            r"^(?:another|a different|a new|their) [a-z]+ (?:had|has|owned)", e.source
        ):
            e.owner = "anonymous" + str(len(seen))
        seen.add(e.owner)
        if e.other:
            seen.add(e.other)
    if not events:
        return
    # Age is the same unit whether it follows a bare number or an explicit 'years old'.
    if match(r"\b(?:age|older|younger|years? old|how old)\b", q + " " + body):
        for e in events:
            if e.item.startswith("year") or not e.item:
                e.item = "year"
    # If no number introduced a unit, the question can still bind a common one.
    if not topic:
        m = match(r"how many\s+([a-z]+)", q)
        topic = unit(m[1]) if m else "item"
    for e in events:
        if not e.item:
            e.item = topic
    return names, events, "medium" if weak else "high"


def stock_frame(body, q):
    if match(r"[$£€¥]|\b(?:per|each|every|apiece|divided|equally)\b", body):
        return
    if (
        re.search(_NUM, q)
        or "%" in body
        or match(r"[$£€¥]|\b(?:per|each|every|apiece|divided|equally|each day)\b", body)
        and not match(r"\b(?:times|day|per)\b", body)
    ):
        return
    if match(
        r"\b(?:profit|speed|discount|percentage|fraction|ratio|probability|rate|average|days until|at least|as much as possible|how much (?:did|does|will).*?pay)\b",
        q,
    ):
        return
    parsed = parse_events(body, q)
    if not parsed:
        return
    names, events, level = parsed
    if len(events) < 2 and not any(
        e.op in ("joint", "ratio", "difference") for e in events
    ):
        return
    # Resolve the requested item independently from the last event.
    keys = list(dict.fromkeys(e.item for e in events))
    qwords = {unit(w) for w in re.findall("[a-z]+", q.lower())}
    focus = [k for k in keys if set(k.split()) <= qwords]
    if not focus:
        focus = [k for k in keys if k.split()[-1] in qwords]
    if not focus:
        if len(keys) > 1 and not match(_TOTAL, q):
            return
        focus = keys
    elif len(focus) > 1:
        detailed = [k for k in focus if len(k.split()) > 1 and k.split()[0] in qwords]
        if detailed:
            focus = detailed
    for e in events:
        options = [k for k in focus if k.split()[-1] == e.item and k != e.item]
        if len(options) == 1 and e.op not in ("snapshot", "joint"):
            e.item = options[0]
    picked = [e for e in events if e.item in focus]
    if not picked:
        return
    if len(picked) < 2 and not match(
        r"\b(?:have|has|own|remain|left|had|currently|now)\b", q
    ):
        return
    if (
        len(events) > 1
        and not any(
            e.op in ("in", "out", "difference", "ratio", "joint") for e in events
        )
        and not match(_TOTAL, q + " ")
        and not match(r"\b(?:more|fewer|less|difference|apart)\b", q)
    ):
        return
    owners = list(dict.fromkeys(n for e in picked for n in (e.owner, e.other) if n))
    requested = [n for n in mentions(names, q) if n in owners]
    reverse = bool(
        match(
            r"\b(?:initially|start(?:ed)? (?:out )?with|originally|at (?:the )?(?:start|beginning|first)|before|to begin with|in the beginning|at first|had at first|did .+ begin with)\b",
            q,
        )
    )
    delta = bool(
        match(
            r"\b(?:how many (?:\w+ )?(?:more|fewer|less)|how much (?:more|less)|difference|exceed|apart|outnumber|how many more)\b",
            q,
        )
    )
    together = bool(
        match(_TOTAL, q)
        or len(requested) > 1
        or match(r"\b(?:the two|they|them|their|everyone)\b", q)
    )
    if delta and len(requested) < 2 and len(owners) == 2:
        requested = owners
    if not requested:
        if together:
            requested = owners
        elif len(owners) == 1:
            requested = owners
        elif "pool" in owners and match(r"\b(?:there|left|remain\w*)\b", q):
            requested = ["pool"]
        else:
            requested = [events[-1].owner]
            level = "medium"
    if delta and len(requested) != 2:
        return
    if match(
        r"\b(?:did|does)\b.{0,45}\b(?:give|send|pass|hand|sell|lose|donate|spend|receive|buy|get|purchase|use|take|eat|find|transfer)\b",
        q,
    ):
        return
    target = "initial" if reverse else "final"
    if delta:
        target += ":distance"
    elif together:
        target += ":sum"
    else:
        requested = requested[:1]
    f = Frame(
        "comparison"
        if delta or any(e.op in ("ratio", "difference") for e in picked)
        else "inventory",
        q,
        picked,
        target,
        level,
    )
    return f, requested, focus


# Express each current stock as initial balance + accumulated delta. Eliminate only
# variables present in the target. This supports inverse questions and underdetermination.
def inventory(parsed):
    f, requested, focus = parsed
    balances = list(
        dict.fromkeys((n, e.item) for e in f.events for n in (e.owner, e.other) if n)
    )
    m = len(balances)
    offsets = [F(0)] * m
    minimum = offsets[:]
    equations = []
    trace = []
    changes = set()
    for e in f.events:
        j = balances.index((e.owner, e.item))
        h = balances.index((e.other, e.item)) if e.other else None
        if e.op in ("in", "out"):
            change = e.value if e.op == "in" else -e.value
            offsets[j] += change
            minimum[j] = max(minimum[j], -offsets[j])
            changes.add(j)
            trace.append(
                f"{e.owner} · {e.item} {show(change) if change < 0 else '+' + show(change)}"
            )
            if h is not None:
                offsets[h] -= change
                minimum[h] = max(minimum[h], -offsets[h])
                changes.add(h)
                trace.append(
                    f"{e.other} · {e.item} {show(-change) if change > 0 else '+' + show(-change)}"
                )
            continue
        row = [F(0)] * (m + 1)
        row[j] = F(1)
        row[m] = e.value - offsets[j]
        if e.op in ("ratio", "difference", "joint"):
            if h is None or h == j:
                return
            row[h] = F(1) if e.op == "joint" else -e.value if e.op == "ratio" else F(-1)
            row[m] = (
                (F(0) if e.op == "ratio" else e.value)
                - offsets[j]
                - row[h] * offsets[h]
            )
        equations.append(row)
        trace.append(
            f"{e.owner} · {e.item} = "
            + (
                f"{e.other} × {show(e.value)}"
                if e.op == "ratio"
                else f"{e.other} + {show(e.value)}"
                if e.op == "difference"
                else f"{show(e.value)} − {e.other}"
                if e.op == "joint"
                else show(e.value)
            )
        )
    if not equations:
        return
    idx = [
        j
        for j, (owner, item) in enumerate(balances)
        if owner in requested and item in focus
    ]
    if not idx or any(not any(balances[j][0] == k for j in idx) for k in requested):
        return
    goal = [F(0)] * (m + 1)
    for j in idx:
        goal[j] = (
            F(-1)
            if ":distance" in f.target and balances[j][0] == requested[-1]
            else F(1)
        )
    if f.target.startswith("final"):
        goal[m] = sum(goal[j] * offsets[j] for j in idx)
    p = 0
    for j in range(m):
        pivot = next((k for k in range(p, len(equations)) if equations[k][j]), None)
        if pivot is None:
            continue
        equations[p], equations[pivot] = equations[pivot], equations[p]
        top = equations[p]
        u = top[j]
        top[:] = [v / u for v in top]
        for k, row in enumerate(equations):
            if k == p or not row[j]:
                continue
            u = row[j]
            row[:] = [a - u * b for a, b in zip(row, top)]
        p += 1
    for row in equations:
        nz = [j for j in range(m) if row[j]]
        if not nz:
            if row[m]:
                return
            continue
        j = nz[0]
        if len(nz) == 1 and row[m] < minimum[j]:
            return
        factor = goal[j]
        for i in nz:
            goal[i] -= factor * row[i]
        goal[m] += factor * row[m]
    if any(goal[:m]):
        return
    answer = abs(goal[m]) if ":distance" in f.target else goal[m]
    if answer < 0:
        return
    if f.target.startswith("initial") and not changes.intersection(idx):
        return
    if f.kind == "inventory" and len(idx) == 1 and not changes.intersection(idx):
        f.level = "medium"
    if len(f.events) > 4 or any("/" in e.source for e in f.events):
        f.level = "medium"
    trace.append(
        ("起初" if f.target.startswith("initial") else "最后")
        + " · "
        + ("差额" if ":distance" in f.target else "合计")
        + " · "
        + ", ".join(requested)
        + " = "
        + show(answer)
    )
    return f.result(answer, trace)


# --- Grouped quantities and equal allocation
def rate_frame(body, q):
    if match(
        r"[$£€¥%]|\b(?:dollars?|pounds? sterling|hours? .*minutes?|seconds? .*hours?|other|leftover|fewer|less|more than|half of|first|last|rest|ratio)\b",
        body,
    ):
        return
    if not match(r"\b(?:how (?:many|much|long)|what|calculate|find)\b", q):
        return
    text = body + " " + q
    ns = list(re.finditer(_NUM, text))
    if len(ns) < 2 or len(ns) > 4 or len(text) > 225:
        return
    if match(r"\b(?:each day|each hour|per hour|per day)\b", q) and len(ns) > 2:
        return
    if match(
        r"\b(?:times more|fewer|less|difference|how many more|weeks?.*months?|months?.*weeks?|days?.*weeks?|time|how long|how far|hours?.*minutes?|how old|mph|next year)\b",
        text,
    ):
        return
    allocation = match(
        r"\b(?:divide[ds]?|split[s]?|equally|evenly|among|between|pour(?:s|ed)? .*? into|put[s]? .*? into|distribute[ds]?|sorted .*? into|share[sd]?)\b",
        text,
    )
    repeated = match(
        r"\b(?:per|each|every|apiece|a day|a week|a month|a year|an hour|times|daily|weekly|sets? of|boxes? of|packages? of|bags? of|packs? of|groups? of|rows? of|pairs? of|trays? of|cartons? of)\b",
        text,
    )
    if not allocation and not repeated:
        return
    if match(r"\btimes (?:as|the number of|the amount of)\b", body):
        return
    if (
        len(ns) == 3
        and match(r"\b(?:groups?|sets?|boxes?|packs?|rows?) of\b", body)
        and match(_EACH, body)
    ):
        group = [
            Event("quantity", m[0], F(m[0]), item=after_unit(text[m.end() :]))
            for m in ns
        ]
        return Frame("rate", q, group, "multiply")
    events = []
    for m in ns:
        part = text[m.end() :].strip()
        events.append(
            Event(
                "quantity",
                (m[0] + " " + part[:24]).strip(),
                F(m[0]),
                item=after_unit(part),
            )
        )
    if allocation and len(ns) == 2 and not match(r"\b(?:more|less|another)\b", text):
        if match(
            r"\b(?:each|per|every|equally|evenly|share|apiece|one|for 1)\b",
            q + " " + body,
        ):
            return Frame("rate", q, events, "divide")
    if len(ns) == 2:
        if match(r"\b(?:day|week|month|hour|year)s?\b", text):
            units = set(
                unit(w) for w in re.findall(r"\b(?:day|week|month|hour|year)s?\b", text)
            )
            if len(units) > 1:
                return
        first, second = events
        if match(r"\b(?:per|each|every|individually|a day|a week)\b", q) and not match(
            r"\b(?:per|each|every|apiece|a day|a week)\b", body
        ):
            return Frame("rate", q, events, "divide", "medium")
        if match(r"\b(?:can|need|will|take|fill|make|hold|fit|enough)\b", q):
            if (
                second.item
                and unit(second.item.split()[-1])
                in {unit(t) for t in q.lower().split()}
                and not match(r"\b(?:in|with|for) \d+", q)
            ):
                return Frame("rate", q, events, "divide", "medium")
        if not repeated:
            return
        return Frame(
            "rate", q, events, "multiply", "medium" if match(_NEG, body) else "high"
        )
    if not repeated:
        return
    if (
        len(events) == 4
        and len(re.findall(_EACH, text, re.I)) == 2
        and match(r"\b(?:and|another|more|plus)\b", body)
    ):
        return Frame("rate", q, events, "pairwise", "medium")
    if (
        len(events) == 3
        and len(re.findall(_EACH, text, re.I)) == 2
        and match(r"\b(?:per|each|every|daily|a day|a week|a month|an hour)\b", body)
        and match(r"\b(?:for|over|in) \d+", text)
        and not match(
            r"\b(?:more|less|other|and|except|lost|gave|sold|before|after|remain|buy|spend|left)\b",
            body,
        )
    ):
        return Frame("rate", q, events, "multiply", "medium")


def rate(frame):
    values = [e.value for e in frame.events]
    if frame.target == "pairwise":
        x, y, z, w = values
        v = x * y + z * w
        expr = f"{show(x)} × {show(y)} + {show(z)} × {show(w)}"
    elif frame.target == "divide":
        x, y = values
        if y > x:
            x, y = y, x
        if not y:
            return
        v = x / y
        expr = f"{show(x)} ÷ {show(y)}"
    else:
        v = F(1)
        for x in values:
            v *= x
        expr = " × ".join(map(show, values))
    return frame.result(v, [expr + " = " + show(v)])


def chinese(text):
    # Conservative conversion of common Chinese event clauses to the same inventory IR.
    if not match("多少|几[个只本支张盒颗块元枚瓶袋人辆件双套]|总价|合计", text):
        return
    s = (
        text.replace("，", ", ")
        .replace("。", ". ")
        .replace("；", "; ")
        .replace("？", "?")
    )
    s = re.sub(r"(?<=\d)\s*元", lambda m: "元", s)
    qstart = max(s.rfind(". "), s.rfind(", "), s.rfind("; "))
    if qstart < 0:
        return
    body, ask = s[:qstart], s[qstart + 2 :]
    if "元" in body:
        ns = list(re.finditer(_NUM.replace("\\w", "a-zA-Z0-9"), body))
        ev = []
        for i, n in enumerate(ns):
            pre = (
                body[ns[i - 1].end() if i else 0 : n.start()]
                .split(", ")[-1]
                .split(". ")[-1]
            )
            post = (
                body[n.end() : ns[i + 1].start() if i + 1 < len(ns) else None]
                .split(", ")[0]
                .split(". ")[0]
            )
            if post.startswith("元") or pre.endswith("¥"):
                scope = (
                    "order"
                    if match("整单|一共|一次|总共|固定|整笔|每单", pre + post)
                    else "unit"
                    if match("每|单价|一件|一个|一张|一本|各", pre + post)
                    else "order"
                )
                ev.append(
                    Event(
                        "price",
                        pre + n[0] + post,
                        F(n[0]) * (-1 if match("优惠|减免|减去|折扣|返还", pre) else 1),
                        item="元",
                        scope=scope,
                    )
                )
            else:
                ev.append(Event("count", pre + n[0] + post, F(n[0]), item=post[:1]))
        if sum(e.op == "count" for e in ev) == 1 and any(e.scope == "unit" for e in ev):
            return cost(Frame("price", ask, ev, "extended"))
        return
    speakers = list(
        dict.fromkeys(
            re.findall(r"小[\u4e00-\u9fff]|阿[\u4e00-\u9fff]|[甲乙丙丁]|[A-Z][a-z]*", s)
        )
    )
    aliases = ["Rina", "Toby", "Nora", "Yuri", "Jon", "Lina"]
    if not speakers or len(speakers) > len(aliases):
        return
    for a, b in zip(speakers, aliases):
        body = body.replace(a, " " + b + " ")
        ask = ask.replace(a, " " + b + " ")
    events = []
    owner = ""
    last_item = ""
    for l in re.split(r"[,;]|\.(?!\d)", body):
        num = match(r"\d+(?:\.\d+)?", l)
        people = mentions([a.lower() for a in aliases], l)
        if people:
            owner = people[0]
        if not owner or not num:
            continue
        other = people[1] if len(people) > 1 else ""
        tail = l[num.end() :].strip()
        noun = re.match(
            r"[个只本支张盒颗块枚瓶袋人辆件双套棵条枝]?([\u4e00-\u9fff]+)", tail
        )
        item = noun[1] if noun else last_item
        item = re.split(r"给|送给|还给|转给|剩|后|了", item)[0] or last_item or "物品"
        last_item = item
        op = "snapshot"
        v = F(num[0])
        if "比" in l and other:
            op = "difference"
            if "少" in l:
                v = -v
        elif "倍" in l and other:
            op = "ratio"
            item = events[-1].item if events else item
        elif match("收到|得到|捡到|买|增加|拿回|获得|又有|借到|从.+拿", l):
            op = "in"
        elif match("送|给|借出|用掉|卖|拿走|转|丢|吃|花掉|损失", l):
            op = "out"
        events.append(Event(op, l.strip(), v, owner, other, item))
    if len(events) < 2:
        return
    requested = mentions([a.lower() for a in aliases], ask)
    if not requested:
        requested = [owner]
    scope = "initial" if match("原来|起初|最初|开始|之前", ask) else "final"
    if (
        len(requested) == 2
        and match("差|多|少几|比", ask)
        and not match("总共|一共|合计", ask)
    ):
        scope += ":distance"
    elif match("总共|一共|合计|加起|共计|共有", ask) and (
        "两人" in ask or "他们" in ask or len(requested) > 1
    ):
        scope += ":sum"
        if len(requested) == 1:
            requested = list(dict.fromkeys(e.owner for e in events))
    focus = list(dict.fromkeys(e.item for e in events if e.item in ask)) or [
        events[-1].item
    ]
    result = inventory((Frame("inventory", ask, events, scope), requested, focus))
    if result:
        import json

        ss = json.dumps(result, ensure_ascii=False)
        for a, b in zip(speakers, aliases):
            ss = ss.replace(b, a).replace(b.lower(), a)
        return json.loads(ss)


def read(text):
    """Return the answer and a normalized, inspectable trace. Unknown requests abstain."""
    if not isinstance(text, str) or len(text) > 1800 or not text.strip():
        return
    try:
        if re.search("[一-鿿]", text):
            return chinese(text)
        inp = narrative(text)
        if not inp:
            return
        body, q = inp
        for reader in (dimensional, ledger):
            answer = reader(body, q)
            if answer:
                return answer
        frame = price_frame(body, q)
        if frame:
            result = cost(frame)
            if result:
                return result
        frame = rate_frame(body, q)
        if frame:
            result = rate(frame)
            if result:
                return result
        parsed = stock_frame(body, q)
        if parsed:
            return inventory(parsed)
    except (ValueError, ArithmeticError, IndexError, OverflowError):
        return None


# --- Dimensional quantities. Build a graph of quantities with unit-denominators.
# Dollar amounts and non-monetary amounts share the same representation.
@dataclass
class Span:
    value: F
    item: str
    left: str
    right: str
    source: str
    part: int

    def event(self, op="count", scope=""):
        return Event(op, self.source, self.value, item=self.item, scope=scope)


_TRANS_TIME = set(
    "day minute hour week month year evening morning night afternoon second weekend".split()
)
_JOINED = r"\b(?:all|combined|overall|in total|altogether|together|across|once|single|entire|whole|jointly|flat|fixed|in all|as a group|one-time|per order|per purchase|per group|per transaction)\b"
_DIST = r"\b(?:per|every|each|apiece|individually|for 1|times a|an hour|a person|a day|a week|a month|a night|a year|weekly|daily|hourly)\b"
_SHARE = r"\b(?:shar(?:e|es|ed|ing)|split(?:s|ting)?|distribut(?:e|ed|es|ing)|divid(?:e|ed|es|ing)|equally|evenly|allocate[sd]?)\b"
_EXTRA = r"\b(?:extra|additional|reserve[sd]?|spares?|bonus|vacant|left over|unused|set aside|kept aside|another)\b"
_DENOM_SKIP = set(
    "the to in has had at and cost costs bought goes total for more then only of among each per from used with or into between this every as extra own whose are were was which separate additional equal same spare remaining special a an many entire all on original us however".split()
)


def label(t):
    words = re.findall(r"[a-z]+", t.lower().strip(" -"))
    for w in words[:3]:
        if w in (
            "separate",
            "spare",
            "extra",
            "equal",
            "additional",
            "different",
            "regular",
            "remaining",
            "full",
            "large",
            "small",
            "tiny",
            "new",
            "red",
            "blue",
            "green",
            "old",
            "black",
            "white",
            "fresh",
            "other",
            "identical",
            "art",
            "total",
        ):
            continue
        if w in _DENOM_SKIP:
            return ""
        return unit(w)
    return ""


def spans(body):
    s = body.lower()
    # A hyphenated attributive count expresses an inner dimension.
    s = re.sub(r"\b(\d+) (\d+)-(\w+) (\w+)", r"\1 \4 containing \2 \3 each", s)
    s = re.sub(
        r"\b(\d+) pairs? of (?:spare )?",
        lambda m: "extra " + str(2 * int(m[1])) + " ",
        s,
    )
    s = re.sub(r"\bboth (?:of )?(?:the )?", "2 ", s)
    s = re.sub(
        r"\b(?:1|a) (?:single )?(?=[a-z-]* ?(?:coupon|fee|discount|charge|surcharge|waiver)\b)",
        " ",
        s,
    )
    s = re.sub(r"\b1 (?=[$£¥€])", " ", s)
    s = re.sub(r"(?<=\d)-(?=[a-z])", " ", s)
    s = re.sub(
        r"\b(?:covered|covers|covering|across|for) (?:all|the whole group of) \d+\b",
        "for the whole group",
        s,
    )
    s = re.sub(
        r"\b(?:(?:1|a) )?group of (\d+) (?=(?:paid|owed|went|bought|needed|pay|owes|pays|spent))",
        r"\1 people ",
        s,
    )
    s = re.sub(
        r"\b(\d+) (?:US )?(?:dollars?|euros?|pounds?|yuan|bucks?)\b",
        r"$\1",
        s,
        flags=re.I,
    )
    s = re.sub(r"(?<=[0-9])\.(?=\s|$)|(?<![0-9])\.|[;!?]", ";", s)
    out = []
    parts = s.split(";")
    for i, clause in enumerate(parts):
        nums = list(re.finditer(_NUM, clause))
        for j, n in enumerate(nums):
            l = clause[nums[j - 1].end() if j else 0 : n.start()]
            r = clause[n.end() : nums[j + 1].start() if j + 1 < len(nums) else None]
            item = "money" if match(r"[$£€¥]\s*$", l) else label(r)
            if item == "":
                continue
            out.append(Span(F(n[0]), item, l, r, clause.strip(), i))
    return out


def factors(cost, counts):
    # Look for named dimensions on the right, and explicit preposed scope on the left.
    post = re.split(
        r"\b(?:plus|but|and (?!the same|also per)|with a|however)\b|,", cost.right
    )[0].strip()
    pre = re.split(r"\b(?:plus|and|but|with|however)\b|,", cost.left)[-1].strip()
    if match(r"\b(?:ordered|bought|at|paid|costs?|charges?)\b", pre) and not match(
        r"\b(?:each|per|every)\b", pre
    ):
        pre = ""
    context = pre + " " + post
    denominators = set()
    for a in re.finditer(
        r"\b(?:per|for each|for every|each|every|a|an)\s+(?:(?:of|the|their|our|your|its|one)\s+)*([a-z]+)\b",
        context,
    ):
        key = unit(a[1])
        if key in counts:
            denominators.add(key)
    for x in counts:
        if re.search(
            r"\b" + re.escape(x) + r"s? (?:are|is|costs?|sell for|run) [$£¥€]?\s*$", pre
        ):
            denominators.add(x)
    if denominators:
        return sorted(denominators)
    if match(_JOINED, context):
        return []
    if re.search(r"\b(?:per|each|every|apiece|for 1)\b", context) or re.search(
        r"\b(?:at|a person|a ticket|an hour) [$£¥€]?$", context.strip()
    ):
        return list(counts) if len(counts) == 1 else None
    return None


def tariff(ss, q):
    counts = {s.item: s.value for s in ss if s.item != "money"}
    prices = [x for x in ss if x.item == "money"]
    if not prices or not counts or len(counts) + len(prices) != len(ss):
        return
    if not match(
        r"how much|\b(?:total|costs?|pay|dollars?|bill|earn|charged|spent|money|worth|price|revenue|take in|fee|owe)\b",
        q,
    ):
        return
    if match(
        r"\b(?:remaining|balance|profit|left|change|how much more|how much less|need to save|cost per|pay per|how many (?!dollars?))\b",
        q,
    ):
        return
    if len(counts) == 1 and len(prices) == 1:
        return
    if not any(match(_DIST, s.source) for s in ss):
        return
    facts = [s.event() for s in ss if s.item != "money"]
    total = F(0)
    trace = []
    used = set()
    for j, p in enumerate(prices):
        idx = ss.index(p)
        scope = factors(p, counts)
        # A denominator may include its own cardinality, e.g. "per each of the N ...".
        if (
            idx + 1 < len(ss)
            and ss[idx + 1].item != "money"
            and ss[idx + 1].part == p.part
            and match(
                r"(?:each|every) (?:of )?(?:(?:the|their|our|your|my|its) )?$", p.right
            )
        ):
            scope = list(dict.fromkeys((scope or []) + [ss[idx + 1].item]))
        if (
            not scope
            and idx
            and ss[idx - 1].item != "money"
            and match(r"\b(?:each|every)\b", p.left)
            and not match(_JOINED, p.right)
        ):
            scope = [ss[idx - 1].item]
        if scope is None:
            if (
                idx
                and ss[idx - 1].item != "money"
                and match(r"\b(?:at|each|per|every|apiece|bought|costs?)\b", p.left)
                and not match(_FEE, p.left + p.right)
            ):
                scope = [ss[idx - 1].item]
            elif match(_FEE, p.left + p.right):
                scope = []
            else:
                return
        pre = re.split(r"\b(?:and|plus|but|with)\b|,", p.left)[-1]
        post = re.split(r"\b(?:and|plus|but|with)\b|,", p.right)[0]
        v = p.value * (
            -1
            if match(
                r"\b(?:off|discount|coupon|rebate|deduct(?:s|ed)?|refund(?:ed)?|save[ds]?|subtract(?:ed|s)?)\b",
                pre + " " + post,
            )
            else 1
        )
        if len(scope) > 1 and match(r"\b(?:same|or|both)\b", p.right):
            factor = sum(counts[x] for x in scope)
            op = " + "
        else:
            factor = F(1)
            op = " × "
            for x in scope:
                factor *= counts[x]
        used.update(scope)
        facts.append(
            p.event("deduction" if v < 0 else "price", op.join(scope) or "order")
        )
        trace.append(
            f"{show(v)} × ({op.join(show(counts[x]) for x in scope) or '1'}) = {show(v * factor)}"
        )
        total += v * factor
    if not used or set(counts) - used or total < 0:
        return
    return Frame("price", q, facts).result(total, trace + ["合计 " + show(total)])


def dimensional(body, q):
    if len(body) > 300 or match(
        r"\b(?:percentage|percent|average|more than|less than|fewer|twice as many|times as many|half|multiple of|profit|each had|each owned|each started)\b",
        body,
    ):
        return
    raw = spans(body)
    if not 2 <= len(raw) <= 8:
        return
    if any(s.item == "money" for s in raw):
        return tariff(raw, q)
    if not match(_DIST + "|" + _SHARE + "|" + _JOINED + "|" + _EXTRA, body):
        return
    if match(
        r"\b(?:gave|gives?|ate|lost|took away|more than|times as|times more|to start|originally|difference|fewer)\b",
        body + " " + q,
    ):
        return
    if not match(
        r"\b(?:how many|how much|what was|what is|calculate|what number)\b", q
    ):
        return
    goalwords = {unit(w) for w in re.findall("[a-z]+", q.lower())}
    facts = [v.event() for v in raw]
    frame = Frame("rate", q, facts)

    def endpoint(value, trace):
        return frame.result(value, trace + ["结果 " + show(value)])

    def product(xs):
        v = F(1)
        for x in xs:
            v *= x.value
        return v

    def join(xs):
        return " × ".join(f"{show(x.value)} {x.item}" for x in xs)

    # Allocation: find the shared substance from the question, not the nearest number.
    if (
        match(_SHARE, body)
        and match(r"\b(?:evenly|equally|among|between|shares?)\b", body + " " + q)
        and not match(r"\b(?:equal groups?|equal teams?)\b", body)
    ):
        denom = next(
            (
                x
                for x in raw
                if match(r"(?:among|between|to) (?:the )?$", x.left)
                or match(
                    r"^[ -]*\w+\s+(?:evenly |equally )?(?:split|shared|divided|distributed)",
                    x.right,
                )
            ),
            None,
        )
        if not denom or not denom.value:
            return
        substance = [x for x in raw if x != denom and x.item in goalwords]
        if len(substance) != 1:
            substance = [x for x in raw if x != denom and match(_SHARE, x.source)]
        if not substance:
            return
        target = substance[-1]
        if len(substance) > 1 and len(raw) > 3:
            return
        quantities = [target]
        if not match(
            r"\b(?:altogether|in total|total of|combined|in all)\b", target.source
        ) and (
            match(_DIST, target.source)
            or match(
                r"\b(?:contents?|containing|holds?|capacity|bags?|boxes?|packs?|packets?|crates?|cartons?)\b",
                target.source,
            )
        ):
            quantities = [x for x in raw if x != denom and x.part == target.part]
        v = product(quantities)
        if match(
            r"\b(?:together|combined|in total|altogether|between them|in all)\b", q
        ) and not match(r"\b(?:each|per)\b", q):
            return endpoint(v, [join(quantities)])
        facts[raw.index(denom)].scope = "recipients"
        return endpoint(
            v / denom.value,
            [join(quantities) + " ÷ " + show(denom.value) + " " + denom.item],
        )
    if not match(_DIST + "|" + _JOINED, body):
        return
    if len(raw) > 5:
        return
    target = [x for x in raw if x.item in goalwords]
    if not target:
        target = [
            x
            for x in raw
            if x.item not in _TRANS_TIME and match(_DIST + "|" + _JOINED, x.source)
        ]
    if not target:
        return
    tgt = target[0].item
    if len({x.item for x in target}) > 1:
        ordered = sorted(
            target,
            key=lambda x: q.lower().find(x.item) if x.item in q.lower() else len(q),
        )
        tgt = ordered[0].item
    target = [x for x in raw if x.item == tgt]
    # Distinguish a participant's actions from the schedule on offer.
    if len(target) > 1 and any(
        match(
            r"\b(?:attend\w*|went to|chose|join\w*|participat\w*|visited)\b", x.source
        )
        for x in target
    ):
        target = [
            x
            for x in target
            if match(
                r"\b(?:attend\w*|went to|chose|join\w*|participat\w*|visited)\b",
                x.source,
            )
        ]
    if not target:
        return
    counts = {x.item: x for x in raw if x.item != tgt}
    if not counts:
        return
    # The stock of an inner unit depends on how many outer containers there are.
    parent = {}
    for left, right in zip(raw, raw[1:]):
        if left.part != right.part:
            continue
        if match(
            r"^\s*\w+\s+(?:of|containing|holding|each with|each holding)\s*$",
            left.right,
        ) and not match(r"\b(?:in total|combined|altogether)\b", right.right):
            parent[right.item] = left.item
    total = F(0)
    trace = []
    bound = False
    for t in target:
        local = (
            t.source
            if sum(x.part == t.part and x.item == t.item for x in raw) == 1
            else t.left + " " + t.right
        )
        extras = match(_EXTRA, local)
        if extras and not match(
            r"\b(?:spare|spares|extras?|including|include|set aside|reserve|needed?|need|added)\b",
            q,
        ):
            continue
        operands = [t]
        dims = []
        scope = factors(t, {k: x.value for k, x in counts.items()})
        if scope:
            dims.extend(scope)
        for u in counts:
            if match(
                r"\b(?:each|every|per|a|an)\s+(?:of (?:the |these )?(?:\d+ )?)?"
                + re.escape(u)
                + r"(?:s|es)?\b",
                local,
            ):
                dims.append(u)
            if match(
                r"\beach (?:of )?(?:the )?\d+ " + re.escape(u) + r"(?:s|es)?\b", local
            ):
                dims.append(u)
            if u in _TRANS_TIME and match(
                r"\b(?:for|on|during|in) (?:the )?(?:first|second|third|last|1|a|single|same|one) "
                + re.escape(u)
                + r"\b|\b"
                + re.escape(u)
                + r" \d+\b",
                q,
            ):
                dims = [d for d in dims if d != u]
        if not dims and t.item in parent:
            dims = [parent[t.item]]
        if (
            not dims
            and match(r"\b(?:each|every|apiece)\b", local)
            and not match(_JOINED, local)
        ):
            available = [x.item for x in counts.values() if x.part == t.part]
            if len(available) == 1:
                dims = available
            elif len(counts) == 1:
                dims = list(counts)
        if match(
            r"\b(?:in total|altogether|combined|for the (?:entire|whole)|in all|total of)\b",
            local,
        ):
            dims = []
        for d in list(dims):
            while d in parent and parent[d] not in dims:
                d = parent[d]
                dims.append(d)
        for d in dict.fromkeys(dims):
            if d in counts:
                operands.append(counts[d])
        if len(operands) > 1 or match(
            r"\b(?:combined|in total|altogether|for the whole|in all|total of)\b", local
        ):
            bound = True
        facts[raw.index(t)].scope = " × ".join(x.item for x in operands[1:]) or "whole"
        v = product(operands)
        total += v
        trace.append(join(operands) + " = " + show(v))
    if not bound or not trace:
        return
    if any(match(r"\b(?:per|each)\b", q) and k in goalwords for k in counts):
        return
    return endpoint(total, trace)


def ledger(body, q):
    """Resolve coordinated owners, anaphora and partitive quantities before elimination."""
    if match(
        r"[$£€¥%]|\b(?:each day|every|weeks?|per day|months?|hours?|hours? per|dollars?|times)\b",
        body,
    ):
        return
    names = actors(body, q)
    if len(names) > 5 or not names:
        return
    a = r"([A-Z][a-z]+)"
    story = re.sub(
        r"\b([A-Z][a-z]+) (?:then|subsequently|later) (?!had |has )", r"\1 ", body
    )
    # A predicate can take the entire group as a distributed subject.
    distributed = re.search(
        r"^(?:Before )?([A-Z][a-z]+) and ([A-Z][a-z]+) each (\w+) (a|an|\d+) (\w+)[^,]*, (?:they|the pair) (?:had|held|owned) (\d+) and (\d+) (\w+) respectively",
        story,
    )
    if distributed:
        x, y, verb, n, _, u, v, w = distributed.groups()
        n = "1" if n in ("a", "an") else n
        story = story.replace(
            distributed[0], f"{x} has {u} {w}. {y} has {v} {w}. Each {verb} {n} {w}"
        )
    # Possessive cardinalities usually denote a prior balance. Convert those
    # balances to explicit snapshots while preserving the direction of the verb.
    source = re.search(
        r"([A-Z][a-z]+) (received|took|borrowed|got) (\d+) (\w+) from ([A-Z][a-z]+)'s (\d+)",
        story,
    )
    if source:
        x, action, n, it, y, opening = source.groups()
        story = story.replace(
            source[0], f"{y} had {opening} {it}. {x} {action} {n} {it} from {y}"
        )
        story = re.sub(
            r"\b(returned|gave back|sent back) (\d+) of (?:those|these|the) (?:\d+|\w+)",
            lambda m: f"{x} returned {m[2]} {it} to {y}",
            story,
        )
    comp = re.search(
        r"([A-Z][a-z]+)'s [a-z ]*?(exceeded|surpassed|outnumbered|was below|trailed) ([A-Z][a-z]+)'s (\d+) by (\d+)",
        story,
    )
    if comp:
        x, action, y, n, delta = comp.groups()
        diff = "more" if action in ("exceeded", "surpassed", "outnumbered") else "fewer"
        story = story.replace(
            comp[0], f"{y} has {n} items. {x} has {delta} {diff} items than {y}"
        )
    story = re.sub(
        r"(\d+) of ([A-Z][a-z]+)'s (\w+) (?:changed hands|went|were given|was given|were passed) to ([A-Z][a-z]+)",
        r"\2 gave \1 \3 to \4",
        story,
    )
    requested = mentions(names, q)
    # An explicit aggregate amount plus a member contribution defines the complement.
    joint = re.search(
        a
        + r" and "
        + a
        + r" (?:together )?(?:[a-z]+ ){1,3}(\d+) [a-z -]+(?:in total|together|between them|combined|altogether)",
        body,
    )
    if joint:
        x, y = joint[1].lower(), joint[2].lower()
        sub = re.search(a + r" (?:[a-z]+ ){1,3}(\d+)", body[joint.end() :])
        if sub and sub[1].lower() in {x, y}:
            events = [
                Event("joint", joint[0], F(joint[3]), x, y, "item"),
                Event("snapshot", sub[0], F(sub[2]), sub[1].lower(), item="item"),
            ]
            return inventory(
                (Frame("inventory", q, events, "final"), requested or [x, y], ["item"])
            )
    part = re.search(
        r"\b(\d+) of (?:the )?(\d+) (\w+) [a-z ]*?"
        + a
        + r" and "
        + a
        + r" (?:[a-z]+ )?"
        + a
        + r"'s",
        body,
    )
    if part and requested:
        x, y = part[4].lower(), part[5].lower()
        events = [
            Event("joint", part[0], F(part[2]), x, y, part[3]),
            Event("snapshot", part[0], F(part[1]), part[6].lower(), item=part[3]),
        ]
        return inventory((Frame("inventory", q, events, "final"), requested, [part[3]]))
    # Distinguish an amount owned by a group from one owned by every member.
    head = re.search(a + r" and " + a + r" each (?:[a-z]+ ){1,3}(\d+) (\w+)", body)
    if head and match(
        r"\b(?:had|owned|got|start(?:ed)?|held|have|kept|bought|began)\b", head[0]
    ):
        story = story.replace(
            head[0],
            f"{head[1]} has {head[3]} {head[4]}. {head[2]} has {head[3]} {head[4]}",
        )
        if not requested and match(r"\b(?:she|he|her|him)\b", q):
            antecedent = re.search(r"from |of ", story[story.index(".") + 1 :])
            if antecedent:
                holders = re.findall(r"\b([A-Z][a-z]+)'s\b", story)
                if holders:
                    q += " " + holders[-1]
    pair = re.search(
        a + r" and " + a + r" (?:[a-z]+ ){1,3}(\d+) and (\d+) (\w+) respectively", story
    )
    if pair:
        story = story.replace(
            pair[0],
            f"{pair[1]} has {pair[3]} {pair[5]}. {pair[2]} has {pair[4]} {pair[5]}",
        )
    # An outgoing amount may already include a snapshot, e.g. “three of my eight”.
    outgoing = re.search(
        a + r" (\w+) (\d+) of (?:his|her|their)(?: own)? (\d+) (\w+)", story
    )
    if outgoing and match(_NEG, outgoing[2]):
        story = story.replace(
            outgoing[0],
            f"{outgoing[1]} has {outgoing[4]} {outgoing[5]}. {outgoing[1]} {outgoing[2]} {outgoing[3]} {outgoing[5]}",
        )
    supply = re.search(
        a
        + r" (\w+) ((?:(?:him|her|them) )?\d+)[^.,]*? from (?:his|her|their) (?:own )?(?:\w+ )?of (\d+)",
        story,
    )
    if supply and (match(_NEG, supply[2]) or match("took", supply[2])):
        subject = supply[1]
        to = next((k.title() for k in names if k != subject.lower()), "")
        verb = supply[2]
        amount = supply[3].split()[-1]
        if to and (
            match(r"\b(?:him|her|them)\b", supply[3])
            or ("to " + to in story and match(r"\badded\b", story))
        ):
            story = story.replace(
                supply[0], f"{subject} has {supply[4]}. {subject} gives {to} {amount}"
            )
    # Interpreting relative time: events subordinated by "after" or "once" precede
    # the observed final balance, irrespective of clause order.
    final = re.search(
        a
        + r" ((?:was left with|has|had|ended up with|ends with|is left with) \d+[^.,]*?) (?:once|after) (?:s?he |they )?(?:had )?(.+)",
        story,
    )
    if final:
        story = story.replace(
            final[0],
            final[1] + " " + final[3].strip(" .") + ". " + final[1] + " " + final[2],
        )
    prev = re.search(
        r"\b([A-Z][a-z]+), who (?:already )?(?:had|has)(?: [a-z]+)? (\d+)", story
    )
    if prev:
        story = prev[1] + " has " + prev[2] + ". " + story.replace(prev[0], prev[1])
    # An external actor withdrawing from an owner is a debit to that owner.
    story = re.sub(
        r"(?i:\b(?:the|a|an) [a-z]+ (?:took|removed|takes?|stole|withdrew) )(\d+) (?:from |of )"
        + a
        + r"'s\b[^,.]*",
        lambda m: f"{m[2]} lost {m[1]}",
        story,
    )
    # Group-level movements affect the group sum, never an arbitrary member.
    combined = match(_TOTAL + "|" + r"\b(?:average|mean|they|their|the two|both)\b", q)
    group_delta = F(0)
    group_notes = []
    if combined and len(names) >= 2:
        clauses_out = []
        for line in re.split(r"\s*(?:[.;]|,\s*then)\s*", story):
            number = match(_NUM, line)
            if not number:
                continue
            if match(
                r"\b(?:the pair|the group|their collection|their total|joint account|their pile|the two of them|both of them)\b",
                line,
            ):
                sign = (
                    -1
                    if match(
                        r"\b(?:took|subtracted|removed|withdrew|lost|used)\b", line
                    )
                    else 1
                )
                group_delta += F(number[0]) * sign
                group_notes.append(
                    Event("group_delta", line, F(number[0]) * sign, "group")
                )
                continue
            if match(r"^each\s+\w+", line) and match(
                r"\b(?:put|threw|spent|tossed|lost|gave|ate|used|bought|received|earned|got)\b",
                line,
            ):
                sign = 1 if match(r"\b(?:bought|received|earned|got)\b", line) else -1
                group_delta += F(number[0]) * sign * len(names)
                group_notes.append(
                    Event(
                        "group_delta",
                        line,
                        F(number[0]) * sign,
                        "group",
                        scope="per person",
                    )
                )
                continue
            clauses_out.append(line)
        if group_notes:
            story = ". ".join(clauses_out)
    if story == body:
        return
    if match(r"\bthe \d+\b", q) and combined:
        q = "How many do they have in total"
    story = re.sub(r"\b([A-Z][a-z]+) then ", r"\1 ", story)
    story = re.sub(r"\b(?:his|her|their) own to\b", "them to", story)
    group_query = "How many do they have together" if group_notes else q
    model = stock_frame(story, group_query)
    if not model:
        return
    # Resolve elided units using the only named product in the active discourse.
    result = inventory(model)
    if not result:
        return
    if group_notes:
        before = F(result["answer"])
        v = before + group_delta
        if v < 0:
            return
        result["facts"].extend(e.as_dict() for e in group_notes)
        result["steps"].append(f"{show(before)} + ({show(group_delta)}) = {show(v)}")
        if match(r"\b(?:average|mean|per person)\b", q):
            result["steps"].append(f"{show(v)} ÷ {len(names)} = {show(v / len(names))}")
            v /= len(names)
        result["answer"] = show(v)
    result["original"] = body
    return result
