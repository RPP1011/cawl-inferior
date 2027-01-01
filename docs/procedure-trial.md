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
