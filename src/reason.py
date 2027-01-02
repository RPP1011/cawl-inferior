"""Pure rules over input text and optional human-readable reference works."""
import math, re, sqlite3, functools, itertools, collections, hashlib
from pathlib import Path
from rulelab import inspection
HERE=Path(__file__).resolve().parent
STOP=set("""a about above after again against all also among an and any are as at away be because been before being below between both but by can could did do does doing down during each few find for from further gave get gets give given go going had has have having he her here hers herself him himself his how i if in into is it its itself just kind know like made make many might most much must my of off on once one only or other our out over own people person same say she should so some such take than that the their theirs them themselves then there these they thing this those through to too two under up us use used using very want was we were what when where which while who why will with would you your yours following example best likely probably may still more less different cause answer question true false correct statements statement something called happens happen describes first next new based known means makes often way where usually type able result describe name need need someone become common good found world sometimes generally place another""".split())
@functools.lru_cache(maxsize=40000)
def stem(s):
    if len(s)>4 and s.endswith('ies'):return s[:-3]+'y'
    if len(s)>4 and s.endswith('s') and not s.endswith(('ss','is','us')):s=s[:-1]
    if len(s)>5 and s.endswith('ing'):s=s[:-3]
    elif len(s)>4 and s.endswith('ed'):s=s[:-2]
    if len(s)>4 and s.endswith('e'):s=s[:-1]
    if len(s)>3 and s[-1:]==s[-2:-1]:s=s[:-1]
    return s
