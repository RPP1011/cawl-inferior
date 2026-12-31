"""Run Cawl Inferior on a few small examples, offline."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from solve import Session
from concepts.induce import captions


def scene_groups():
    # Alternative names for the same object occur in different descriptions.
    for names, place in [
        (("dax", "kivo", "mep"), "river"),
        (("zil", "naro", "wug"), "gate"),
        (("tem", "luno", "pav"), "pond"),
    ]:
        for i in range(10):
            article = ("a", "the", "one")[i % 3]
            yield [f"{article} {name} by the {place}" for name in names]


def main():
    session = Session()
    print("Cawl Inferior\n")
    examples = [
        ["red", "R"],
        ["blue", "B"],
        ["white", "W"],
        ["gold", "G"],
        ["red twice", "R R"],
        ["blue twice", "B B"],
        ["red after blue", "B R"],
        ["blue after red", "R B"],
    ]
    target = "white after gold twice"
    step = session.submit({"teach": examples, "run": target})
    print("1. Learning a grammar")
    print("   " + "   ".join(f"{x} → {y}" for x, y in examples[:4]))
    print("   " + "   ".join(f"{x} → {y}" for x, y in examples[4:]))
    print(f"   Request   {target}")
    question = step["clarify"]["prompt"]
    print(f"   Cawl asks   {question}  →  {' or '.join(step['clarify']['choices'])}?")
    # The teacher chooses the interpretation where only the second noun repeats.
    reply = min(step["clarify"]["choices"], key=len)
    print(f"   Teacher   {reply}")
    result = session.submit(
        {"teach": [[question, reply]], "extend": True, "run": target}
    )
    print(f"   Cawl   {target}  →  {result['answer']}\n")

    print("2. Inferring a formula")
    rows = [
        [["4", "1", "3"], "15"],
        [["2", "4", "5"], "30"],
        [["1", "2", "7"], "21"],
        [["8", "3", "2"], "22"],
    ]
    formula = session.submit({"examples": rows, "rows": [["3", "2", "4"]]})
    print(f"   {formula['formula']}  →  {formula['answers'][0]} for (3, 2, 4)\n")

    print("3. Tracking events")
    story = "Nora went to the garden. Nora went to the kitchen. Where is Nora?"
    print(
        "   " + story + "  →  " + session.submit({"understand": story})["answer"] + "\n"
    )

    print("4. Grouping names from descriptions of the same scene")
    groups = list(scene_groups())
    print("   " + " / ".join(groups[0]))
    for group in captions(groups):
        print("   " + ", ".join(group))

    print("\n5. Writing Python from examples")
    prompt = 'def total(values):\n    """Return the sum of all the numbers.\n    total([2, 4]) -> 6\n    total([5, 9]) -> 14\n    """'
    print(session.submit({"text": prompt})["answer"])


if __name__ == "__main__":
    main()
