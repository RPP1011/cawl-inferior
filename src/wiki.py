"""Offline, inspectable factoid lookup over a local Simple English Wikipedia index."""
from contextlib import closing
from itertools import combinations
from pathlib import Path
import re
import sqlite3
import unicodedata

from world_data import Table

INDEX = Path(__file__).resolve().parents[1] / "data" / "wiki.db"
COLLECTION = "wiki_evidence"
ORIGIN = "wikipedia/20231101.simple"
STOP = set("""a an and are as at be been being by can could did do does for from had has have he her
him his how i in into is it its many much of on or she that the their there they this to was were
what when where which who whom whose why with would you your name named called""".split())
TOKEN = re.compile(r"[^\W_]+")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DATE = re.compile(rf"\b(?:\d{{1,2}} {MONTH} |{MONTH} \d{{1,2}},? |{MONTH} )?(?:1\d{{3}}|20\d\d)\b")
NUMBER = re.compile(r"\b(?:\d+(?:[,.]\d+)*(?: (?:million|billion|thousand))?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b")
CAP = r"[A-ZÀ-ÖØ-Þ][\w'’\-]*"
NAME = re.compile(rf"\b{CAP}(?: (?:of (?:the )?|de |van |von )?{CAP}){{0,5}}\b")
IGNORE = STOP | set("""also after before during later years first last some one other most more
this these those then however references early history life another other websites""".split())
GENERIC = set("""year date century city country state nation language capital government river island
continent place color planet ocean sea star man woman world
mountain musician player family movie film song show book school born died death write wrote first
last season number people population age live located founded""".split())


def tokens(text):
    plain = unicodedata.normalize("NFKD", text.lower())
    return TOKEN.findall("".join(c for c in plain if not unicodedata.combining(c)))


def terms(text):
    return list(dict.fromkeys(t for t in tokens(text)
                              if 2 <= len(t) <= 64 and t not in STOP))


def intent(question):
    q = question.lower()
    if re.search(r"\bwhat year\b|\bwhich year\b", q):
        return "year"
    if re.search(r"\bwhen\b|\bwhat date\b", q):
        return "date"
    if re.search(r"\bhow (?:many|much|long|tall|old|high)\b", q):
        return "number"
    if re.search(r"\bwhere\b|\b(?:what|which) (?:city|country|town|state|continent)\b", q):
        return "place"
    if re.search(r"\bwho\b|\bwhose\b", q):
        return "person"
    return "entity"


def leads(db, question, keys):
    """Try titles explicitly mentioned in the question, longest mention first."""
    words = tokens(question)[:24]
    spans = [" ".join(words[i:i+n]) for n in range(min(len(words), 7), 0, -1)
             for i in range(len(words)-n+1)
             if words[i] not in STOP and words[i+n-1] not in STOP
             and set(words[i:i+n]) & (set(keys) - GENERIC)]
    if not spans:
        return [], []
    sql = "SELECT title FROM pages WHERE title COLLATE NOCASE IN ("+",".join("?"*len(spans))+")"
    matches = sorted((r[0] for r in db.execute(sql, spans)), key=lambda t: (-len(t), t))
    titles = []
    rows = []
    for title in matches:
        if len(titles) >= 2 or any(title.lower() in t.lower() for t in titles):
            continue
        hit = db.execute("""SELECT title,body,page,part FROM passages
                            WHERE passages MATCH ? AND title=? AND part=0 LIMIT 1""",
                         ('title:"'+title.replace('"', '""')+'"',title)).fetchone()
        if hit:
            titles.append(title)
            rows.append(hit)
    return titles, rows


def phrase_rows(db, question):
    """A missing subject often appears beside a description quoted in the question."""
    query = " ".join(tokens(question))
    clause = re.match(r"^(?:what|which|who) (?:is|are|was|were) (?:the |a |an )?(.+)$", query)
    if not clause or not 2 <= len(terms(clause[1])) <= 7:
        return [], []
    phrase = 'body:"'+clause[1]+'"'
    hits = db.execute("""SELECT title,body,page,part FROM passages
                         WHERE passages MATCH ? ORDER BY rank LIMIT 4""", (phrase,)).fetchall()
    return hits, [dict(query=phrase, returned=len(hits))]


