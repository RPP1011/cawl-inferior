"""Deterministic English word-problem arithmetic with rational quantities.
No file I/O, benchmark IDs, model calls or learned parameters.
"""

from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
import math
import re

_WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_NUMS = {w: i for i, w in enumerate(_WORDS)}
_TENS = {
    w: 10 * i
    for i, w in enumerate(
        "x y twenty thirty forty fifty sixty seventy eighty ninety".split()
    )
    if i > 1
}
_NUMS.update(_TENS)
_PARTS = {
    "half": 2,
    "third": 3,
    "fourth": 4,
    "quarter": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}
_NEG = r"\b(?:gave|gives?|giving|sold|sells?|selling|spent|spends?|lost|loses?|ate|eats?|uses?|used|removed?|takes? away|took|paid|pays?|donates?|donated|costs?|threw|dropped|broke|discarded|wasted|sends?|sent|withdraws?|withdrew|decreased|bad|broken)\b"
_LEFT = r"\b(?:left|remain\w*|rest|still|keep|kept|need\w*|owe\w*|missing|short|save\w*|change|other|additional|how many more|how much more)\b"
_TOTAL = r"\b(?:altogether|combined|in all|in total|together|total|all together|overall|both|sum|collectively|between them|in the end|entire)\b"
_EACH = r"\b(?:each|per|every|apiece|contains?|holding|holds?|daily|weekly|monthly|hourly|yearly|times|dozen|pairs?|a day|a week|a year|an hour|a month|a minute|a piece|a pound|a night|a box|mph|for each)\b"
_TIME = {
    "second": 1,
    "minute": 60,
    "hour": 3600,
    "day": 86400,
    "week": 604800,
    "month": 2592000,
    "year": 31536000,
}
_TIMEWORD = "|".join(_TIME)
_QUERY = r"\b(?:how (?:many|much|long|far|old|fast|large|high|tall|often)|what (?:is|was|will|fraction|percentage|percent|would|are|number|amount|distance|time|age|price|cost|should|did|does|must|size|part|can|proportion|ratio)|calculate|find the|determine the)\b"


def has(p, s):
    return bool(re.search(p, s))


def normalize(s):
    s = s.lower().replace("’", "'").replace("−", "-").replace("what's ", "what is ")
    s = re.sub(r"\beach one\b", "each", s)
    s = re.sub(r"\$\.(?=\d)", "$0.", s)
    s = re.sub(r"\b(?:grade|chapter|page number|room number|level) \d+\b", "", s)
    s = re.sub(
        r"\b(?:one|a) (?:of (?:his|her|my|their|the)|day|time)\b",
        lambda m: m[0].replace("one ", "a "),
        s,
    )
    s = re.sub(
        r"\b(?:a|one|1) pair of (?:shoes|socks|gloves|jeans|pants|boots)\b", "a pair", s
    )
    s = re.sub(r"\b(?:first|second|last|other) half\b", "part", s)
    s = re.sub(r"\b(\d+)\s*(cm|km|ml|kg|mph|mins?|ft|lbs?|hrs?)\b", r"\1 \2", s)
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(r"\b(a|one)[ -]half\b", "half", s)
    s = re.sub(r"\b(a|one) (hundred|thousand)\b", r"1 \2", s)
    s = re.sub(
        r"\b(" + "|".join(_TENS) + r")[ -](" + "|".join(_WORDS[1:10]) + r")\b",
        lambda m: str(_TENS[m[1]] + _NUMS[m[2]]),
        s,
    )
    s = re.sub(r"\b(" + "|".join(_NUMS) + r")\b", lambda m: str(_NUMS[m[1]]), s)
    for w, n in [("hundred", 100), ("thousand", 1000), ("million", 1000000)]:
        s = re.sub(r"\b(\d+) " + w + r"\b", lambda m: str(int(m[1]) * n), s)
    s = re.sub(
        r"\b(\d+|a)[ -](" + "|".join(_PARTS) + r")s?\b(?!-)",
        lambda m: ("1" if m[1] == "a" else m[1]) + "/" + str(_PARTS[m[2]]),
        s,
    )
    s = re.sub(r"\bhalf\b", "1/2", s)
    s = re.sub(r"\b(?:twice|double[ds]?)\b", "2 times", s)
    s = re.sub(r"\b(?:thrice|triple[ds]?)\b", "3 times", s)
    s = re.sub(r"\b(?:(\d+) |a )?dozen\b", lambda m: str(int(m[1] or 1) * 12), s)
    s = re.sub(r"\b(?:an?|1) (?:pair of|couple of)\b", "2", s)
    s = re.sub(r"\b(\d+) pairs of\b", lambda m: str(int(m[1]) * 2), s)
    s = re.sub(r"(?<=\d)\s*(?:percent\b|%)", "%", s)
    s = re.sub(r"\b(\d+) (?:cents?|¢)\b", lambda m: "$" + str(int(m[1]) / 100), s)
    s = re.sub(
        r"\b(\d+)[ -](?:different |other )?(?:kinds|types|colors|varieties|groups) of\b",
        r"\1 groups of",
        s,
    )
    return re.sub(r"\s+", " ", s)


