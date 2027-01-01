"""Bounded operations and lexical cues for expression discovery."""
from __future__ import annotations
import math
import re
from dataclasses import dataclass
from functools import lru_cache


def equal(x, y):
    if type(x) in (int, float) and type(y) in (int, float):
        return math.isclose(x, y, rel_tol=1e-7, abs_tol=1e-7)
    if type(x) != type(y):
        return False
    if type(x) in (list, tuple):
        return len(x) == len(y) and all(equal(a, b) for a, b in zip(x, y))
    return x == y


def limited(n, hi=4096):
    if type(n) is not int or n < 0 or n > hi:
        raise ValueError
    return n


def checked_product(values):
    if any(type(v) not in (int, float, bool) for v in values):
        raise ValueError
    return math.prod(values)


def prime(n):
    if type(n) != int or n > 10**9:
        raise ValueError
    return n >= 2 and all(n % d for d in range(2, math.isqrt(n)+1))


def words(s):
    return re.findall('[a-zA-Z]+', s)


def digits(n):
    return [int(d) for d in str(abs(n))]


def fallback_type(annotation):
    t = annotation.lower()
    if 'list' in t or 'sequence' in t or 'iterable' in t:
        return list
    return {'str': str, 'int': int, 'float': float, 'dict': dict, 'bool': bool, 'tuple': tuple}.get(t)


@lru_cache(maxsize=2048)
def rx(pattern):
    return re.compile(pattern, re.I)


@dataclass(frozen=True)
class Op:
    code: str
    fn: object
    cue: str
    weight: float = 3.0
    operator: str = ''
