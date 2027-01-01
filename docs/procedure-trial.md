# Testing procedure transfer

## Protocol fixed before the first run

Use `task01.pddl` through `task04.pddl` in each of six domains in the
[Pyperplan benchmark collection](https://github.com/aibasel/pyperplan/tree/586b99f060bfe457f359aa8b4bae1a299fa4e8c7/benchmarks).
Use blocks, gripper, logistics, miconic, movie and satellite. Include failures in
the denominator. Use separate hand-written examples for development and freeze
the planner before running these 24 cases.

* Pyperplan 2.1 parses PDDL and instantiates the supplied actions. Disable its
  backward relevance pruning. Cawl receives only the initial facts, goal facts
  and concrete transitions. No supplied solution or external planning algorithm
  participates in search.
* Run fresh sessions on the original problem, an opaque relabeling of all actions
  and facts with shuffled rule order, and a negative control with an unreachable
  goal. Map each nonempty plan back and replay each step with Pyperplan's own
  applicability, effects and goal checker. Reject invalid plans.
* Score the fraction solved, the paired success rate on both labelings and
  the negative control abstentions. No named domain branches in the planner.
  This measures planning over formal procedures. It does not measure extraction
  from arbitrary prose, live performance of actions or software repair.
* In a separate software check, index installed distributions statically and
  compare a small set of public API names with source definitions. Keep library
  metadata separate from evidence that a dependency is installed in an execution
  environment. Test the same world-query prerequisites on non-code observations.

## Results

The first trial on tasks 01–04 used planner commit `2149db8` with driver
`8a73ec7`. After seeing those results we ran the next four tasks per domain
with the same planner and budget. We selected these early instances in file
order. They are generally easier than larger problems in the full collection.

| Trial | Independent replay | Renamed and shuffled | Impossible goals rejected | Most states retained |
|---|---:|---:|---:|---:|
| [01–04](../benchmarks/procedures/first.jsonl) | 24/24 | 24/24 | 24/24 | 648 |
| [05–08](../benchmarks/procedures/scaling.jsonl) | 24/24 | 24/24 | 24/24 | 3,018 |

The original plans used 895 actions and the opaque plans used 899. Replay
checked each transition against the supplied world and every final goal.
There were 48 distinct tasks. The other forms are paired checks. The
impossible condition is particularly simple because the added fact has no
producer. A separate unit test covers mutually exclusive goals whose individual
facts each have a producer.

## Reproduce

```sh
python3 -m pip install pyperplan==2.1
mkdir -p data
curl -fLsS https://codeload.github.com/aibasel/pyperplan/tar.gz/586b99f060bfe457f359aa8b4bae1a299fa4e8c7 -o data/procedures.tar.gz
python3 -B tools/benchmark_procedures.py data/first.jsonl
python3 -B tools/benchmark_procedures.py --first 5 data/scaling.jsonl
```

The driver verifies the archive before reading only the named PDDL files. It
writes one record per instance, including both plans decoded to original
action names, the independent replay results and search sizes.
