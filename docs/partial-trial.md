# Testing decisions under incomplete information

## Protocol

Reserve Pyperplan tasks 09 and 10 in each of the six domains in
[the earlier trial](procedure-trial.md). Keep all 12, including failures.
Use the same 4,000-state search limit per search and the pinned source
archive. Freeze the planner and driver before running these tasks.

This is a local adaptation of public, fully specified tasks. We introduce one
unknown bit about what the user wants. A yes means all the original goals.
A no waives the lexicographically first goal absent from the initial state,
if any. Add two final actions, each requiring its own answer and the
corresponding goal facts. Both establish a new terminal fact. Leave the
original actions and starting facts untouched.

* Start with neither answer. Compare the proposed routes to each other and
  independently check every original action and final goal in Pyperplan.
  Before the answer, permit only an applicable prefix shared by both proposed
  routes. Neither final action can begin early.
* Exercise both answers separately after the shared prefix. Resume through
  the named plan API, then check all transitions, the selected final action
  and the achieved goal. Count a missing route or a budget cutoff as a miss.
  Keep the two answers paired by task. Confirmations are simulated.
* Repeat the unknown phase with the previous planner using two independent
  checks for yes and no. Count whether it presents a single speculative
  route, lists both alternatives or exposes a step outside the new common
  prefix. A different first action alone does not prove an unsafe outcome.

Use separate unit tests for false, absent, retracted and conflicting reports,
tool replies, restart, multiple questions and the search limit. These controls
cannot establish general language understanding or reliability of real tools.
