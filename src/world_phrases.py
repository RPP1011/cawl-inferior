"""Occurrence-level program vocabulary. Record evidence without changing search."""
from collections import defaultdict
from functools import lru_cache

from rulelab.discovery.ranking import trained
from rulelab.relational.constructions import learned
from rulelab.flow.binder import BOUNDS,FILTERS,NUMBER_WORDS,measured,vocabulary
from rulelab.relational.grammar import HEADS
from world_vocabulary import WORD,CONTEXT,SYNTAX

# Function words can occur inside learned expressions. They delimit only gaps.
BREAKS = CONTEXT | SYNTAX | {'around','between','through','into','under','over','before','after'}


@lru_cache(maxsize=1)
def catalog():
    """Only complete forms count. Ranking features can omit or reorder tokens."""
    entries = defaultdict(set)
    grammar = vocabulary()
    for phrase,names in grammar.lexicon.items():
        entries[phrase].update(('relation',op) for op in names)
    for word,(role,value) in grammar.group_words.items():
        entries[word,].add(('group',f'{role} {value}'))
    for phrase,(op,_) in BOUNDS.items():
        entries[phrase].add(('comparator',op))
    for phrase,examples in trained().phrases.items():
        entries[phrase].update(('operator',role+' '+op) for role,op in examples)
    prefixes = {form[0] for form in entries if len(form)>1 and (form[0],) not in entries}
    # A demonstrated comparison against a literal supplies a phrase boundary
    # for another threshold. It does not license executing that comparison.
    comparisons = set(BOUNDS) | {form[:-1] for form in grammar.lexicon
                                if len(form)>2 and form[-1] in NUMBER_WORDS}
    return (dict(entries),max(map(len,entries)),(prefixes-BREAKS-HEADS)|{'not','never','without'},
            comparisons)


def candidates(world,words):
    """Collect complete readings by position, including overlapping alternatives."""
    entries,width,_,_ = catalog()
    local = world.tables.get('operator_history')
    extra = defaultdict(set)
    grammar = world.relation_grammar()
    if world.notebook.g or grammar.confirmed:
        width = max(width,grammar.width)
        for phrase in grammar.lexicon.keys()-vocabulary().lexicon.keys():
            extra[phrase].update(('rulelab',name) for name in grammar.lexicon[phrase])
        for phrase in grammar.connectors.keys()-vocabulary().connectors.keys():
            extra[phrase].add(('rulelab',grammar.connectors[phrase].describe()))
            width = max(width,len(phrase))
    if local:
        for row in local.rows:
            form = tuple(WORD.findall(row['phrase'].casefold()))
            extra[form].add(('session operator',row['role']+' '+row['operation']))
            width = max(width,len(form))
    hits = defaultdict(set)
    for start in range(len(words)):
        for stop in range(start+1,min(start+width,len(words))+1):
            form = words[start:stop]
            if form in entries:
                hits[start,stop].update(entries[form])
            if form in extra:
                hits[start,stop].update(extra[form])
    for b in (world.constructions or learned()).bind(words):
        label = 'ignore' if b.invariant else 'respect'
        hits[b.start,b.stop].add(('comparison',f'{label} {b.axis}'))
    for r in grammar.read(words):
        if r.name=='digits' and (clause:=measured(words,r)):
            hits[clause.span].add(('measurement',clause.label))
        if r.name in FILTERS and r.start and words[r.start-1]=='not':
            hits[r.start-1,r.stop].add(('negated filter','not '+r.name))
    return hits


