"""Show how one transcript connects to a Python definition in the current session."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


def run():
    s=Session()
    raw={"terminal":'lamp maps to box\ncat maps to jar\nFile "/tmp/src/m.py", line 2, in make',
         "files":{"src/m.py":"def make():\n    bus.attach('lamp', build)\n    bus.attach('cat', run)\n"}}
    observations=s.submit({"world":{"raw":raw,"collection":"raw_relations"}})
    query="Select object in raw_relations where subject = lamp"
    objects=s.submit({"text":query})
    program={"from":"raw_relations","op":"select","field":"object","where":[["relation","=","frame"]]}
    frame=s.submit({"world":{"program":program}})
    return dict(input=raw,patterns=s.submit({"world":{"collection":"raw_patterns"}})["rows"],
                evidence=[dict(row=r,proof=p) for r,p in zip(observations["rows"],observations["proof"],strict=True)
                          if r["kind"] in ("frame","induced")],
                query=query,objects=objects["answer"],program=program,frame=frame["answer"])


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
