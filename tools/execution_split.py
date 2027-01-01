"""Prepare only the buggy code and visible examples, or open the held-out fold for grading."""
from hashlib import sha256
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
QUIX = ROOT/"data/quixbugs.tar.gz"
SWE = ROOT/"data/swe-original.parquet"


def verify(path, digest):
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Wrong snapshot at {path}")


def quix(hidden=False):
    verify(QUIX, "b9f87db002c152e579f9fab860417b122ad9d7e6240f311dbf49082965151b1f")
    with tarfile.open(QUIX) as archive:
        paths = {m.name.partition("/")[2]:m for m in archive if m.isfile()}
        tasks = sorted(p for p in paths if p.startswith("json_testcases/") and p.endswith(".json"))
        assert len(tasks) == 31
        for task in tasks:
            name = Path(task).stem.lower()
            path = f"python_programs/{name}.py"
            lines = [line for line in archive.extractfile(paths[task]) if line.strip()]
            boundary = (len(lines)+1)//2
            fold = lines[boundary:] if hidden else lines[:boundary]
            cases = [dict(args=args, expect=expect) for args, expect in map(json.loads, fold)]
            source = dict(path=path, focus=name, text=archive.extractfile(paths[path]).read().decode())
            yield name, source, cases


def fresh_reports():
    import pyarrow.parquet as pq
    from fresh_swe import lite
    lite()  # verify both prior snapshots
    verify(SWE, "db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb")
    keys = ["instance_id", "base_commit"]
    prior = [r for group in ("verified", "lite")
             for r in pq.read_table(ROOT/f"data/swe-{group}.parquet", columns=keys).to_pylist()]
    seen = {k:{r[k] for r in prior} for k in keys}
    data = pq.read_table(SWE, columns=keys+["repo","problem_statement"]).to_pylist()
    fresh = [r for r in data if all(r[k] not in seen[k] for k in keys)]
    assert len(fresh) == 1542
    return fresh

