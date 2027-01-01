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

## Language and tool results

| Local check | Previous | Initial migration | With inherited vocabulary |
|---|---:|---:|---:|
| TaskBench exact graph out of 17,271 | 2,926 (16.94%) | 2,757 (15.96%) | 3,032 (17.56%) |
| Exact multi-tool graphs out of 11,020 | 349 (3.17%) | 291 (2.64%) | 338 (3.07%) |
| Single-tool graphs out of 6,245 | 2,577 (41.27%) | 2,466 (39.49%) | 2,694 (43.14%) |
| Tool ID micro-F1 | 50.61% | 42.71% | 46.85% |
| Link micro-F1 | 17.83% | 13.57% | 15.43% |
| BFCL argument and name matches out of 600 | 118 | 115 | 115 |
| BFCL irrelevant prompts receiving a call out of 240 | 10 | 10 | 10 |

[Previous](../benchmarks/language/scores.json), [initial](../benchmarks/semantics/taskbench.json)
and [final](../benchmarks/semantics/taskbench-final.json) TaskBench results
use the same [structural grading protocol](language-trial.md). The first
migration discarded the previous vocabulary. After seeing those results we
restored the entire previous word list as teaching pairs, without adding
task-specific examples. This is development on a known evaluation set.
The final run repeated with identical prediction, verdict and summary files.
The 106 additional graph matches come from 117 more single-tool matches
and 11 fewer multi-tool matches. The old single-action diagnostic baseline
still gets 3,339 exact graphs (19.33%).

BFCL is a [local single-call evaluation](tools.md). The [migrated router](../benchmarks/semantics/bfcl.json)
lost three of the 77 Simple matches and retained 41 Multiple matches in
aggregate. The 10 false calls are among the 231 supported irrelevant prompts.
Unsupported examples stay in the trial. See the [previous run](../benchmarks/semantics/old-bfcl.json).

The [paired grammar control](partial-trial.md) stayed at 648/648 pairs and six
clarifications. These narrow controls and the public tasks test different
capabilities. No credit is given for actual tool execution.

## Action results

The [learner](../src/action_semantics.py) predicted applicability and the full
outcome on 1,200/1,200 held-out states across [12 operators](../benchmarks/semantics/opaque.json).
There were 854 applicable states and 346 rejections. We queried 204 distinct
operator-state combinations for discovery, passing 42 targeted observations to
the learner. The driver withheld all queried inputs from each test set.

The follow-up rebuilt 5,139 ground operators with 88,180 distinct queries and
17,312 selected observations. The action model receives only opaque IDs and
examples. The driver independently compares its rules to the supplied
declarations after plan search. It removes redundant additions of prerequisites
and deletions superseded by additions for the comparison. All 5,139 matched
under that convention. Each operator was learned separately, including the
3,680 variants in Satellite. This is not evidence for 5,139 independent
concepts. The [combined example](action-semantics.md) tests parameter transfer.

| Task 12 | Operators | Learned rules | Supplied rules | States retained |
|---|---:|---|---|---:|
| Blocks | 112 | Passed, 38 steps | Passed, 38 steps | 255 |
| Gripper | 212 | Search limit | Search limit | 4,000 |
| Logistics | 477 | Passed, 44 steps | Passed, 44 steps | 514 |
| Miconic | 576 | Passed, 41 steps | Passed, 41 steps | 562 |
| Movie | 82 | Passed, 7 steps | Passed, 7 steps | 29 |
| Satellite | 3,680 | Search limit | Search limit | 4,000 |

The [complete traces](../benchmarks/semantics/plans.jsonl) coincide for both
planners. Pyperplan replayed 130 original actions across the four successful
tasks. The ceiling in these two failed cases is the search budget. Both
simulation trials reproduced byte for byte.

These unusually strong rule-identification results depend on active queries
to deterministic simulators. The driver can set all facts true, remove
subsets until just the necessary facts remain, and try negative controls.
Many such states are physically impossible. This experiment does not measure
passive learning from logs, general language ability or safe real-world
exploration. The benchmark driver never probes a real service.

## Reproduce

Use a new output directory and a virtual environment. Retrieve BFCL as
described in [the tool guide](tools.md). TaskBench downloads through the
pinned driver. Use the archive and driver hashes already in this repository.

```sh
python3 -m pip install pyperplan==2.1 pyarrow==20.0.0
mkdir -p data/semantics
export PYTHONHASHSEED=0
curl -fLsS https://codeload.github.com/aibasel/pyperplan/tar.gz/586b99f060bfe457f359aa8b4bae1a299fa4e8c7 -o data/procedures.tar.gz
python3 -B tools/benchmark_semantics.py data/semantics/opaque.jsonl
python3 -B tools/benchmark_learned_plans.py data/semantics/plans.jsonl
cmp data/semantics/plans.jsonl benchmarks/semantics/plans.jsonl
python3 -BS tools/learn_actions_demo.py | cmp - benchmarks/semantics/demo.json
python3 -BS tools/check_action_grammar.py data/semantics/grammar.json
python3 -BS tools/benchmark_tools.py data/bfcl --log data/semantics/bfcl.jsonl
python3 -B tools/benchmark_instructions.py predict data/semantics/catalog --download
python3 -B tools/benchmark_instructions.py grade data/semantics/catalog
cmp data/semantics/catalog/scores.json benchmarks/semantics/taskbench-final.json
```

The committed opaque summary omits individual case hashes. The evidence
archive includes them. The original learner and trial driver were frozen at
`2c57709`, the follow-up at `f1e5c26`, and the vocabulary migration at `57f402a`.