def retrieve(db, keys):
    """Require co-occurrence first. Back off with bounded queries over quoted tokens."""
    if not keys:
        return [], []
    quoted = ['"'+t+'"' for t in keys]
    queries = [" AND ".join(quoted)]
    # Prefer longer, more specific anchors when the full query does not match.
    anchors = sorted(quoted, key=len, reverse=True)[:5]
    for width in (3, 2):
        if width < len(keys):
            queries.append(" OR ".join("("+" AND ".join(pair)+")"
                                       for pair in combinations(anchors, width)))
    if len(keys) > 1:
        queries.append("title: ("+" OR ".join(anchors[:2])+")")
    sql = """SELECT title, body, page, part FROM passages
             WHERE passages MATCH ? AND rank MATCH 'bm25(3.0,1.0)'
             ORDER BY rank LIMIT 15"""
    attempts = []
    for query in queries:
        rows = db.execute(sql, (query,)).fetchall()
        attempts.append(dict(query=query, returned=len(rows)))
        if rows:
            return rows, attempts
    return [], attempts


def clean_name(match):
    name = re.sub(r"^(?:The|In|At|During|On|From|After|By|His|Her|When|It|He|She|Sir|Lord|Dame) ", "", match)
    return name.removesuffix("'s").removesuffix("’s")


def candidates(sentence, kind, question):
    """Suggest only contiguous, verbatim spans. Bonuses describe syntactic cues."""
    if kind in ("year", "date"):
        dates = list(DATE.finditer(sentence))
        for i, match in enumerate(dates):
            span = match[0][-4:] if kind == "year" else match[0]
            bonus = 0
            if "born" in question or "birth" in question:
                bonus = 5 if i == 0 else -2
            elif re.search(r"\b(?:die|died|death)\b", question):
                bonus = 5 if i == 1 or "died" in sentence[:match.start()].lower() else 0
            yield span, kind, bonus
    elif kind == "number":
        for match in NUMBER.finditer(sentence):
            yield match[0], "quantity", 0
    else:
        for match in NAME.finditer(sentence):
            name = clean_name(match[0])
            prefix = sentence[:match.start()].lower()
            rule, bonus = "name", 0
            if kind == "place" and re.search(r"\b(?:in|near|from|at|of|to|outside)\s+$", prefix):
                rule, bonus = "location", 2
                if re.search(r"(?:born|located|based|situated|lives?) (?:in|at) $", prefix):
                    bonus += 5
            elif kind == "person" and re.search(r"\b(?:by|married|played|named|called) $", prefix):
                rule, bonus = "agent", 4
            elif kind == "person" and re.search(r"\bby (?:\w+ ){1,4}$", prefix) and " " in name:
                rule, bonus = "agent", 4
            elif kind == "entity" and re.search(r"\b(?:is|are|was|were|called|named) $", prefix):
                rule, bonus = "predicate", 3
            elif match.start() == 0:
                rule, bonus = "subject", 1
            if kind == "person" and 1 <= name.count(" ") <= 3:
                bonus += 1
            yield name, rule, bonus


