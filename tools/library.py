"""Build the read-only retrieval library from verified source files."""

import sys, zipfile, duckdb, sqlite3
from pathlib import Path

kb = Path("kb")
data_dir = Path(sys.argv[1])
out = kb / "library.build"
if out.exists():
    out.unlink()
db = sqlite3.connect(out)
db.executescript("""pragma journal_mode=off; pragma synchronous=off; pragma temp_store=memory;pragma cache_size=-192000;
create table docs(title text collate nocase, body text, src text);
create virtual table inv using fts5(title,body,tokenize='porter unicode61',content='docs',detail=column);
""")


def add(rows):
    db.executemany("insert into docs values (?,?,?)", rows)
    db.commit()


def wn():
    with zipfile.ZipFile(data_dir / "wordnet.zip") as z:
        for typ in ("noun", "adj", "verb", "adv"):
            for line in z.read("wordnet/data." + typ).decode().splitlines():
                if not line[0].isdigit():
                    continue
                cols, s = line.split("|", 1)
                a = cols.split()
                names = [x.replace("_", " ") for x in a[4 : 4 + 2 * int(a[3], 16) : 2]]
                gloss = s.split('; "')[0].strip()
                for name in names[:4]:
                    extra = ", ".join(t for t in names[:4] if name != t)
                    yield name, gloss + (" (" + extra + ")" if extra else ""), "WordNet"


add(wn())
print("dictionary ready", flush=True)
duckdb.sql("set threads=2")
con = duckdb.connect()
con.execute("set threads=2")
data = con.execute(
    "select title,substring(text,1,1650),url from read_parquet(?)",
    [str(data_dir / "simple.parquet")],
)
while rows := data.fetchmany(8000):
    add(rows)
db.execute("create index head on docs(title)")
db.commit()
print("articles ready", flush=True)
db.execute("insert into inv(rowid,title,body) select rowid,title,body from docs")
db.commit()
print(db.execute("select count(*) from docs").fetchone())
db.close()
out.replace(kb / "library.db")
