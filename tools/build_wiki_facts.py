"""Materialize small, sourced relations from Simple Wikipedia leads without question data."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from wiki_index import DATA, WIKIPEDIA

MONTHS = "January February March April May June July August September October November December".split()
DATE = r"(?:[1-9]|[12]\d|3[01]) (?:%s) \d{4}" % "|".join(MONTHS)
LIFE = re.compile(r"^[^()]{1,120}\((?:(?:born )?(?P<birth>"+DATE+r"))"
                  r"(?: [–—-] (?P<death>"+DATE+r"))?\) (?:is|was) an? ")
PLACE = r"(?P<obj>[A-Z][^(),.;!?]{1,65}?)(?=[,.;]|$)"
RELATIONS = {
    "capital_of": re.compile(r"is the capital(?: and largest)?(?: city)? of (?:the )?"+PLACE),
    "country_in": re.compile(r"is a (?:landlocked |sovereign |small |island )?country in "+PLACE),
    "written_by": re.compile(r"is an? (?:[\w-]+ ){0,4}(?:novel|book|play|poem|story) (?:written )?by "+PLACE),
}


def valid(value):
    day,month,year = value.split()
    try:
        return date(int(year), MONTHS.index(month)+1, int(day))
    except ValueError:
        return None


def extract(title, text, titles):
    """Emit only plain, unambiguous date shapes or exact object titles."""
    lead = " ".join(text.split())
    match = LIFE.match(lead)
    if match and (match["death"] or "(born " in match[0]):
        birth = valid(match["birth"])
        death = valid(match["death"]) if match["death"] else None
        if birth and (not match["death"] or (death and death >= birth)):
            yield "born_on", match["birth"]
            if death:
                yield "died_on", match["death"]
        return
    name = title.split(" (")[0]
    if not lead.startswith(name+" "):
        return
    tail = re.sub(r"^\([^()]{0,90}\) ", "", lead[len(name)+1:])
    for relation, regex in RELATIONS.items():
        if (m := regex.match(tail)) and m["obj"] in titles and m["obj"]!=title:
            yield relation, m["obj"]


def build(database, output):
    if output.exists():
        raise FileExistsError(output)
    counts = Counter()
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        tmp = Path(folder)/"facts.db"
        with closing(sqlite3.connect(database.resolve().as_uri()+"?mode=ro", uri=True)) as kb, \
                closing(sqlite3.connect(tmp)) as out:
            meta = dict(kb.execute("SELECT name,value FROM metadata"))
            if meta.get("sha256") != WIKIPEDIA[1] or meta.get("snapshot")!="20231101.simple":
                raise ValueError("Expected the pinned Simple Wikipedia passage index.")
            titles = {r[0] for r in kb.execute("SELECT title FROM pages")}
            out.executescript("""
                CREATE TABLE facts(subject TEXT, relation TEXT, object TEXT, page INTEGER,
                                   url TEXT, quote TEXT, PRIMARY KEY(subject,relation,object));
                CREATE TABLE metadata(name TEXT PRIMARY KEY, value TEXT);
            """)
            out.executemany("INSERT INTO metadata VALUES (?,?)", meta.items())
            statement = """SELECT p.title, p.id, p.url, s.body FROM passages s
                           JOIN pages p ON p.id=s.page WHERE s.part=0"""
            for title, page, url, text in kb.execute(statement):
                if len(title)>250 or len(url)>512:
                    continue
                for relation, obj in extract(title,text,titles):
                    out.execute("INSERT INTO facts VALUES (?,?,?,?,?,?)",(title,relation,obj,page,url,text))
                    counts[relation]+=1
            out.execute("CREATE INDEX reverse ON facts(object,relation)")
            subjects = out.execute("SELECT count(distinct subject) FROM facts").fetchone()[0]
            out.commit()
        tmp.replace(output)
    return dict(articles=len(titles), subjects=subjects, facts=sum(counts.values()), by_relation=counts)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index",type=Path,default=DATA/"wiki.db")
    parser.add_argument("--output",type=Path,default=DATA/"wiki-facts.db")
    args = parser.parse_args()
    print(json.dumps(build(args.index,args.output),indent=2,sort_keys=True))
