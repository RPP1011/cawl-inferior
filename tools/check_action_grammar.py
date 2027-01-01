"""Contrast identical inputs under opposite teachings. No hosted models or tools."""
from itertools import permutations, product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session

VERBS = {"send":"dispatch", "review":"inspect", "wrap":"pack", "weigh":"measure"}
OBJECTS = ["lamp","parcel","folder"]
LINKS = ["before","after","zorf","dax","luma","mip"]


def training(word, swap):
    def join(a,b):
        return b+" "+a if swap else a+" "+b
    return [list(kv) for kv in VERBS.items()] + [
        ["red","box"], ["blue","crate"], ["review red","inspect box"], ["send blue","dispatch crate"],
        [f"send {word} review",join("dispatch","inspect")],
        [f"review {word} send",join("inspect","dispatch")],
        [f"send red {word} review",join("dispatch box","inspect")],
        [f"send {word} review red",join("dispatch","inspect box")]]


def setup():
    session=Session()
    param={"name":"item","from":"inventory","field":"id"}
    actions={name:{"parameters":[param],"adds":[name+" $item"]} for name in VERBS.values()}
    session.submit({"world":{"actions":actions,"observe":{"inventory":[{"id":obj} for obj in OBJECTS]}}})
    return session


def trial():
    for link in LINKS:
        forward,backward=setup(),setup()
        for s,reverse in [(forward,False),(backward,True)]:
            if not s.submit({"teach":training(link,reverse)})["accepted"]:
                raise RuntimeError("Rejected demonstration set")
        for a,b in permutations(VERBS,2):
            for x,y in product(OBJECTS,repeat=2):
                text=f"{a} {x} {link} {b} {y}"
                left=forward.submit({"procedure":text})
                right=backward.submit({"procedure":text})
                truth=[VERBS[a]+" "+x,VERBS[b]+" "+y]
                passed=(left["answer"]==truth and right["answer"]==truth[::-1]
                        and all(r["reading"]["grammar"]["trace"] for r in (left,right)))
                yield dict(text=text,expected=truth,forward=left["answer"],reverse=right["answer"],passed=passed)


if __name__=="__main__":
    records=list(trial())
    unknown=setup()
    unknown.submit({"teach":training("zorf",True)})
    probes=["review missing", "send lamp then review folder", "review lamp before send lamp",
            "ship lamp zorf review lamp", "send lamp zorf wrap", "send crate"]
    controls=[unknown.submit({"procedure":x})["status"] for x in probes]
    example=unknown.submit({"procedure":"send lamp zorf review folder"})
    result=dict(pairs=len(records),correct=sum(r["passed"] for r in records),controls=dict(zip(probes,controls)),
                example=dict(teach=training("zorf",True),result=example),records=records)
    with Path(sys.argv[1]).open("x") as f:
        json.dump(result,f,sort_keys=True,ensure_ascii=False)
        f.write("\n")
    print(result["correct"],len(records),controls)