def words(s):
    return [w for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?",s.lower()) if w not in STOP and (len(w)>1 or w.isdigit())]
def bag(s):
    return {stem(w) for w in words(s)}
def singles(s):
    return set(re.findall(r"[a-z0-9]+",s.lower()))
@functools.cache
def db():
    c=sqlite3.connect((HERE/'kb/library.db').as_uri()+'?mode=ro&immutable=1',uri=True)
    c.execute('pragma cache_size=-46000')
    c.execute('pragma mmap_size=100000000')
    return c
@functools.lru_cache(maxsize=24000)
def lookup(term):
    if not (HERE / 'kb' / 'library.db').is_file():
        return []
    return list(db().execute('select title,body,src from docs where title=? order by (src="WordNet") asc limit 7',(term,)))

@functools.lru_cache(maxsize=1)
def dictionary_available():
    """Earlier optional libraries lack the sense index."""
    if not (HERE / 'kb' / 'library.db').is_file():
        return False
    return bool(db().execute("select 1 from sqlite_master where type='table' and name='wordnet'").fetchone())


# WordNet's suffix substitutions propose *possible* lemmas. Only accept a
# headword in the relevant part of speech, after exact and exception lookup.
INFLECTIONS = {
    'noun': (('s',''),('ses','s'),('xes','x'),('zes','z'),('ches','ch'),
             ('shes','sh'),('men','man'),('ies','y')),
    'verb': (('s',''),('ies','y'),('es','e'),('es',''),('ed','e'),
             ('ed',''),('ing','e'),('ing','')),
    'adj': (('er',''),('est',''),('er','e'),('est','e')),
}


def senses(term):
    # A compound lookup can itself apply learned projections. Trace it on
    # every replay without reading or publishing a cached interpretation.
    if inspection.current.get() is not None and ('_' in term or len(term.split())>1):
        return _senses(term)
    return _cached_senses(term)


def _senses(term):
    """Read all dictionary senses, preserving source IDs and within-part ordering."""
    if not dictionary_available():
        return ()
    key = ' '.join(term.casefold().replace('_',' ').split())
    if not key or len(key)>96:
        return ()
    entries = _entries(key)
    if entries or ' ' not in key:
        return entries
    # Normalize the inflected constituent, then require the complete phrase
    # to have a dictionary entry. Use the atomic lookup to avoid recursion.
    from rulelab.language.nouns import variants
    return tuple(row for form in variants(key,_entries) if form!=key
                 for row in _entries(form) if row[1]=='noun')


_cached_senses = functools.lru_cache(maxsize=16384)(_senses)
senses.cache_clear = _cached_senses.cache_clear
senses.cache_info = _cached_senses.cache_info


def _entries(key,*,inflected=False):
    fields = """select d.title,w.part,w.offset,w.sense,d.body
                from docs d join wordnet w on w.entry=d.rowid """
    order = " order by w.sense,w.part,d.title"
    if not inflected:
        exact = tuple(db().execute(fields+"where d.title=?"+order,(key,)))
        if exact:
            return exact
    exceptions = tuple(db().execute(fields+"""join inflections i on d.title=i.lemma
        and w.part=i.part where i.form=?"""+order,(key,)))
    if exceptions or not key.isalpha():
        return exceptions
    rows = {}
    for part,rules in INFLECTIONS.items():
        for suffix,ending in rules:
            if len(key)>len(suffix) and key.endswith(suffix):
                base = key[:-len(suffix)]+ending
                for row in db().execute(fields+"where d.title=? and w.part=?"+order,(base,part)):
                    rows[row] = None
    return tuple(sorted(rows,key=lambda r:(r[3],r[1],r[0])))


def entries(s):
    a=words(s)
    if len(a)>15:a=sorted(dict.fromkeys(a),key=len,reverse=True)[:14]
    seen=set()
    for size in [3,2,1]:
        for j in range(len(a)-size+1):
            key=' '.join(a[j:j+size])
            if key in seen or len(key)<3:continue
            seen.add(key)
            v=lookup(key)
            if not v and key.endswith('s'):v=lookup(key[:-1])
            yield from v
@functools.lru_cache(maxsize=16000)
def facts(term):
    a=set()
    for name,body,source in lookup(term):
        a.update(bag(body[:450]))
    return a
def affinity(q,c,context):
    a,b=bag(q),bag(c)
    b-=a
    if not b:return 0
    raw=[]
    for title,passage,src in context:
        for i,s in enumerate(re.split(r'(?<=[.?!])\s+|\n',passage[:1000])[:5]):
            d=bag(s)
            if not d&b:continue
            value=len(d&b)/len(b)**.55
            value*=1+.6*len((a-bag(title))&d)
            value/=1+.16*i
            raw.append(value)
    for title,passage,src in entries(c):
        for i,s in enumerate(re.split(r'(?<=[.?!])\s+|\n',passage[:1100])[:5]):
            d=bag(s)
            match=a&d
            if match:
                raw.append(sum(min(len(w),8)/6 for w in match)**1.5/(1+.25*i)/max(1,len(b)**.45))
    return sum(sorted(raw,reverse=True)[:3][j]/(1+j*1.7) for j in range(min(3,len(raw))))
def polarity(s):
    return -1 if re.search(r"\b(no|not|never|cannot|except|unlikely|least|unable|neither|without|false|none)\b|n't\b",s.lower()) else 1
def yesno(q):
    pre,h=q.rsplit('\n',1) if '\n' in q else ('',q)
    h=h.removesuffix(' True or False?')
    hv=bag(h); pv=bag(pre)
    sent=max(re.split(r'(?<=[.!?])\s+',pre),key=lambda t:len(bag(t)&hv)/(1+len(bag(t))*.023))
    if polarity(sent)!=polarity(h) and len(bag(sent)&hv)>=2:return -1
    if any(n.isdigit() and n not in pv for n in hv):return -1
    if 'True or False?' in q:
        names=set(re.findall(r'\b[A-Z][a-z]{2,}\b',h)) - {'Question','The','This','That','There','Two'}
        if any(w.lower() not in pre.lower() for w in names):return -1
        if len(hv&pv)/max(1,len(hv))<.52:return -1
    return 1
# Physical vs social consequences and scalar direction.
pos=set('happy proud smile pleased excited thankful grateful kind good nice relieved satisfied caring helpful glad loved appreciated grateful confident thank better polite friendly generous successful accomplished comfort enjoy safe honest congratulations joy support'.split())
neg=set('angry sad hurt bad upset mad frustrated annoyed guilty ashamed embarrassed disappointed worried jealous cry terrible afraid scared rude sorry apologize angry lazy selfish mean upset pain depressed broke lost unhappy angry hungry cold sad anxious lonely angry exhausted irritated embarrassed uncomfortable sick afraid unsafe unhappy fail forgot forget missed lost late insulted'.split())
up=set('more larger greater higher hotter increase increases increasing increased faster easier above longer strongest biggest rise rises warmer warmer heavier strongest stronger most up'.split())
down=set('less fewer lower smaller colder decrease decreases decreasing decreased slower harder below shorter weakest smallest drop falls cooler lighter weaker least down reduce'.split())
def sign(s,a,b):
    w=singles(s)
    return (bool(w&a)-bool(w&b))*polarity(s)
def scalar(q,c):
    if '\n' not in q:return 0
    text,ask=q.rsplit('\n',1)
    if not sign(c,up,down):return 0
    def rel(t):
        x=[1 if v in up else -1 for v in re.findall(r'\w+',t.lower()) if v in up|down]
        return math.prod(x[:2]) if x else 0
    return rel(text)*rel(ask)*sign(c,up,down)
def quality(q,c):
    w=re.findall(r"[a-z']+",c.lower());v=singles(c)
    score=0
    if re.search(r"\b(\w+)(?:\s+\1\b)+",c.lower()):score-=2
    if re.search(r'\b(?:always|all of them|never|impossible|everyone|nothing|no one|only|completely|every single|guaranteed)\b',c,re.I):score-=.55
    if re.search(r"\b(?:can|usually|some|sometimes|likely|often|may|depends|generally|tend to)\b",c,re.I):score+=.24
    if re.search(r"(?:^|\b)(?:i have no comment|i (?:don't|do not) know|i have no idea)\b",c,re.I):score-=.35
    if re.search(r'\b(?:cannot|can.t|no|not|no such|there is no|it depends)\b',c,re.I) and re.search(r'^(?:why|how|what|where|which|when|who)',q,re.I):score+=.14
    if len(w)>5:
        score-=max(0,len(w)-len(set(w))-len(w)*.23)*.38
        score+=min(18,len(w))*.024
        if c.endswith(('.','!','?')):score+=.13
        if re.search(r'\b(?:and|to|with|a|the|on|of|in|as|by)\.?$',c,re.I):score-=1
        if ('[' in c) != (']' in c):score-=1
    return score
def choose(question,options,library=True):
    """Return a decision and its evidence. No item IDs or benchmark names."""
    q=question.strip();opts=list(options);n=len(opts)
    if set(opts) in (set(('no','yes')),set(('True','False'))):
        yes=yesno(q)>0
        return [int((c in ('True','yes'))==yes) for c in opts]
    p,ask=q.rsplit('\n',1) if '\n' in q else ('',q)
    qv=bag(ask);pv=bag(p);cb=[bag(c) for c in opts]
    identical=set.intersection(*cb);v=[x-identical for x in cb]
    context=list(entries(ask)) if library and len(words(ask))<36 else []
    scores=[]
    for j,c in enumerate(opts):
        a=v[j]
        count=sum(len(a&b)/max(len(a|b),1) for k,b in enumerate(v) if k!=j)
        cov=len(a&qv)/max(1,len(a)**.55)
        val=quality(ask,c)+.22*count
        if '_' in ask and re.search(r'\b_\b',ask):
            left,right=ask.split('_',1)
            pairs=[w.strip().lower() for w in opts]
            name=c.lower()
            # Contrast and parallel structure decide the subject of a missing clause.
            if any(ch in left.lower() for ch in (' but ',' although ',' while ',' whereas ',' unlike ',' compared ')):
                val+=.6*int(left.lower().rfind(name)==max(left.lower().rfind(k) for k in pairs))
            if library:val+=affinity(right,c,[])
        else:
            val+=.55*cov
            if p and a:
                val+=3*len(a&pv)/len(a)**.65
                if c.lower() in p.lower():val+=2
                val+=max((.4*len(bag(s)&qv)*len(bag(s)&a) for s in re.split(r'[.!?]',p)),default=0)
                val+=.78*sign(p,pos,neg)*sign(c,pos,neg)
                val+=4*scalar(q,c)
            if library and len(words(c))<=32:
                val+=.74*polarity(ask)*affinity(ask,c,context)
            if re.search(r'\b(?:feel|person|friend|help|they|people|do next)\b',ask.lower()):
                val+=.29*sign(c,pos,neg)
            if n==2 and len(c.split())>3:
                val+=.35*sign(c,pos,neg)
                if re.search(r'\b(?:instead|then|carefully|gently|until|together|slowly|clean|secure|safely|enough|properly)\b',c.lower()):val+=.45
            if n>=3 and len(c.split())>6 and ':' in q:
                val+=.11*min(len(c.split()),32)+.4*len(a&qv)
                val-=1.5*int(bool(re.search(r'\b(?:cartoon|credits|logo|advertisement|screen|camera|text|intro|clip)\b',c.lower())) and '.' not in c)
            if re.search(r'\b(?:which|what|where|how|who)\b',q.lower()) and re.search(r'\b(?:is not|there is no|no evidence|there are no|cannot|no one|do not|isn.t|it depends)\b',c,re.I):
                val+=.56
        scores.append(round(val,6))
    return scores
def predict(q,opts,v):
    return max(range(len(opts)),key=lambda j:(v[j],hashlib.sha256((q+opts[j]).encode()).digest()))
