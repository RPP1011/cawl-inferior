"""Read cited, typed assertions from a local, immutable Wikipedia facts database."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3

from world_data import Table

INDEX = Path(__file__).resolve().parents[1]/"data/wiki-facts.db"
COLLECTION = "wiki_facts"
ORIGIN = "wikipedia/20231101.simple/facts"
RELATIONS = {"capital_of", "country_in", "written_by", "born_on", "died_on"}


def observe(request):
    if not isinstance(request,dict) or set(request)-{"subject","path"}:
        raise ValueError("Supply an article title and an optional relation path.")
    subject = request.get("subject")
    path = request.get("path",[])
    if (not isinstance(subject,str) or not 0 < len(subject.strip()) <= 250
            or not isinstance(path,list) or len(path)>4
            or not all(isinstance(p,str) and p.removeprefix("^") in RELATIONS for p in path)):
        raise ValueError("Use an exact title and at most four known relations. Prefix ^ for the inverse.")
    rows, proof = [], []
    frontier = [(subject, ())]
    try:
        with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            if dict(db.execute("SELECT name,value FROM metadata")).get("snapshot")!="20231101.simple":
                raise ValueError("Unexpected facts index version.")
            for hop, step in enumerate(path or [""],1):
                reverse = step.startswith("^")
                column = "object" if reverse else "subject"
                following = []
                for entity, prior in frontier:
                    sql = f"SELECT subject,relation,object,page,url,quote FROM facts WHERE {column}=?"
                    args = [entity]
                    if step:
                        sql+=" AND relation=?"
                        args.append(step.removeprefix("^"))
                    for src,rel,obj,page,url,quote in db.execute(sql+" ORDER BY subject,relation,object",args):
                        if len(rows)>=64:
                            raise ValueError("Path has too many results. Choose a narrower subject.")
                        value = src if reverse else obj
                        rows.append(dict(hop=hop,subject=src,relation=rel,object=obj,
                                         value=value,page=page,url=url,quote=quote))
                        origins = (*prior, url, f"/{ORIGIN}/{page}/0")
                        proof.append(origins)
                        following.append((value,origins))
                frontier = following
    except sqlite3.Error as exc:
        raise ValueError("Wikipedia facts unavailable. Run tools/build_wiki_facts.py.") from exc
    table = Table.observe(COLLECTION,rows,ORIGIN)
    return {COLLECTION:Table(ORIGIN,table.rows,tuple(proof))}


def parse(question):
    """Map a bounded factoid grammar to the same directed paths as the world interface."""
    q = " ".join(question.strip().rstrip("?").split())
    date = re.fullmatch(r"(when|(?:in )?(?:what|which) year|(?:on )?what date) "
                        r"(?:was|is|did) (.+?) (?:get )?(born|die|died)",q,re.I)
    if date:
        subject = date[2]
        rel = "born_on" if date[3].lower()=="born" else "died_on"
        via = re.fullmatch(r"(?:the )?(?:author|writer) of (.+)",subject,re.I)
        return (via[1] if via else subject), (["written_by"] if via else [])+[rel], "year" in date[1].lower()
    for pattern, relation in (
        (r"(?:who (?:wrote|authored|is the author of|was the author of)) (.+)", "written_by"),
        (r"(?:what|which city) is the capital(?: city)? of (?:the )?(.+)", "^capital_of"),
        (r"(.+) is the capital(?: city)? of (?:which|what) country", "capital_of"),
        (r"what continent is (.+) (?:located )?in", "country_in"),
    ):
        if m:=re.fullmatch(pattern,q,re.I):
            return m[1],[relation],False


def answer(session, question):
    if not isinstance(question,str) or not 0<len(question.strip())<=512:
        raise ValueError("Expected a short fact question.")
    request = parse(question)
    subject, path, year = request or ("",[],False)
    if request:
        # Ask for a unique title ignoring ASCII case. A collision requires an exact match.
        try:
            with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
                col = "object" if path[0].startswith("^") else "subject"
                names = db.execute(f"SELECT DISTINCT {col} FROM facts WHERE {col}=? COLLATE NOCASE LIMIT 2",
                                   (subject,)).fetchall()
                if len(names)==1:
                    subject = names[0][0]
        except sqlite3.Error as exc:
            raise ValueError("Wikipedia facts unavailable. Run tools/build_wiki_facts.py.") from exc
    tables = (observe(dict(subject=subject,path=path)) if request else
              {COLLECTION:Table.observe(COLLECTION,[],ORIGIN)})
    state = session.world.stage(tables=tables)
    plan = {"from":COLLECTION,"op":"select","field":"value","where":[["hop","=",len(path)]]}
    result = state.compute(plan)
    endpoints = set(result["answer"] or [])
    value = next(iter(endpoints)) if len(endpoints)==1 else None
    session.world = state
    return dict(source="wiki_facts",answer=value[-4:] if year and value else value,
                evidence=result["evidence"],collection=COLLECTION,
                trace=dict(subject=subject,path=path,year=year,graph=result["graph"],
                           endpoints=len(endpoints),program=result["program"]))
