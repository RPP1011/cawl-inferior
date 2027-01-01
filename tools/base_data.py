"""Pinned data access for the nine benchmark families. No model code."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
FILES = json.loads((ROOT/"benchmarks/base/datasets.json").read_text())
DATA = ROOT/"data/base"


def verified(name,download=False):
    path = DATA/name
    spec = FILES[name]
    if download and not path.exists():
        DATA.mkdir(parents=True,exist_ok=True)
        with urlopen(spec["url"],timeout=180) as stream:
            content = stream.read()
        if sha256(content).hexdigest()!=spec["sha256"]:
            raise ValueError("Download digest mismatch for "+name)
        path.write_bytes(content)
    if sha256(path.read_bytes()).hexdigest()!=spec["sha256"]:
        raise ValueError("Snapshot changed for "+name)
    return path


def rows(name,columns=None):
    import pyarrow.parquet as pq
    f = pq.ParquetFile(verified(name+".parquet"))
    for batch in f.iter_batches(batch_size=64,columns=columns):
        yield from batch.to_pylist()


if __name__=="__main__":
    for name in FILES:
        print(verified(name,True))