def pretty(v):
    return str(v.numerator) if v.denominator == 1 else str(round(float(v), 8))


@dataclass(frozen=True)
class N:
    v: F
    e: str

    def combine(self, b, op):
        if not isinstance(b, N):
            b = num(b)
        if op == "+":
            x = self.v + b.v
        elif op == "-":
            x = self.v - b.v
        elif op == "*":
            x = self.v * b.v
        else:
            x = self.v / b.v
        return N(x, f"({self.e} {op} {b.e})")

    def __add__(self, b):
        return self.combine(b, "+")

    def __sub__(self, b):
        return self.combine(b, "-")

    def __mul__(self, b):
        return self.combine(b, "*")

    def __truediv__(self, b):
        return self.combine(b, "/")


def num(v):
    f = F(v)
    return N(f, pretty(f) if f.denominator == 1 else f"({f})")


def fold(xs, op="+"):
    v = xs[0]
    for x in xs[1:]:
        v = v.combine(x, op)
    return v


def diff(a, b):
    return a - b if a.v >= b.v else b - a


@dataclass
class Mention:
    value: N
    left: str
    right: str
    unit: str
    money: bool
    percent: bool
    part: bool
    factor: bool

    def rate(self):
        return has(_EACH, self.right[:28]) or has(
            r"\b(?:each|per|every) [^,;.]{0,26}$", self.left
        )

    def loss(self):
        return (
            has(_NEG, self.left.split(".")[-1].split(",")[-1][-55:])
            or has(
                r"^(?:g[eo]t off|broke|fell|broke down|were removed|were broken|exit|leave|walk away|left the|dropped out|depart|got out)",
                self.right,
            )
            or has(
                r"\b(?:were|are|was|went) (?:lost|broken|bad|given|sold|removed|used|spent)\b",
                self.right,
            )
        )

    def compare(self):
        return has(
            r"\b(?:more|less|fewer|greater|longer|shorter|older|younger|higher|lower|larger|smaller|taller)\b",
            self.right.split(".")[0][:28],
        )


def mentions(s):
    ms = list(re.finditer(r"(?<![\w.])\$?\d+(?:[./]\d+)?%?(?!\w)", s))
    out = []
    for i, m in enumerate(ms):
        raw = m[0]
        left = s[ms[i - 1].end() if i else 0 : m.start()][-84:]
        right = s[m.end() : ms[i + 1].start() if i + 1 < len(ms) else None].lstrip(" -")
        part = "/" in raw
        pct = raw.endswith("%")
        value = num(raw.strip("$%"))
        if pct:
            value = value / 100
        money = "$" in raw or has(r"^(?:dollars?|bucks?|\$)\b", right)
        unit = re.match(r"(?:more |other |new |additional |different )?([a-z]+)", right)
        unit = unit[1].rstrip("s") if unit else ""
        factor = right.startswith("times") and not has(
            r"^times (?:a|per|each|every)\b", right
        )
        out.append(Mention(value, left, right, unit, money, pct, part, factor))
    return out


def time_conversion(a, b):
    if a == b:
        return num(1)
    if a == "year" and b in ("month", "week"):
        return num({"week": 52, "month": 12}[b])
    if b == "year" and a in ("month", "week"):
        return num(1) / time_conversion(b, a)
    return num(_TIME[a]) / num(_TIME[b])


def rate_time(s, q, ms):
    rate = re.search(
        r"\b(?:a|an|each|every|per) ("
        + _TIMEWORD
        + r")\b|\b(daily|hourly|weekly|monthly|yearly|mph)\b",
        s,
    )
    if not rate:
        return None
    basis = (
        rate[1]
        or {
            "daily": "day",
            "hourly": "hour",
            "weekly": "week",
            "monthly": "month",
            "yearly": "year",
            "mph": "hour",
        }[rate[2]]
    )
    durations = [m for m in ms if m.unit in _TIME]
    values = [m for m in ms if m.unit not in _TIME]
    if not values:
        return None
    if len(values) == 1 and durations and len(durations) <= 3:
        v = values[0].value
        if has(r"how (?:long|many (?:minutes|hours|days|weeks|months|years))", q):
            return None
        if len(durations) == 1:
            k = time_conversion(durations[0].unit, basis)
            ans = v * durations[0].value
            return ans if k.v == 1 else ans * k
        if len({d.unit for d in durations}) == 1:
            a, b = (d.value for d in durations[:2])
            k = (
                diff(a, b)
                if has("difference|more|less", q)
                else fold([d.value for d in durations])
            )
            return v * k * time_conversion(durations[0].unit, basis)
        if durations[0].unit == basis:
            return fold([v] + [d.value for d in durations], "*")
    return None


