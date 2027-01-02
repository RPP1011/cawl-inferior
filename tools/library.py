"""Build the read-only retrieval library from verified source files."""
import argparse
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

PARTS = ("noun", "adj", "verb", "adv")


def dictionary(db, archive):
    """Index every lemma and retain the part of speech and source sense ID."""
    db.executescript("""
        create table wordnet(entry integer primary key, part text, offset text, sense integer);
        create table inflections(form text, part text, lemma text, primary key(form,part,lemma)) without rowid;
        create table licenses(source text primary key, notice text);
    """)
    db.execute("insert into licenses values (?,?)", ("WordNet", archive.read("wordnet/LICENSE").decode()))
    for part in PARTS:
        ranks = {}
        for line in archive.read("wordnet/index."+part).decode().splitlines():
            if line.startswith(" "):
                continue
            fields = line.split()
            for rank, offset in enumerate(fields[-int(fields[2]):], 1):
                ranks[fields[0],offset] = rank

        for line in archive.read("wordnet/data."+part).decode().splitlines():
            if not line[0].isdigit():
                continue
            columns, description = line.split("|", 1)
            fields = columns.split()
            offset = fields[0]
            # The adjective markers (a), (p) and (ip) are usage restrictions.
            # Preserve distinct senses and merge case variants of the same lemma.
            names = {}
            for raw in fields[4:4+2*int(fields[3],16):2]:
                name = re.sub(r"\((?:a|p|ip)\)$", "", raw) if part=="adj" else raw
                names.setdefault(name.casefold(),name.replace("_"," "))
            gloss = description.split('; "')[0].strip()
            if not gloss:
                raise ValueError(f"Empty definition for {part}:{offset}")
            for key,title in names.items():
                synonyms = ", ".join(other for other in names.values() if other!=title)
                body = gloss + (" ("+synonyms+")" if synonyms else "")
                row = db.execute("insert into docs values (?,?,'WordNet')",(title,body))
                db.execute("insert into wordnet values (?,?,?,?)",
                           (row.lastrowid,part,offset,ranks.pop((key,offset))))
        if ranks:
            raise ValueError(f"Unindexed {part} senses: {len(ranks)}")

        for line in archive.read("wordnet/"+part+".exc").decode().splitlines():
            form,*bases = line.split()
            for base in bases:
                db.execute("insert or ignore into inflections values (?,?,?)",
                           (form.replace("_"," "),part,base.replace("_"," ")))
    db.commit()


def articles(db, path):
    import duckdb
    with duckdb.connect(config={"threads":2}) as con:
        rows = con.execute("select title,substring(text,1,1650),url from read_parquet(?)",[str(path)])
        while batch := rows.fetchmany(8000):
            db.executemany("insert into docs values (?,?,?)", batch)
            db.commit()


def build(data, target, *, dictionary_only=False):
    if dictionary_only and target.exists():
        raise ValueError("Dictionary-only build requires a new destination to preserve existing articles.")
    out = target.with_suffix(".build")
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    try:
        db.executescript("""
            pragma journal_mode=off; pragma synchronous=off; pragma temp_store=memory;
            pragma cache_size=-192000;
            create table docs(title text collate nocase, body text, src text);
            create virtual table inv using fts5(title,body,tokenize='porter unicode61',content='docs',detail=column);
        """)
        with ZipFile(data / "wordnet.zip") as archive:
            dictionary(db, archive)
        print("dictionary ready", flush=True)
        if not dictionary_only:
            articles(db, data / "simple.parquet")
        db.execute("create index head on docs(title)")
        db.execute("insert into inv(rowid,title,body) select rowid,title,body from docs")
        db.commit()
        print(db.execute("select count(*) from docs").fetchone())
    finally:
        db.close()
    out.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data",type=Path)
    parser.add_argument("--dictionary-only",action="store_true")
    args = parser.parse_args()
    build(args.data,Path("kb/library.db"),dictionary_only=args.dictionary_only)
