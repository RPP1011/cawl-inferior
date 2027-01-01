"""Post-freeze probes for unseen combinations. No generator or grade feeds back to Cawl."""
import argparse
import json
from pathlib import Path
from random import Random

from plus_transfer import run


PROMPTS = {
    'tag': '''def tag(value):
    """Write a hex number with suffix '-x'.
    tag(19) # returns "13-x"
    tag(255) # returns "ff-x"
    """''',
    'report': '''def report(text):
    """If there are any digits, use upper case. Otherwise reverse the string.
    report("a8g") => "A8G"
    report("easy") => "ysae"
    report("5?uc") => "5?UC"
    """''',
    'route': '''def route(k, left, right):
    """If k is odd choose left, otherwise right.
    route(5, "blue", "red") -> "blue"
    route(2, "ink", "water") -> "water"
    """''',
    'rare': '''def rare(labels):
    """Return a dictionary of the least frequent labels and their counts.
    rare(["fox","oak","red","red"]) -> {"fox":1, "oak":1}
    rare(["a","a"]) -> {"a":2}
    rare([]) -> {}
    """''',
    'bounds': '''def bounds(data):
    """Return the largest odd and smallest even reading as a tuple. Use None if absent.
    bounds([5,2,7,8]) -> (7, 2)
    bounds([3]) -> (3, None)
    bounds([]) -> (None, None)
    """''',
    'offset': '''def offset(readings):
    """Return a list of signed differences between adjacent measurements.
    offset([3,8,-2]) -> [5,-10]
    offset([9,4]) -> [-5]
    """''',
    'gates': '''def gates(x, y):
    """Apply binary AND to corresponding bits of the strings.
    gates("1101","1001") -> "1001"
    gates("010","101") -> "000"
    """''',
    'label': '''def label(x, y):
    """If x is less than y return None. Otherwise use the ceiling of their average.
    label(5,2) -> 4
    label(2,3) -> None
    label(4,4) -> 4
    """''',
    'contribution': '''def contribution(data):
    """Return the sum of each reading multiplied by its one-based position.
    contribution([3,1,4]) -> 17
    contribution([5,2]) -> 9
    contribution([]) -> 0
    """''',
    'scale': '''def scale(xs):
    """Normalize each entry by the largest value.
    scale([5,2,1]) -> [1,0.4,0.2]
    scale([4,2,2]) -> [1,0.5,0.5]
    """''',
    'cross': '''def cross(x, y):
    """Return the sum of squared differences between corresponding entries.
    cross([1,4],[4,2]) -> 13
    cross([1],[1]) -> 0
    cross([5,1],[4,2]) -> 2
    """''',
    'edge': '''def edge(numbers):
    """If the first reading is negative return the maximum, otherwise return the minimum.
    edge([-3,5,2]) -> 5
    edge([9,1,4]) -> 1
    edge([-1,-4,-5]) -> -1
    """'''
}


def cases():
    rng = Random(24017)
    for i in range(24):
        n = rng.randrange(10000)
        yield 'tag', [n], '%x-x' % n
        text = ''.join(rng.choices('Abc!?2' if i%2 else 'aZxy!', k=i))
        yield 'report', [text], text.upper() if '2' in text else text[::-1]
        yield 'route', [i-12, text, 'x'], text if i%2 else 'x'
        labels = rng.choices(['a', 'b', 'c', 'd', 'e'], k=i)
        counts = {x:labels.count(x) for x in labels}
        yield 'rare', [labels], {x:v for x,v in counts.items() if v==min(counts.values())}
        data = [rng.randint(-40,40) for _ in range(i)]
        ordered = sorted(data)
        yield 'bounds', [data], [next((x for x in reversed(ordered) if x%2), None),
                                 next((x for x in ordered if not x%2), None)]
        yield 'offset', [data], [data[j]-data[j-1] for j in range(1,i)]
        a,b = rng.randrange(2**14),rng.randrange(2**14)
        bits = lambda x: format(x, '014b')
        yield 'gates', [bits(a),bits(b)], bits(a & b)
        x,y = rng.randrange(100),rng.randrange(100)
        yield 'label', [x,y], (x+y+1)//2 if x>=y else None
        yield 'contribution', [data], sum(sum(data[j:]) for j in range(i))
        positive = [abs(x)+1 for x in data]+[1]
        yield 'scale', [positive], [x/sorted(positive)[-1] for x in positive]
        other = data[::-1]
        yield 'cross', [data,other], sum((data[j]-other[j])**2 for j in range(i))
        series = data or [0]
        yield 'edge', [series], sorted(series)[-1 if series[0]<0 else 0]


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('engine',type=Path)
    engine = cli.parse_args().engine
    print(json.dumps({'new':run(engine,PROMPTS,cases), 'previous':run(engine)},indent=2))
