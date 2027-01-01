"""Read cited, typed assertions from a local, immutable Wikipedia facts database."""
from contextlib import closing
from pathlib import Path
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
