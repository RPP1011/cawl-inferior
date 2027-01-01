"""Build the read-only Simple English Wikipedia index. No question data enters it."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WIKIPEDIA = ("wikimedia/wikipedia/resolve/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/"
             "20231101.simple/train-00000-of-00001.parquet",
             "31bded16768a47c286becd292079122f5d7d4397a17b87d4250a00ccd581e6f0")


def verified(file, spec, download):
    url, expected = spec

    def check(path):
        with path.open("rb") as f:
            h = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError("Invalid checksum for " + str(file))

    if file.is_file() or not download:
        check(file)
    else:
        file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=file.parent) as temp:
            candidate = Path(temp) / "download"
            with urlopen("https://huggingface.co/datasets/" + url, timeout=120) as src:
                with candidate.open("wb") as out:
                    for block in iter(lambda: src.read(1024 * 1024), b""):
                        out.write(block)
            check(candidate)
            candidate.replace(file)
    return file


def passages(text):
    """Fit the world model's 512-character fields. Prefer sentence boundaries."""
    pending = ""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text.strip()):
        if not sentence:
            continue
        if len(pending) + len(sentence) + 1 > 500 and pending:
            yield pending
            pending = ""
        while len(sentence) > 500:
            end = sentence.rfind(" ", 0, 501)
            if end <= 0:
                end = 500
            yield sentence[:end]
            sentence = sentence[end:].lstrip()
        pending = (pending + " " + sentence).strip()
    if pending:
        yield pending


def articles(parquet):
    from pyarrow.parquet import ParquetFile
    for batch in ParquetFile(parquet).iter_batches(batch_size=1000, use_threads=False):
        yield from batch.to_pylist()


def build(target, records):
    if target.exists():
        raise FileExistsError("Choose a new index path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        path = Path(temp) / "wiki.db"
        db = sqlite3.connect(path)
        try:
            db.executescript("""
                PRAGMA journal_mode=off;
                PRAGMA synchronous=off;
                PRAGMA cache_size=-64000;
                CREATE TABLE pages(id INTEGER PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL);
                CREATE VIRTUAL TABLE passages USING fts5(
                    title, body, page UNINDEXED, part UNINDEXED,
                    tokenize='porter unicode61 remove_diacritics 2');
                CREATE TABLE metadata(name TEXT PRIMARY KEY, value TEXT);
            """)
            pages = count = 0
            for article in records:
                page = int(article["id"])
                title, url = article["title"], article["url"]
                db.execute("INSERT INTO pages VALUES (?,?,?)", (page, title, url))
                pages += 1
                for part, body in enumerate(passages(article["text"])):
                    db.execute("INSERT INTO passages VALUES (?,?,?,?)", (title, body, page, part))
                    count += 1
                if pages % 10000 == 0:
                    db.commit()
            db.execute("CREATE UNIQUE INDEX titles ON pages(title COLLATE BINARY)")
            db.execute("CREATE INDEX folded ON pages(title COLLATE NOCASE)")
            db.execute("INSERT INTO passages(passages) VALUES ('optimize')")
            db.execute("INSERT INTO passages(passages) VALUES ('integrity-check')")
            stats = dict(articles=pages, passages=count, format=1, snapshot="20231101.simple",
                         sha256=WIKIPEDIA[1])
            db.executemany("INSERT INTO metadata VALUES (?,?)", stats.items())
            db.commit()
        finally:
            db.close()
        path.replace(target)
    return dict(stats, index_bytes=target.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--parquet", type=Path, default=DATA / "simple.parquet")
    parser.add_argument("--output", type=Path, default=DATA / "wiki.db")
    args = parser.parse_args()
    source = verified(args.parquet, WIKIPEDIA, args.download)
    print(json.dumps(build(args.output, articles(source))))
