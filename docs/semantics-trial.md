# Grammar migration and action learning trial

## Protocol

Compare against `8bc31d3` on the same 17,271 TaskBench rows and the three
BFCL v3 splits used previously. These are regression checks on known sets.
Use the original local metrics and report any regressions, including calls
on irrelevant prompts. Keep the existing 648 paired grammar examples and
add tests that reverse the teaching for each migrated interface.

For action learning, reserve Pyperplan task 11 in each of the six domains.
Select the first two grounded operators by name per task. Use an opaque action
ID and opaque fact IDs. The learner gets only applicability results and
state transitions. It does not receive operator declarations. Use controlled
queries to the simulator to find a minimal applicable state, remove each
of its facts individually to test necessity, and expose deletions with a
dense initial state. Hold out 100 seeded random states per operator, half
augmented with the minimal state so successes are covered. Exclude training
inputs. Test applicability and the entire predicted next state. Count any
unlearned operator as a miss. These states need not be reachable in a real
task. The trial tests deterministic, positive-conjunctive actions, not arbitrary
programs. Check unseen parameter bindings and downstream planning separately.

Commit the learner and driver before running the reserved trial. Retain the
first scores even if subsequent changes are needed.