def report(world,text,params=(),*,unknown_words,flow=None,matched=False,attempted=False):
    """Prefer bound occurrences, then whole phrases. Never infer a plan from a gap."""
    text = text.casefold()
    tokens = list(WORD.finditer(text))
    words = tuple(t[0] for t in tokens[:160])
    n = len(words)
    # Never join unrelated words across punctuation. A hyphen may join a compound.
    cuts = {i for i in range(1,n) if text[tokens[i-1].end():tokens[i].start()].strip()
            not in ('','-','_')}
    bound = {c.span:c for c in flow.readings if c.span} if flow else {}
    args = {w for name in params for w in WORD.findall(name.casefold())}
    hits = candidates(world,words)
    # Exact program spans outrank overlapping dictionary entries, even a longer
    # one. A repeated spelling elsewhere is independent of the bound occurrence.
    ends = {}
    for i,j in hits:
        if (not any(i<k<j for k in cuts)
                and not any(i<b and a<j for a,b in bound)):
            ends[i] = max(ends.get(i,0),j)
    for i,j in bound:
        ends[i] = j

    # A learned modifier in a new combination may change the meaning of a
    # recognized head. Keep the gap even if the head alone fit every example.
    _,_,modifiers,comparisons = catalog()
    for i in range(n):
        for form in comparisons:
            j = i+len(form)
            if (i not in ends and words[i:j]==form and not any(i<k<j for k in cuts)
                    and not any(i<b and a<j for a,b in bound)):
                ends[i] = j
    for i in range(n-1):
        if (i not in ends and i+1 not in cuts and words[i] in modifiers
                and words[i] not in args and i+1 in ends):
            ends[i] = ends[i+1]

    # If a connective joins comparisons, inspect the entire relation. Knowing
    # the parts alone cannot certify which relation holds at the boundary.
    for i,j in list(ends.items()):
        if words[i:j] not in comparisons or j+1>=n or words[j] not in ('and','or'):
            continue
        stop = ends.get(j+1)
        if not stop or (i,j) in bound or (j+1,stop) in bound:
            continue
        tail = hits.get((j+1,stop),())
        if words[j+1:stop] not in comparisons and not any(op in ('agree','distinct') for _,op in tail):
            continue
        if stop<n and words[stop]=='to' and stop not in cuts and stop not in ends:
            stop += 1
        if not any(i<k<stop for k in cuts):
            ends[i] = stop

    def boundary(i):
        w = words[i]
        return w in BREAKS or w in args or w in NUMBER_WORDS or w.isdecimal()

    def fixed(i):
        return i in ends and (ends[i]>i+1 or (i,ends[i]) in bound)

    rows = []
    unknown = set(unknown_words)
    truncated = len(tokens)>n
    i = 0
    while i<n:
        j = ends.get(i,i+1)
        if not fixed(i):
            if boundary(i) or (i not in ends and words[i] in HEADS):
                i += 1
                continue
            # Keep a novel modifier with its head, including type nouns. An
            # adjacent known operation is weak evidence for the whole phrase.
            if i not in ends or (j<n and j not in ends and words[j] not in HEADS
                                 and words[j] not in modifiers):
                while j<min(n,i+6) and j not in cuts and not boundary(j) and j not in ends:
                    j += 1
                    if words[j-1] in HEADS:
                        break
        phrase = ' '.join(words[i:j])
        evidence = hits.get((i,j),())
        clause = bound.get((i,j))
        operation = ''
        if clause:
            status = 'matched' if matched else 'contradicted'
            operation = clause.label
            source = 'rulelab' if clause.op=='rewrite' or clause.evidence.startswith('rulelab:') else 'flow'
        elif evidence:
            status = 'unbound' if attempted else 'recognized'
            source = ', '.join(sorted({src for src,_ in evidence}))
        else:
            status,source = 'unknown','gap'
        reading = ', '.join(sorted({name for _,name in evidence}))
        # For an unsupported compound, expose the smaller readings separately.
        parts = []
        if status=='unknown':
            for a in range(i,j):
                for b in range(a+1,j+1):
                    if (a,b) in hits:
                        parts.append(' '.join(words[a:b]))
        fragments = ' | '.join(parts)
        truncated |= len(phrase)>192 or len(reading)>120 or len(fragments)>120
        combination = status=='unknown' and j>i+1 and all(w[:96] not in unknown for w in words[i:j])
        rows.append(dict(start=i,stop=j,phrase=phrase[:192],status=status,source=source,
                         unknown_combination=combination,
                         reading=reading[:120],operation=operation,fragments=fragments[:120]))
        # Nested verified evidence stays queryable with its own exact offsets.
        i = min((a for a,b in bound if i<a<j),default=j)
    def phrases(*statuses):
        return list(dict.fromkeys(r['phrase'] for r in rows if r['status'] in statuses))
    return dict(phrases=rows,unknown_phrases=phrases('unknown'),unbound_phrases=phrases('unbound'),
                unknown_combinations=list(dict.fromkeys(r['phrase'] for r in rows if r['unknown_combination'])),
                unresolved_phrases=phrases('unknown','unbound','contradicted'),
                phrases_truncated=bool(truncated))
