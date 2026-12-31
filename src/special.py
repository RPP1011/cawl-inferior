import re, collections, itertools, math
from reason import lookup,bag,sign,pos,neg,polarity
def sport(q):
    m=re.search(r'["“]([A-Z]\S+ (?:[A-Z]\S+ ?){1,3})',q)
    if not m:return
    name=m[1].strip()
    rows=lookup(name)
    if not rows:return
    descr=rows[0][1][:520].lower()
    acts={'baseball':'pitcher|baseball|home run|shortstop|strikeout|first base|bunt|inning|ground ball|double play|the plate|grand slam|fly ball|struck out|at bat|rbi|center field|fastball',
        'basketball':'basketball|buzzer|dunk|layup|rebound|three.poin|free throw|jump shot|dribbl|pick and roll|lane|shot clock',
        'ice hockey':'hockey|puck|ice |slap|stick|skate|power play|blue line|goalie|penalty box|icing|rink|crease|empty net|penalty shot',
        'american football':'quarterback|touchdown|field goal|intercept|linebacker|fumble|yards|scrimmage|sack|tight end|punt|pass interference|goal line|defensive tackle|running back|wide receiver|extra point'}
    for k,v in acts.items():
        if re.search(v,q.lower()):return 'Yes' if k in descr or (k=='american football' and 'nfl' in descr) else 'No'
def closest_movie(q,opts):
    names=q.split('similar to')[-1].strip(':').split(', ')
    def keys(name):
        for k in [name,name+' (movie)',name+' (film)']:
            for title,s,url in lookup(k):
                if 'film' in s[:120] or 'movie' in s[:120]:return bag(s[:300])
        return set()
    freq=collections.Counter(x for k in names for x in keys(k))
    return max(opts,key=lambda o:sum(freq[x] for x in keys(o)))
def decide(q,opts):
    if 'similar to' in q and 'movie' in q:return closest_movie(q,opts)
    if 'sarcastic' in q.lower():
        def contrast(o):
            a=re.split(r'[.!?,;:]| but | and | that ',o)
            return len({sign(t,pos,neg) for t in a}-{0})+int(bool(re.search('great|love|thanks|wow|obviously|clearly|definitely',o,re.I)))*.3
        return max(opts,key=contrast)
    if 'humorous edit' in q:
        original=set(re.findall(r"\w+",q.split(':')[-1].lower()))
        def lexical(o):
            changed=set(re.findall(r'\w+',o.lower()))-original
            return sum(int(bool(lookup(w)))+int(w in neg)-.6*int(w.rstrip('s') in original) for w in changed)
        return max(opts,key=lexical)
    if 'translation' in q.lower() and 'German' in q:
        parts=re.split(r'(?:Source|Translation|Original|Reference|English|German)(?: sentence| translation)?:',q)
        if len(parts)>=3:
            a,b=parts[-2:]
            if re.findall(r'\d+',a)!=re.findall(r'\d+',b):key='numer'
            elif polarity(a)!=polarity(b):key='negation'
            elif set(re.findall(r'\b[A-Z][a-z]+',a))!=set(re.findall(r'\b[A-Z][a-z]+',b)):key='named'
            else:key='modifi'
            return next((o for o in opts if key in o.lower()),None)
def syllogism(q):
    # Modus ponens plus contrapositive, simple binary predicates.
    s=q.lower()
    claims=re.split(r'\.\s+|; ',s.split(':',1)[-1].split('"')[0])
    claims=[x for x in claims if x and (' is ' in x or ' are ' in x)]
    graph=collections.defaultdict(set)
    def prop(x):
        return re.sub(r'^(?:not )?(?:a |an |the )?','',x.strip()),'not ' in x
    def opposite(x):return x[0],not x[1]
    target=None
    for c in claims:
        c=c.split(', ')[-1].strip()
        m=re.search(r'(?:whoever|everyone who|anyone who|everything that) is (.+?) is (.+)',c)
        if m:
            a,b=map(prop,m.groups())
        elif ' is ' in c:
            name,b=c.split(' is ',1);a=(name.split()[-1],False);b=prop(b)
        else:continue
        if c in claims[-1]:target=a,b;break
        graph[a].add(b);graph[opposite(b)].add(opposite(a))
    if target:
        a,b=target;todo=[a];seen=set()
        while todo:
            cur=todo.pop()
            if cur==b:return 'valid'
            if cur not in seen:seen.add(cur);todo.extend(graph[cur])
        return 'invalid'
