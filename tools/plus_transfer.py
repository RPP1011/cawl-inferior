"""Post-freeze synthetic transfer checks. Execute generated source in Cawl's sandbox only."""
import argparse
import json
import math
from pathlib import Path
from random import Random
import subprocess
import sys


PROMPTS = {
    "lanes": '''def lanes(marks):
    """Sort every fourth value starting at index two. Preserve all other marks.
    lanes([7,1,12,4,2,5,8,4,1,0,2]) -> [7,1,2,4,2,5,8,4,1,0,12]
    lanes([]) -> []
    """''',
    "ticks": '''def ticks(first, count):
    """Produce count values starting at first with a step of five.
    ticks(-7, 4) -> [-7, -2, 3, 8]
    ticks(8, 2) -> [8, 13]
    """''',
    "score": '''def score(code):
    """Return the product of even digits. Use -1 if there are none.
    score(627) -> 12
    score(931) -> -1
    score(405) -> 0
    """''',
    "tokens": '''def tokens(line, k):
    """Keep the words that contain exactly k digits.
    tokens("a31 b4 xy5 a0z0", 2) -> ["a31", "a0z0"]
    tokens("cc x2 a3", 0) -> ["cc"]
    tokens("3x q", 3) -> []
    """''',
    "points": '''def points(grid, marker):
    """Find coordinates of marker. Order by descending column then ascending row.
    points([[3,3],[3],[0,3,3]], 3) -> [(2,2),(0,1),(2,1),(0,0),(1,0)]
    points([[],[4]], 2) -> []
    """''',
    "rise": '''def rise(readings):
    """Smallest index whose value exceeds the previous reading, or -1.
    rise([9,2,3,1,5]) -> 2
    rise([5,3,3]) -> -1
    rise([]) -> -1
    """''',
    "level": '''def level(index):
    """Term of a sequence formed by summing the previous three terms.
    level(0) = 4
    level(1) = 1
    level(2) = 3
    level(4) = 12
    level(5) = 23
    """''',
    "magnitude": '''def magnitude(samples):
    """Sort the values at odd indices by increasing absolute value, preserving all other positions.
    magnitude([2,-9,3,1,4,-5]) -> [2,1,3,-5,4,-9]
    magnitude([0,3,0,-1]) -> [0,-1,0,3]
    """'''
}


def trials():
    random = Random(8763)
    levels = [4,1,3]
    for _ in range(24):
        levels.append(levels[-1]+levels[-2]+levels[-3])
    for i in range(20):
        marks = [random.randint(-50,50) for _ in range(i)]
        for key,start,step in (("lanes",2,4),("magnitude",1,2)):
            positions = list(range(start,i,step))
            reordered = marks[:]
            values = sorted((marks[j] for j in positions),key=abs if step==2 else None)
            for j,v in zip(positions,values):
                reordered[j] = v
            yield key,[marks],reordered
        first = random.randint(-100,100)
        yield "ticks",[first,i],list(range(first,first+5*i,5))
        code = random.randint(0,9999999)
        evens = [int(char) for char in str(code) if char in "02468"]
        yield "score",[code],math.prod(evens) if evens else -1
        words = [''.join(random.choices("89abcd",k=random.randint(1,6))) for _ in range(i)]
        k = i%4
        yield "tokens",["  ".join(words),k],[w for w in words if w.count("8")+w.count("9")==k]
        grid = [random.choices("xyz",k=random.randint(0,6)) for _ in range(i%8)]
        yield "points",[grid,"y"],[[r,c] for c in reversed(range(6)) for r,row in enumerate(grid)
                                    if c<len(row) and row[c]=="y"]
        yield "rise",[marks],next((j for j,(x,y) in enumerate(zip(marks,marks[1:]),1) if x<y),-1)
        yield "level",[i+6],levels[i+6]


def run(engine, prompts=PROMPTS, cases=trials, *, matches=None):
    sys.path.insert(0,str(engine.resolve()/"src"))
    from solve import Session
    from world_execution import Sandbox, validate
    commit = subprocess.check_output(["git","-C",engine,"rev-parse","HEAD"],text=True).strip()
    samples = {}
    report = {}
    for name,text in prompts.items():
        reply = Session().submit({"text":text})
        try:
            validate(reply["answer"],name)
            samples[name] = reply["answer"]
        except ValueError:
            pass
        report[name] = dict(submitted=name in samples,correct=0,total=0)
    with Sandbox() as box:
        for name,args,expected in cases():
            report[name]["total"] += 1
            if name in samples:
                result = box.call(samples[name],name,{"args":args})
                if ("value" in result and result["before"]==result["after"] and
                        (matches(result["value"],expected) if matches else result["value"]==expected)):
                    report[name]["correct"] += 1
    return dict(commit=commit,results=report,
                solved=sum(r["correct"]==r["total"] for r in report.values()),total=len(report))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("engine",type=Path)
    print(json.dumps(run(cli.parse_args().engine),indent=2))