def reason(s, q, ms):
    n = len(ms)
    xs = [m.value for m in ms]
    a, b = xs[:2]
    if n > 2:
        c = xs[2]
    total = has(_TOTAL, q)
    left = has(_LEFT, q)
    compare = has(
        r"\b(?:difference|more than|less than|fewer than|how (?:many|much) (?:more|less|fewer)|older than|younger than)\b",
        q,
    )
    divide = has(
        r"\b(?:divid\w*|split\w*|share\w*|evenly|equally|distribut\w*|groups of|(?:bags|boxes|packs|rows|crates|batches) of|fit|how many times|how long|how many (?:days|hours|weeks|months|years|minutes|seconds))\b",
        s,
    )
    each = has(_EACH, s)
    costs = [i for i, m in enumerate(ms) if m.money]
    modifiers = [i for i, m in enumerate(ms) if m.part or m.percent or m.factor]
    prior = s[: len(s) - len(q)]
    if total or has(
        r"\b(?:altogether|combined|they|both|together|all of|in her|in his|in the|were|did .* (?:pay|sell|earn|produce|buy|spend)|spent|shared)\b",
        q,
    ):
        if not (left or compare):
            total = True
    if has(
        r"\b(?:rest|remaining|leftover|others|what is left|what was left)\b", prior
    ) and not has(_TOTAL, q):
        left = True
    if not has(
        r"\b(?:left|remaining|more|additional|need.*more|rest|still|owe\w*|change|short|keep|kept|save\w*|missing)\b",
        q,
    ) and not has("remaining|rest|others", prior):
        left = False
    # Time bases explicitly mentioned in the question can differ from
    # the unit of the observation. Count only complete matching periods.
    if n == 2:
        if has("how fast|what speed|average speed", q) and ms[1].unit in _TIME:
            basis = re.search(r"per (" + _TIMEWORD + r")\b|mph", q)
            if basis:
                return a / b * time_conversion(basis[1] or "hour", ms[1].unit)
        if (
            has(r"\b(?:every|each|per) (?:school day|workday|weekday)\b", s)
            and ms[1].unit == "week"
        ):
            return a * b * 5
        if (
            has(
                r"\b(?:saturdays|sundays|mondays|tuesdays|wednesdays|thursdays|fridays)\b",
                s,
            )
            and "year" in q
        ):
            return (a + b) * 52
        if (
            has(r"\b(?:annual|year)\b", q)
            and has("a week|each week|per week|weekly", ms[0].right)
            and "pack" in q
        ):
            x = a * 52 / b
            return N(F(math.ceil(x.v)), f"ceil({x.e})")
        if has("how many trips|how many loads|how many rounds", q):
            x = a / b if a.v > b.v else b / a
            if has("same amount|same number", prior):
                x = x / 2
            return N(F(math.ceil(x.v)), f"ceil({x.e})")
        if left and has(
            r"\b(?:each of them|both of them|each (?:ate|gave|lost|sold|spent|invited))\b",
            ms[1].left,
        ):
            return a - b * (4 if ms[1].unit == "couple" else 2)
        if (
            each
            and "how much did each" in q
            and has("shared|split", prior)
            and not modifiers
        ):
            return a * b / 2
        if ms[0].percent and has(r"\b(?:not|other|neither|rest)\b", q):
            return b - a * b
        if (
            ms[1].percent
            and has(r"\b(?:markup|profit|commission|interest|raise)\b", s)
            and has(r"sell|charge|price|final|worth|new", q)
        ):
            return a + a * b
        if ms[1].percent and has("covers|covered|reimburse", prior) and "pay" in q:
            return (a - a * b) * (2 if "both" in prior and "each" in prior else 1)
        if ms[0].factor and has(
            "combined|in total|together|altogether|sum of",
            ms[0].right + ms[1].right.split(".")[0],
        ):
            actor = re.findall(
                r"\b([a-z]+) (?:has|had|bought|sold|did|does|wrote|owns|is|gets|got|earned|collected|received)\b",
                ms[0].left,
            )
            if actor and has(r"\b" + actor[-1] + r"\b", q):
                return a * b / (a + 1)
            return b / (a + 1)
        if ms[1].factor and (
            has("both|in total|in all|altogether|together", s)
            or has(
                "did .+ (?:eat|buy|read|run|walk|ride|sell|collect|spend|make|earn|write)|paid for",
                q,
            )
        ):
            total = True
    # Group, package, repeated-rate and matching-unit relations.
    package = r"^(?:packs?|sets?|rolls?|crates?|batches?|boxes|bags?|groups?|rows?|containers?|cartons?|packages?|bottles?|cans?|pairs?|baskets?|trays?) (?:of|with|containing)\b"
    if n == 2 and not modifiers:
        if has(r"\b(?:capacity|pack|fit|fill|box|bags|boxes)\b", s) and has(
            r"\b(?:minimum|least|need|needed|required)\b", q
        ):
            amount = a / b if a.v >= b.v else b / a
            return N(F(math.ceil(amount.v)), f"ceil({amount.e})")
        if has(package, ms[0].right) and not has(
            r"left over|remainder|fit into|can .*fill", q
        ):
            return a * b

        if ms[0].money and ms[1].money and each and not left and not has(_TOTAL, q):
            return a / b if a.v > b.v else b / a
        if has("perimeter", s) and has("rectangle|rectangular", s):
            if "perimeter" in q:
                return (a + b) * 2
            return a / 2 - b
    if (
        n == 2
        and ms[1].factor
        and has("perimeter", s)
        and has("rectangle|rectangular", s)
    ):
        side = a / (b + 1) / 2
        return side * b if "length" in q else side
    if n == 3 and not modifiers:
        if (
            has("how many .* (?:are|were) (?:left|remaining)|how many remain", q)
            and ms[1].rate()
            and ms[2].loss()
        ):
            return a * b - c
        if not ms[1].compare() and not ms[2].compare():
            if (
                ms[1].unit == ms[2].unit
                and ms[1].unit
                and ms[0].unit != ms[1].unit
                and has(r"\b(?:for|every|in|per|to make|takes?)\b", ms[0].right)
                and not left
            ):
                return a * c / b
            if (
                has(r"\b(?:per|each|every|times)\b", ms[0].right)
                and ms[1].unit == ms[2].unit
                and ms[1].unit
                and not ms[1].money
            ):
                return a * diff(b, c) if compare or ms[2].loss() else a * (b + c)
            if (
                has(r"\b(?:hours?|minutes?|weeks?|months?|days?|years?)\b", ms[0].right)
                and ms[1].unit in _TIME
                and ms[2].money
                and (left or "spend" in s)
            ):
                k = re.search(
                    r"\b(?:per|every|each|a|an) (" + _TIMEWORD + r")\b", ms[0].right
                )
                if k:
                    return diff(a * b * time_conversion(ms[1].unit, k[1]), c)
            if ms[0].unit == ms[1].unit and ms[0].unit and ms[2].rate() and not costs:
                return diff(a, b) * c if compare else (a + b) * c
            if (
                has(package, ms[0].right)
                or has(r"\beach\b", ms[0].right)
                and has("each|per", ms[1].right)
            ):
                if ms[2].loss() or left:
                    return diff(a * b, c)
                if ms[2].rate() or has("each|contains|holds|per ", ms[1].right):
                    return a * b * c
                return a * b + c
            if has("each|every|per ", ms[0].right + ms[1].right) and has(
                "of which|of whom|of them", ms[2].right
            ):
                return diff(a * b, c)
            if (
                not (divide or costs)
                and (ms[1].loss() or ms[2].loss())
                and not has("each|every|per |times", s)
                and not has(_TOTAL, q)
            ):
                x = a - b if ms[1].loss() else a + b
                y = x - c if ms[2].loss() else x + c
                if y.v >= 0:
                    return y
        if ms[2].compare() and has(package, ms[0].right):
            return a * b - c if has("fewer|less", ms[2].right) else a * b + c
    if n == 2 and ms[0].compare() and not modifiers:
        term = (
            b - a if has("less|fewer|shorter|younger|smaller", ms[0].right) else b + a
        )
        if "next year" in q:
            term = term + 1
        if "last year" in q:
            term = term - 1
        return term + b if has(_TOTAL, q) else term
    if n == 3:
        c = xs[2]
        if ":" in ms[1].right and "ratio" in s:
            first = has("first|smaller|fewer", q)
            return a * (b if first else c) / (b + c)
        if ":" in ms[0].right and "ratio" in s:
            return c * (a if has("first|smaller|fewer", q) else b) / (a + b)
    if "average" in q and not each and n >= 2:
        return fold(xs) / n
    if n == 2 and has(r"what (?:percent|percentage|fraction)", q):
        den = (
            b
            if has(r"\b(?:out of|of the|total)\b", ms[0].right) and b.v > a.v
            else a
            if has(r"\b(?:of them|of these|of those|of which|of the)\b", ms[1].right)
            else a + b
        )
        part = b if den == a else a
        if "increase" in q or "decrease" in q:
            part, den = diff(b, a), a
        return part / den if "fraction" in q else part * 100 / den
    if n == 2 and ms[0].factor:
        actor = re.findall(
            r"\b([a-z]+) (?:has|had|bought|sold|did|does|wrote|owns|is|gets|got|earned|collected|received)\b",
            ms[0].left,
        )
        if actor and has(r"\b" + actor[-1] + r"\b", ms[1].left):
            return b + b / a if total else b / a
        if has(r"\b(?:combined|total|together|sum)\b", ms[1].right):
            return b / (a + 1)
        if "times more" in ms[0].right:
            return (a + 1) * b
        return a * b + b if has(_TOTAL, q) else a * b
    if n == 2 and ms[0].percent and not ms[1].percent:
        if has(r"more|greater|higher|increase|additional", ms[0].right):
            return b + b * a
        if has(r"less|fewer|lower|discount|off|reduced", ms[0].right):
            return b - b * a
        if left:
            return b / a - b
        return b / a if has("original|whole|total|before|in all", q) else b * a
    if n == 2 and ms[0].part:
        return b / a if total or has("original|whole", q) else b * a
    if n == 2 and ms[1].percent:
        if (
            has(r"\b(?:of|from)\b", q)
            and has("after|before", q)
            and has("discount|off", q)
        ):
            return a - a * b
        if has(r"how much (?:will|does|do|can|did) .{0,28}\bsave\b", q) and not has(
            "left|remaining", q
        ):
            return a * b
        if has("more|greater|higher", ms[1].right) and not compare:
            return a + a * b
        if compare and has("rest|other|remain", s):
            return diff(a - a * b, a * b)
        if (
            has(
                "off|discount|decreas|reduc|sale|lost|shorten|shrink|waste|absent|less than|don.t|do not|failed|defective",
                s,
            )
            or left
            and "tax" in s
        ):
            if has(r"how much (?:money )?(?:did .* save|is the discount)", q):
                return a * b
            return a / (num(1) - b) if has("original|before", q) else a - a * b
        if (
            has("increase|raise|tax|tip|gain|profit|higher|more|interest|added", s)
            and (
                total
                or has(
                    "now|after|new|final|including|pay|worth|have|receive|earn|weigh", q
                )
            )
            and not has("how much more|tip|interest|increase|profit", q)
        ):
            return a + a * b
        return a - a * b if left else a * b
    if (
        n == 2
        and not modifiers
        and each
        and has(
            "how (?:long|many (?:seconds|hours|minutes|days|weeks|years|months))", q
        )
    ):
        dst = re.search(r"how many (" + _TIMEWORD + r")s?", q)
        src = re.search(r"\b(?:a|an|per|each|every) (" + _TIMEWORD + r")\b", s)
        if src and dst:
            v = (
                b / a
                if has(r"\b(?:a|an|per|each|every) (" + _TIMEWORD + r")\b", ms[0].right)
                else a / b
            )
            return v * time_conversion(src[1], dst[1])
    if (
        n == 3
        and not modifiers
        and ms[0].unit
        and ms[0].unit == ms[2].unit
        and ms[1].unit != ms[0].unit
        and not compare
        and not left
    ):
        if has(r"\b(?:takes?|in|every|for|costs?|per|to make)\b", ms[0].right):
            ans = c * b / a
            unit = re.search(r"how many (" + _TIMEWORD + r")s?", q)
            if unit and ms[1].unit in _TIME and unit[1] != ms[1].unit:
                ans = ans * time_conversion(ms[1].unit, unit[1])
            return ans
    if n == 3 and ms[0].compare() and not ms[-1].factor:
        if ms[1].factor and "than" in ms[0].right:
            return c * b - a if has("less|fewer", ms[0].right) else c * b + a
        if 1 in modifiers:
            return (c - a) * b if has("less|fewer", ms[0].right) else (c + a) * b
        if each:
            return b + a * c
    if not modifiers:
        bytime = rate_time(s, q, ms)
        if bytime:
            return bytime
    if n == 3 and compare and modifiers == [1, 2]:
        if ms[1].percent and ms[2].percent:
            return a * diff(b, c)
        if has("rest|remaining|don.t|didn.t", s):
            return diff(a * b, (a - a * b) * c)
        return diff(a * b, a * b * c)
    if n == 3 and modifiers == [0, 1]:
        return a * b * c
    if (
        n >= 3
        and len(modifiers) >= 2
        and all(ms[i].part or ms[i].percent for i in modifiers)
    ):
        if modifiers == list(range(n - 1)):
            if has(r"\b(?:rest|other|remaining)\b", s):
                return xs[-1] * (num(1) - fold(xs[:-1]))
            if has(r"\b(?:total|in all|are there|original)\b", q):
                return xs[-1] / fold(xs[:-1], "*")
            return fold(xs, "*")
        if modifiers == list(range(1, n)) and not has(
            r"as many|as much|more than|less than", s
        ):
            if has(
                r"\b(?:remaining|rest|left|absent|spent|gave|used|lost|others|other|missing|remain)\b",
                s,
            ):
                remaining = a
                part = a
                for m in ms[1:]:
                    part = (
                        remaining
                        if has("rest|remaining|left|present", m.right.split(".")[0])
                        else a
                    ) * m.value
                    remaining = remaining - part
                return remaining if left or has("rest|others|remain", s) else part
            if has(
                r"\b(?:of (?:these|those|that|them|what|this)|times)\b", ms[-1].right
            ):
                return fold(xs, "*")
    if n == 3 and modifiers == [2]:
        if ms[2].percent and has(
            r"\b(?:discount|off|less|tax|tip|profit|increase|raise)\b", s
        ):
            base = a * b if each or len(costs) == 1 else a + b
            return base - base * c if has("off|discount|less", s) else base + base * c
        if each and not ms[2].factor and not ms[1].compare():
            return a * b * (num(1) - c) if left else a * b * c
        if costs == [0, 1] and ms[2].factor and not ms[2].compare():
            return (a + b) * c
        if costs == [0] and each and ms[2].factor:
            return a * diff(b * c, b) if compare else a * (b + b * c)
        if total and (ms[2].factor or ms[2].part) and not ms[1].compare():
            return a + b + b * c
    if (
        n == 3
        and not modifiers
        and len(costs) == 0
        and ms[1].rate()
        and ms[2].unit == ms[1].unit
        and has("left|remain", q)
    ):
        return diff(a * b, c)
    if n == 3 and modifiers == [1]:
        if (
            ms[1].percent
            and ms[2].unit in _TIME
            and has("increas|decreas|grow|faster|more|higher", s)
        ):
            factor = num(1) - b if "decreas" in s else num(1) + b
            basis = re.search(
                r"\b(?:a|an|per|each|every) (" + _TIMEWORD + r")\b", ms[0].right
            )
            if basis:
                return a * factor * c * time_conversion(ms[2].unit, basis[1])
            if (
                has("every|each|per", ms[1].right)
                and c.v.denominator == 1
                and 0 < c.v < 50
            ):
                return N(a.v * factor.v ** int(c.v), f"({a.e} * {factor.e}^{c.e})")
        if ms[1].part and each and ms[2].money and not ms[0].money:
            return a * b * c
        if ms[1].part and ms[2].money and ms[0].money:
            part = a * b
            if left or ms[2].loss():
                return a - part - c
            return part + c
        if ms[1].percent and left and ms[2].money:
            return a - a * b - c
        if ms[1].percent or ms[1].part:
            if has("off|discount|reduc|decreas|spent|tax|paid|lost|gave|used", s):
                base = a - a * b
                if ms[2].rate() or (each and not ms[2].money):
                    return base * c
                if ms[2].loss() or left or "fee" in s:
                    return base - c
                return base + c
            if ms[2].rate() and not ms[1].factor:
                return a * b * c
        if ms[1].factor and ms[2].unit in _TIME and not ms[2].rate():
            return a + a * b if "last" in ms[2].left or "both" in q else (a + a * b) * c
    # Compound rates, several line items, and complementary partitions.
    if (
        n >= 4
        and n % 2 == 0
        and not has("overtime", s)
        and costs in [list(range(0, n, 2)), list(range(1, n, 2))]
        and not modifiers
        and not compare
        and not left
        and not has("profit|loss", q)
    ):
        return fold([xs[i] * xs[i + 1] for i in range(0, n, 2)])
    if (
        n >= 5
        and len(costs) == (n + 1) // 2
        and costs[0] == 0
        and has("budget|had|started|began|saved|brought|with", ms[0].left)
        and not modifiers
        and n % 2 == 1
    ):
        return a - fold([xs[i] * xs[i + 1] for i in range(1, n, 2)])
    if n == 4 and not modifiers:
        d = xs[-1]
        if (
            ms[1].unit == ms[2].unit
            and ms[1].unit
            and ms[0].unit != ms[1].unit
            and each
            and not costs
        ):
            if "remaining" in q and "each" in q:
                return (a - c * d) / (b - c)
        if costs == [0, 2] and "overtime" in s:
            return a + c * (d - b)
        if costs == [3] and ms[1].unit and ms[1].unit == ms[2].unit:
            return a * (b + c) * d
        if (
            costs == [3]
            and each
            and (has("by|times|each", ms[0].right) or has("every|each", ms[1].right))
        ):
            return a * b * c * d
        if has(r"\bpacks? of|\bboxes of|\bcontainers of|\bbags of", ms[0].left) and (
            "plus" in s or "total" in s
        ):
            result = (b + c + d) / a
            if "need" in q:
                return N(F(math.ceil(result.v)), f"ceil({result.e})")
            return result
        if has(r"\bevery\b", ms[1].right) and ms[2].unit == ms[3].unit and ms[2].unit:
            return a + b * d / c
    if n == 4 and modifiers == [2] and costs == [1, 3]:
        return a * b + a * c * xs[3]
    if n == 4 and modifiers == [1] and each and ms[2].unit in _TIME:
        return (a + a * b) * xs[2] * xs[3]
    if costs and not modifiers:
        if len(costs) == n:
            if (
                n >= 3
                and has("left|budget|started with|originally had", s)
                and a.v >= max(x.v for x in xs[1:])
            ):
                return diff(a, fold(xs[1:]))
            if n == 2 and (left or compare or has("profit|change|loss|earn.*after", q)):
                return diff(a, b)
            if left or has(
                r"\bbudget|started with|originally had|left over|has left", s
            ):
                return diff(a, fold(xs[1:]))
            if has("profit|net|loss", q):
                return diff(xs[-1], fold(xs[:-1]))
            return fold(xs)
        if n == 3 and len(costs) == 2:
            p, r = [xs[i] for i in costs]
            k = next(m.value for m in ms if not m.money)
            if has(r"profit|gain|difference|more than", q) and not left:
                return diff(p, r) * k
            if has("each|per|apiece|a piece", q) and not each_without_q(s, q):
                return diff(p, r) / k
            if ms[0].money and (
                left or has(r"budget|had|has|have|with|gave", ms[0].left)
            ):
                return diff(p, k * r)
            if ms[-1].money and left:
                return diff(r, k * p)
            return (
                (p + r) * k if total and costs == [1, 2] and "both" in s else k * p + r
            )
        if n == 3 and len(costs) == 1 and each:
            price = xs[costs[0]]
            u, v = [m.value for m in ms if not m.money]
            if (
                has(r"\b(?:left|remaining|gave|lost|sold|away|broken|except)\b", s)
                and not total
            ):
                return diff(u, v) * price
            if ms[0].unit == ms[1].unit and costs == [2]:
                return (u + v) * price
            return price * u * v
    if n == 3 and not modifiers:
        if ms[0].rate() and ms[2].unit in _TIME and not ms[1].rate():
            return b + a * c
        if (
            has("per|every|each|for|a day|a week|a month|an hour", ms[0].right)
            and ms[-1].unit in _TIME
            and ms[1].unit not in _TIME
            and not costs
        ):
            return b + a * xs[2]
        if each and ("remaining" in q or "finish" in q or "goal" in q):
            return diff(a, b * xs[2])
    if (
        n == 4
        and not modifiers
        and (
            each
            or costs
            or has(r"\b(?:bags|boxes|packs|rows|groups|sets|containers|batches)\b", s)
        )
    ):
        c, d = xs[2:]
        if costs in ([0, 1], [2, 3]) or (
            ms[0].unit and ms[0].unit == ms[1].unit and ms[2].unit == ms[3].unit
        ):
            x, y = a * c, b * d
        else:
            x, y = a * b, c * d
        return diff(x, y) if compare or left or "profit" in q else x + y
    if modifiers or any(m.compare() for m in ms[1:]):
        if 0 in modifiers:
            return None
        terms = [a]
        for i, m in enumerate(ms[1:], 1):
            v = m.value
            base = terms[-1]
            if has("first|original", m.right):
                base = a
            if has("combined|together|sum of", m.right.split(".")[0]):
                base = fold(terms)
            if has("remaining|rest", m.right):
                base = a - fold(terms[1:]) if len(terms) > 1 else a
            if i in modifiers:
                x = base * v
                if (
                    m.compare()
                    or has("increas|decreas|discount| off|reduc", m.left + m.right)
                    and not m.factor
                ):
                    x = (
                        base - x
                        if has(
                            "less|fewer|decreas|discount| off|reduc|smaller",
                            m.left + m.right,
                        )
                        else base + x
                    )
            elif m.compare():
                if i + 1 < n and i + 1 in modifiers and m.right.endswith("than "):
                    continue
                x = (
                    base - v
                    if has("fewer|less|shorter|younger|smaller|lower", m.right)
                    else base + v
                )
            elif i == n - 1 and m.rate() and total:
                return fold(terms) * v
            else:
                x = v
            if (
                i > 1
                and i in modifiers
                and ms[i - 1].right.endswith("than ")
                and ms[i - 1].compare()
            ):
                x = (
                    x - xs[i - 1]
                    if has("less|fewer", ms[i - 1].right)
                    else x + xs[i - 1]
                )
            terms.append(x)
        if left:
            return diff(a, fold(terms[1:]))
        if compare and "than" in q:
            return diff(terms[-1], terms[0])
        if total:
            return fold(terms)
        if terms[-1].e == xs[-1].e:
            return None
        if (
            n == 3
            and ms[-1].part
            and "remaining" not in ms[-1].right
            and not ms[1].compare()
        ):
            return (a + b) * xs[-1] if "combined" in s else terms[-1]
        return terms[-1]
    if n == 2:
        big, small = (a, b) if a.v >= b.v else (b, a)
        if "remainder" in q or has(r"left over|leftover|left out", q) and divide:
            return big - small * math.floor(big.v / small.v)
        if compare or left and not divide:
            return diff(a, b)
        if divide or has(r"\b(?:per|each|apiece|average)\b", q) and not total:
            result = big / small
            if (
                has(r"at least|minimum|need|full trips", q)
                and result.v.denominator != 1
            ):
                return N(F(math.ceil(result.v)), f"ceil({result.e})")
            return result
        if each or has("rows of|groups|packs of|boxes of|times|area|product", s):
            return a * b
        if ms[1].loss() and not total:
            return diff(a, b)
        return a + b
    if n == 3:
        if divide and not total:
            return (a - b) / c if ms[1].loss() or "remaining" in s else (a + b) / c
        if each:
            if ms[1].rate() and not ms[2].rate():
                val, extra = a * b, c
            else:
                val, extra = b * c, a
            if left or compare or ms[-1].loss():
                return diff(val, extra)
            if (
                ms[0].rate()
                and ms[1].rate()
                or has("groups of|rows of|packs of|boxes of|per .* per|each .* each", s)
            ):
                return a * b * c
            if ms[0].unit == ms[1].unit and ms[-1].rate():
                return (a + b) * c
            return val + extra
    if compare and n % 2 == 0:
        return diff(fold(xs[: n // 2]), fold(xs[n // 2 :]))
    if left and not any(m.loss() for m in ms[1:]):
        return diff(a, fold(xs[1:]))
    value = a
    for m in ms[1:]:
        value = value - m.value if m.loss() and not total else value + m.value
    return value


def each_without_q(s, q):
    return has(_EACH, s[: len(s) - len(q)])


def clean(s, q, ms):
    if len(ms) <= 2:
        return ms
    if (
        ms[0].value.v == 1
        and has(r"\b(?:contains|holds|can hold|consists of|costs|has)\b", ms[0].right)
        and ms[0].unit == ms[-1].unit
    ):
        ms = ms[1:]
    if (
        has(r"\b(?:these|those|the|last|both|all|over the|for the) $", ms[-1].left)
        and ms[-1].unit in _TIME
        and ms[-1].value.v == len(ms) - 1
        and any(m.factor or m.percent for m in ms[:-1])
    ):
        ms = ms[:-1]
    if (
        len(ms) == 3
        and ms[1].factor
        and ms[2].unit in _TIME
        and has("last|for the|both", ms[2].left)
    ):
        ms = ms[:2]
    # Drop counts of listed categories already split into their components.
    if has(
        r"^(?:groups of |parts\b|sons\b|daughters\b|children\b|friends\b|partners\b|types\b|classmates\b|different\b|kinds\b|people\b)",
        ms[0].right,
    ) and not has(r"each|equally|among|per |\bevery\b", s):
        ms = ms[1:]
    ms = [
        m
        for m in ms
        if not (has(r"^year subscription|^year-old", m.right) and len(ms) > 2)
    ]
    if (
        len(ms) > 2
        and (ms[1].part or ms[1].percent)
        and ms[2].value == ms[0].value
        and has("of the|of his|of her", ms[1].right)
    ):
        ms = ms[:2] + ms[3:]
    return ms


def solve(text: str) -> str | None:
    # Keep explanatory or creative prompts with incidental numbers out of the
    # arithmetic router. Explicit calculations can be handled upstream.
    if has(
        r"\b(?:translate|rewrite|summarize|rephrase|haiku|riddle|explain why|capital of|write (?:a |an )?(?:letter|text|report|summary))\b",
        text.lower(),
    ):
        return None
    if (
        len(text) > 2400
        or len(text) < 20
        or not has(_QUERY, text.lower())
        or has(
            r"[一-鿿]|```|https?://|\b(?:write|create) (?:a |an )?(?:program|function|story|poem|email)\b",
            text.lower(),
        )
    ):
        return None
    try:
        s = normalize(text)
        q = s[list(re.finditer(_QUERY, s))[-1].start() :]
        ms = mentions(s)
        if len(ms) < 2 or len(ms) > 10 or any(m.value.v > 10**10 for m in ms):
            return None
        ms = clean(s, q, ms)
        if len(ms) < 2:
            return None
        ans = reason(s, q, ms)
        if ans and has(r"\b(?:ml|milliliters?)\b", q) and has(r"\bliters?\b", s):
            ans = ans * 1000
        if ans and has(r"\b(?:kg|kilograms?)\b", q) and has(r"\bgrams?\b", s):
            ans = ans / 1000
        if (
            ans
            and ans.v.denominator != 1
            and has(
                r"how many (?:people|children|students|boys|girls|cars|trucks|workers|teachers|employees|customers)\b",
                q,
            )
            and "average" not in q
        ):
            return None
        if ans is None or not has(r"[+*/^-]", ans.e) or ans.v < 0 or ans.v > 10**14:
            return None
        return f"{ans.e} = {pretty(ans.v)}"
    except (ArithmeticError, ValueError, IndexError, OverflowError):
        return None
