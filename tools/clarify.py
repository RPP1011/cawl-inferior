"""Two grammars per vocabulary. Same observations, opposite precedence. No SCAN labels."""

import random, json, sys
from pathlib import Path
from itertools import permutations
from collections import Counter

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "src"))
from rulelab.notebook import Notebook


def run():
    rng = random.Random(404)
    result = Counter()
    for i in range(24):
        words = rng.sample([f"k{j}" for j in range(1200)], 10)
        atoms = words[:4]
        out = dict(zip(atoms, words[4:8]))
        join, rep = words[8:]
        k = rng.choice([2, 3, 4])
        rev = rng.choice([True, False])

        def order(a, b):
            return b + a if rev else a + b

        ex = list(out.items())
        for a, b in permutations(atoms[:2], 2):
            ex.extend(
                [
                    (" ".join([a, rep]), " ".join([out[a]] * k)),
                    (" ".join([a, join, b]), " ".join(order([out[a]], [out[b]]))),
                ]
            )
        prompts = [" ".join([a, join, b, rep]) for a, b in permutations(atoms, 2)]
        trial = prompts[-1]
        for inner in [False, True]:

            def answer(q):
                a, j, b, r = q.split()
                assert (j, r) == (join, rep)
                x = [out[a]]
                y = [out[b]]
                return " ".join(order(x, y * k) if inner else order(x, y) * k)

            book = Notebook()
            reply = book.submit(dict(teach=ex, run=trial))
            assert reply["accepted"] and "clarify" in reply
            q = reply["clarify"]["prompt"]
            assert (
                q in prompts and q != trial and answer(q) in reply["clarify"]["choices"]
            )
            hold = [p for p in prompts if p != q]
            guessed = [" ".join(book.g.predict(p.split())) for p in hold]
            update = book.submit(dict(teach=[[q, answer(q)]], extend=True))
            assert update["accepted"]
            after = [book.predict(p)["answer"] for p in hold]
            counts = dict(
                cases=len(hold),
                before=sum(s == answer(p) for s, p in zip(guessed, hold)),
                after=sum(s == answer(p) for s, p in zip(after, hold)),
            )
            result.update(languages=1, queries=1, **counts)
    return dict(result)


if __name__ == "__main__":
    print(json.dumps(run()))
