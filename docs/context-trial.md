# Testing passive learning in context

## Protocol

Reserve Pyperplan task 13 in each of the same six domains. Use a fixed
seed per domain to generate logs independently of Cawl. Begin in the
official initial state and record 384 attempts. On even attempts sample a
uniformly random applicable grounded operator. On odd attempts sample from
all grounded operators. Restart from the initial state if no operator is
applicable. Rejections leave the world unchanged. The learner cannot request
a probe, set a fact, inspect the operator definitions or choose the workload.

Use the first 0, 16, 64 or 256 attempts as context. At every cutoff score
the **same final 128 attempts** with their observed before states, freezing
the training examples. Hide intervening and evaluation outcomes. Use opaque
ground operator and proposition IDs and independent per-operator sessions.
Compare with lookup by exact operator and before state. Report applicability
coverage, errors, complete outcomes including correct rejections, and exact
next states among applicable actions. Separate novel inputs from repeats
relative to each prefix. Retain every abstention in the overall denominator.

These are simulated chronological logs, not production traces. The sampling
policy deliberately includes both useful actions and rejected attempts.
Check the passive tool adapter, parameter transfer and temporary grammar
separately. Commit the predictor and driver before scoring the reserved tasks.

## Follow-up protocol

The first trial made every grounded operator a separate action. Follow up on
fresh task 14 in all six domains. Use the same predeclared workload and
scoring. Compare three representations of exactly the same log.

1. Opaque grounded IDs with complete input states, as on task 13.
2. Per-grounded-action models with visible argument positions. Declare an
   explicit scope assumption. Only global flags and predicates over the
   supplied arguments can affect the action or be changed by it. Preserve
   unrelated facts unchanged and score the full output.
3. The same scope and observations, pooling examples by action symbol and
   argument equality pattern. Keep predicate names, verbs and object IDs
   opaque. Give no operator preconditions, effects or negative controls.

Measure novel inputs with respect to the original grounded action and
complete input state, even in the scoped arms. Also track outcomes on
grounded actions absent from the prefix. Report errors, including any caused
by the scope assumption. Freeze both the adapter and learner before scoring.

## Results

Each count below covers 768 future attempts across six domains. A complete
outcome requires a correct rejection or an exact match on the entire next
state for a successful action. Predictions use the actual state before each
attempt. They never use previous predictions as input. These scores measure
one-step forecasting. They give no estimate of multi-step task completion.

### Task 13

| Past attempts per domain | Correct applicability | Complete outcomes | Exact next states out of 458 | Exact lookup |
|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 | 0 |
| 16 | 27 | 0 | 0 | 0 |
| 64 | 80 | 7 | 6 | 0 |
| 256 | 186 | 142 | 133 | 129 |

Only 13 complete predictions went beyond exact repeats at 256 attempts.
Movie supplied 104 of the 142 correct outcomes. Treating every action and
object combination separately gave Cawl very little transferable evidence.
See the [task 13 breakdown](../benchmarks/context/task13.json).

### Task 14

Complete outcomes for the three representations on the same inputs follow.

| Past attempts per domain | Exact lookup | Opaque IDs | Argument scope | Scope and shared rules |
|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 | 0 |
| 16 | 0 | 0 | 24 | 399 |
| 64 | 0 | 3 | 93 | 573 |
| 256 | 69 | 99 | 281 | **727** |

| Domain with 256 past attempts | Opaque IDs | Argument scope | Scope and shared rules out of 128 |
|---|---:|---:|---:|
| Blocks | 11 | 63 | 122 |
| Gripper | 0 | 54 | 127 |
| Logistics | 3 | 57 | 109 |
| Miconic | 1 | 21 | 127 |
| Movie | 84 | 84 | 126 |
| Satellite | 0 | 2 | 116 |

With shared rules and 256 past attempts, Cawl correctly decided applicability
729 times. It returned 448 of 456 exact successful next states and identified
279 of 312 rejections. The remaining 41 cases included 39 unknown decisions
and two successes with uncertain effects. No incorrect definite answers were
observed in these runs. Cawl could be wrong if a tool relies on hidden state,
changes several objects, or violates the deterministic action assumptions.

### How much was repetition?

The [post-run audit](../tools/audit_context.py) regenerates both labels and
encodings, checks every evidence ID against the allowed prefix and recomputes
the per-domain scores. The following checks on the 256-attempt shared model
overlap. Do not add the rows together.

| Filter | Complete outcomes |
|---|---:|
| Every attempt | 727 / 768 |
| Count each distinct action and full input state once within a domain | 659 / 700 |
| Full action and state pair never observed together in the prefix | 658 / 699 |
| Exact action and ordered object combination never attempted in the prefix | 324 / 357 |
| Local input never observed even after replacing object names with roles | 88 / 96 |

Many new object combinations repeat a familiar pattern. The last row drops
all unrelated facts, keeps the action and argument equality pattern, and
replaces each object with its parameter position before checking for a
repeat. Of those 96 new inputs, 58 were applicable. Cawl returned 56 exact
next states and correctly rejected 32 of 38 inapplicable attempts. At 64
past attempts, zero of 142 applicable cases with new local inputs had an
exact next state. Coverage on unfamiliar situations depends heavily on the
experience available. The novelty sets change with the cutoff.

These examples come from the same six deterministic Pyperplan domains used
in earlier planning experiments. They are correlated steps within walks.
The driver supplies object boundaries, action identities and the locality
assumption. It passes observations via `world.transitions`. The simulated
[tool demo](in-context.md) tests the opt-in readback adapter separately.
Nothing here tests extracting action boundaries from raw prose or learning
an entirely new kind of action with zero examples.

See the [task 14 scores](../benchmarks/context/task14.json) and
[novelty counts](../benchmarks/context/audit.json).

## Reproduce

Use Python 3.12 in a virtual environment. The driver checks the pinned
archive digest. Choose fresh output directories. The original driver was
frozen at `dbd0391` and the follow-up at `6816c80`. Both logs, prediction
files and score files reproduced byte for byte.

```sh
python3 -m pip install pyperplan==2.1
mkdir -p data
curl -fLsS https://codeload.github.com/aibasel/pyperplan/tar.gz/586b99f060bfe457f359aa8b4bae1a299fa4e8c7 -o data/procedures.tar.gz
export PYTHONHASHSEED=0
python3 -B tools/benchmark_context.py data/context-first
python3 -B tools/benchmark_context_roles.py data/context-roles
cmp data/context-first/scores.json benchmarks/context/task13.json
cmp data/context-roles/scores.json benchmarks/context/task14.json
python3 -B tools/audit_context.py data/context-roles | cmp - benchmarks/context/audit.json
python3 -BS tools/context_demo.py | cmp - benchmarks/context/demo.json
```
