"""Read any string without rejecting it. Spans always rebuild the exact input."""
from dataclasses import dataclass
from functools import lru_cache
import re

ESCAPE = re.compile(r'\\(?:\\|u([0-9a-f]{4})|U([0-9a-f]{8}))')
# The final branch accepts every remaining character, so the scan is total.
SPAN = re.compile(r'(?P<word>[A-Za-z0-9]+)|(?P<space>[ \t\n\r\f\v]+)'
                  r'|(?P<escaped>[^\x00-\x7f]+)|(?P<mark>.)',re.S)

# Words that carry no evidence of a shared topic between two sentences.
FUNCTION = frozenset("a an the is are was were be been am do does did has have had of in on at to from by with "
                     "for and or not no who whom whose what which where when why how there here as than then "
                     "now currently into inside near under over".split())
# An unread sentence with one of these can refer to anything already observed.
OPEN = frozenset("it its they them their theirs he him his she her hers this that these those one ones "
                 "everything everyone everybody all both each every anything anyone nothing nobody none "
                 "something someone somebody another other others same we us our i me my you your".split())


def escape(text):
    """Write non-ASCII characters and backslashes as ASCII, reversibly."""
    def write(c):
        if c=='\\':
            return '\\\\'
        n = ord(c)
        return c if n<128 else f'\\u{n:04x}' if n<65536 else f'\\U{n:08x}'
    return ''.join(map(write,text))


def unescape(text):
    return ESCAPE.sub(lambda m:chr(int(m[1] or m[2],16)) if m[1] or m[2] else '\\',text)


@dataclass(frozen=True)
class Span:
    """Offsets refer to the original string. The text is its ASCII form."""
    start: int
    end: int
    kind: str
    text: str


@dataclass(frozen=True)
class Reading:
    """The literal program for a string. Later rules can only replace its spans."""
    spans: tuple

    def source(self):
        return ''.join(unescape(s.text) for s in self.spans)


@lru_cache(maxsize=256)
def observe(text):
    if not isinstance(text,str):
        raise ValueError('Expected text.')
    return Reading(tuple(Span(*m.span(),m.lastgroup,escape(m[0])) for m in SPAN.finditer(text)))


def words(*texts):
    """Lowercase words, with a plural and its singular sharing one form."""
    found = set()
    for text in texts:
        for s in observe(str(text)).spans:
            if s.kind in ('word','escaped'):
                w = s.text.lower()
                found.add(w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith('ss') else w)
    return found


def bears_on(fact,*texts):
    """Can this unread fact affect a conclusion about these texts? Err toward yes."""
    mentioned = words(fact)
    return bool(mentioned & words(*OPEN) or (mentioned-words(*FUNCTION)) & words(*texts))
