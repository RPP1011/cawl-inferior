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

## Follow-up protocol

After the operator trial, take task 12 in each of the same six domains for
an end-to-end check. Learn **every** grounded action independently via the
same black-box method. Feed only the learned rules, initial facts and goal
to Cawl. Test the same problem with the supplied operator declarations as a
control. Use the existing 4,000-state limit for each search. Compare complete
operator behavior and replay each returned plan in Pyperplan. Keep failures.
This measures planning after active system identification on these tasks,
not transfer of an operator learned in one domain to another.
