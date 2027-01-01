"""Compile a controlled issue and JSON examples into observable postconditions."""
import json
import re


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def equal(left, right):
    # JSON has one numeric type but two booleans. True must never witness a 1.
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(equal(a,b) for a,b in zip(left,right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(equal(v, right[k]) for k,v in left.items())
    return left == right


def examples(cases):
    if not isinstance(cases, list) or not 2 <= len(cases) <= 16:
        raise ValueError("Supply 2 to 16 cases.")
    seen = set()
    for case in cases:
        if (not isinstance(case, dict) or case.keys()-{"args","kwargs","expect"}
                or "expect" not in case or not isinstance(case.get("args"),list)
                or not isinstance(case.get("kwargs",{}), dict)
                or any(not isinstance(k, str) or not k.isidentifier() for k in case.get("kwargs",{}))
                or len(encode(case)) > 16384):
            raise ValueError("Each case needs bounded JSON args, optional kwargs and expect.")
        key = encode([case["args"], case.get("kwargs", {})])
        if key in seen:
            raise ValueError("Repeated or conflicting inputs.")
        seen.add(key)
    return cases


def contracts(issue, parameters, results):
    if not isinstance(issue, str) or len(issue) > 512:
        raise ValueError("Supply a short controlled issue.")
    observed = [r["before"] for r in results if "before" in r]

    def resolve(named, types):
        if named:
            if named not in parameters:
                raise ValueError("Unknown contract argument.")
            return named
        matches = [p for p in parameters if any(type(r.get(p)) in types for r in observed)
                   and all(r.get(p) is None or type(r[p]) in types for r in observed)]
        if len(matches) != 1:
            raise ValueError("Name the contract argument explicitly.")
        return matches[0]

    rows = []
    for phrase in re.split(r"[.\n;]+", issue):
        phrase = phrase.strip()
        if not phrase:
            continue
        op, arg = None, ""
        if re.fullmatch("never return (?:null|none)", phrase, re.I):
            op = "nonnull"
        elif m := re.fullmatch(r"limit the number of results(?: (?:by|to) (\w+))?", phrase, re.I):
            op, arg = "at_most", resolve(m[1], (int,))
        elif m := re.fullmatch(r"preserve (?:the original (?:list|input)|(\w+) unchanged)", phrase, re.I):
            op, arg = "unchanged", resolve(m[1], (list, dict))
        elif m := re.fullmatch(r"return a copy(?: of (\w+))?", phrase, re.I):
            op, arg = "distinct", resolve(m[1], (list, dict))
        elif m := re.fullmatch(r"preserve (?:relative )?order(?:ing)?(?: of (\w+))?", phrase, re.I):
            op, arg = "subsequence", resolve(m[1], (list, str))
        else:
            raise ValueError("Unsupported contract phrase: "+phrase)
        rows.append(dict(op=op, argument=arg, phrase=phrase))
    if len(rows) > 8:
        raise ValueError("At most eight contract clauses.")
    return rows


def satisfies(op, key, result):
    value = result["value"]
    if op == "nonnull":
        return value is not None
    before = result["before"]
    if key not in before:
        return False
    original = before[key]
    if op == "at_most":
        return isinstance(value, (list, str)) and (original is None or
                type(original) is int and 0 <= len(value) <= original)
    if op == "unchanged":
        return equal(original, result["after"][key])
    if op == "distinct":
        return type(original) in (list, dict) and type(value) is type(original) and key not in result["aliases"]
    if op == "subsequence" and type(value) is type(original) and isinstance(value, (list,str)):
        stream = iter(original)
        return all(any(equal(x,y) for y in stream) for x in value)
    return False


def violations(case, rules, result):
    if "error" in result:
        return [result["error"]]
    failures = [] if equal(result["value"], case["expect"]) else ["expect"]
    failures.extend(r["op"]+"("+r["argument"]+")" for r in rules
                    if not satisfies(r["op"], r["argument"], result))
    return failures