def propose(question, kind, keys, row, position, mentions):
    title, body, page, part = row
    wanted = set(keys)
    title_words = set(terms(title))
    covered = title_words & wanted
    text_hits = set(terms(body)) & wanted
    coverage = len(covered | text_hits) / len(wanted)
    if coverage < 0.4 and title not in mentions:
        return
    # All candidates in this passage share these retrieval factors.
    base = (5 * coverage + 2 * len(covered) / max(1, len(title_words))
            + 2 / (position+1) + int(part == 0)
            + (2 if title in mentions and not part else 0))
    best = (0, "", "none", "")
    excluded = set(tokens(question)) | IGNORE
    for i, sentence in enumerate(SENTENCE.split(body)):
        related = set(terms(sentence)) & wanted
        if not related and not covered:
            continue
        context = base + 2 * len(related) + int(i == 0 and not part)
        lower = sentence.lower()
        if any(t.lower() in lower for t in mentions):
            context += 3
        if not part and not i and kind in ("year", "date") and title in mentions:
            context += 5
        if related == wanted:
            context += 3
        if kind == "place" and title in mentions and not part and not i:
            context += 3
        if kind == "number" and related - title_words:
            context += 3
        if kind == "person" and " by " in lower:
            context += 2
        for span, rule, bonus in candidates(sentence, kind, question.lower()):
            words = set(tokens(span))
            if not words - excluded or words & wanted or len(span) > 120:
                continue
            if kind not in ("year", "date") and re.fullmatch(MONTH, span):
                continue
            score = context + bonus
            if kind == "person" and rule == "agent" and title in mentions and part == 0:
                score += 4
            if kind == "number" and title in mentions and part == 0:
                score += 4
            if kind == "number" and re.match(r"\d{4}$", span):
                score -= 4
            if kind == "number" and set(terms(sentence.split(span, 1)[1][:24])) & wanted:
                score += 3
            if span == title and not part:
                score += 1
            if score > best[0]:
                best = (score, span, rule, sentence)
    score, span, rule, sentence = best
    return dict(title=title[:512], body=body, page=page, part=part, score=round(score, 4),
                candidate=span, rule=rule, matched=" ".join(sorted(covered | text_hits))[:512],
                start=body.index(sentence)+sentence.index(span) if span else None,
                retrieval_rank=position+1)


def search(question):
    keys = terms(question)[:10]
    kind = intent(question)
    try:
        with closing(sqlite3.connect(INDEX.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            meta = dict(db.execute("SELECT name,value FROM metadata"))
            if meta.get("format") != "1" or meta.get("snapshot") != "20231101.simple":
                raise ValueError("Unsupported Wikipedia snapshot.")
            mentions, lead_rows = leads(db, question, keys)
            hits, attempts = retrieve(db, keys)
            phrase, phrase_trace = phrase_rows(db, question)
            attempts.extend(phrase_trace)
            hits = list(dict.fromkeys(phrase + hits + lead_rows))
            results = [result for pos, row in enumerate(hits)
                       if (result := propose(question, kind, keys, row, pos, mentions))]
            results.sort(key=lambda x: -x["score"])
            evidence = results[:5]
            for rank, row in enumerate(evidence, 1):
                url, = db.execute("SELECT url FROM pages WHERE id=?", (row["page"],)).fetchone()
                row["url"] = url if len(url) <= 512 else "https://simple.wikipedia.org/?curid="+str(row["page"])
                row["rank"] = rank
    except sqlite3.Error as exc:
        raise ValueError("Wikipedia index unavailable. Run tools/wiki_index.py --download.") from exc
    return evidence, dict(terms=keys, intent=kind, titles=mentions, searches=attempts, snapshot=meta["snapshot"])


def request(session, data):
    if isinstance(data,dict) and set(data)=={"fact"}:
        import wiki_facts
        return wiki_facts.answer(session,data["fact"])
    if not isinstance(data, dict) or set(data) != {"question"}:
        raise ValueError("Supply a Wikipedia question.")
    question = data["question"]
    if not isinstance(question, str) or not question.strip() or len(question) > 512:
        raise ValueError("Expected a question of 1 to 512 characters.")
    old = session.world.tables.get(COLLECTION)
    if old and old.origin != ORIGIN:
        raise ValueError("A user table already occupies wiki_evidence.")
    evidence, trace = search(question)
    table = Table.observe(COLLECTION, evidence, ORIGIN)
    proof = tuple((row["url"], f"/{ORIGIN}/{row['page']}/{row['part']}") for row in evidence)
    state = session.world.stage(tables={COLLECTION: Table(ORIGIN, table.rows, proof)})
    high = state.compute({"from": COLLECTION, "op": "max", "field": "score"})
    top = high["answer"] or 0
    plan = {"from": COLLECTION, "op": "select", "field": "candidate",
            "where": [["score", "=", top], ["score", ">", 0]]}
    result = state.compute(plan)
    trace.update(max_score=top, program=result["program"], graph=result["graph"])
    session.world = state
    answer = next(iter(result["answer"] or []), None)
    return dict(source="wiki", answer=answer, collection=COLLECTION,
                evidence=evidence, trace=trace, revision=state.revision)
