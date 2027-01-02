# One planner in RuleLab

[Planner](../src/rulelab/planner.py) · [Verification](../src/rulelab/verification.py) · [Entry point tests](../tests/test_rulelab_programs.py) · [Paired results](../benchmarks/rulelab-discovery/results.json)

Follow the [subsequent expression audit](decomposition.md) for the decomposition of the 81 single-primitive programs measured here.

## What moved

The standalone Python planner, the `compositional_code` module and the top-level `synthesis`, `flow` and `relations` packages were deleted. There are no forwarding modules. The CLI and session protocol stay the same. Python callers that imported the old internal modules need to update their imports.

| Former import | Current import |
|---|---|
| `compositional_code.synth` | `rulelab.planner.synth` |
| `compositional_code.parse_prompt` | `rulelab.python.parse_prompt` |
| `compositional_code.Search` | `rulelab.discovery.problem.Problem` holds inputs and evidence. Call `Planner.synthesize(problem)` to plan. |
| `synthesis.planner.Planner` | `rulelab.planner.Planner` |
| `synthesis.planner.proposals` | `rulelab.discovery.proposals.proposals` |
| `flow.expression.Flow` | `rulelab.flow.expression.Flow` |
| `relations.algebra` | `rulelab.relational.algebra` |

In a session the interpreter reads the input and world, then issues a synthesis query followed by a mutation to publish the evidence. Inside that query the planner binds the instruction with the same grammar used for table calculations. A complete reading that satisfies every example can finish immediately. An explicit lesson or grouping constraint limits the candidates. Other requests can use sequence and scalar operations, a bounded beam, projections, learned rankings and decomposition. Each source has its own proposals and scoring policy.

Every [proposal](../src/rulelab/proposal.py) carries a program and support. The [expression tree](../src/rulelab/flow/expression.py) supplies the evaluator, trace and Python spelling. [Review](../src/rulelab/discovery/review.py) keeps competing programs for further checks. The renderer emits the selected function after review. Specialized rules still use fixed spellings, and the short-program policy still charges for spelling length. Programs without example labels are marked unverified.

Direct synthesis, chat and file generation now reach the same planner. A rejected function request cannot fall through to an unrelated stock implementation. Requests for an illustrative example without a signature use [RuleLab's example vocabulary](../src/rulelab/examples.py). A file transformation still decides where the result goes. The world still owns session state.

## Inspect a program

Run with `PYTHONPATH=src python3 -BS` from the repository root.

```python
from rulelab.planner import Planner

planner = Planner()
source = planner.solve_text('''def arrange(samples):
    """Sort every third value starting at index 1.
    arrange([7,8,6,5,2,4,1,3]) == [7,2,6,5,3,4,1,8]
    arrange([]) == []
    """''')
print(planner.selected.root.describe())
print(planner.selected.run([4, 7, 2, 6, 0]))
print(source)
```

The tree is `primitive scatter 1::3(arg1, ascending(primitive stride 1::3(arg1)))`. On the fresh input, the stride selects `[7, 0]`. Sorting yields `[0, 7]`. Scatter writes those values back into a copy at positions 1 and 4, giving `[4, 0, 2, 6, 7]`. The final write is a statement block. RuleLab rejects using such a block as an expression inside another operator.

## What remains specialized

The direct API reproduced all **293** session submissions byte for byte. After candidate generation returned, the selected trees matched all **499** labeled public examples across 287 programs. The other six programs had no labeled examples. This replay tests agreement between paths and the lifetime of captured operands. EvalPlus independently checks the generated Python.

| Selected program | HumanEval+ | MBPP+ | Total |
|---|---:|---:|---:|
| Shared operators only | 16 | 54 | 70 |
| Combination with specialized primitives | 60 | 82 | 142 |
| Single specialized primitive over arguments | 44 | 37 | 81 |
| Total | 120 | 173 | 293 |

A primitive has a bounded local evaluator and a Python spelling. It can hide several operations. For **84** submissions the root type is still `unknown`. A typed tree therefore does not guarantee that every intermediate step or output type has been inferred. The [earlier ablation](composition.md) identified 47 passes lost both with interpreter-only search and with a tree requirement. Of these, 39 still use one specialized primitive, six use mixed trees and two now use only shared operators. Decomposing those 39 programs would make the largest remaining opaque steps inspectable. The reporting tool reads those historical cohorts only after inference and grading.

## Paired measurements

We compared `47e1e01` with `06a0c4d` on the same CPU, with a three-second limit per prompt. Both revisions were frozen before grading. The engine received the public prompts, including the first assertion for raw MBPP+. Every abstention stays in the denominator. EvalPlus 0.3.1 graded each distinct task and source pair once in a network-disabled container. The two builds share the verdict when they emit identical source.

| Check | Before | After |
|---|---:|---:|
| HumanEval+ | 88/164 | 88/164 |
| MBPP+ | 94/378 | 94/378 |
| HumanEval submissions with an expression trace | 68/121 | 120/120 |
| MBPP submissions with an expression trace | 119/173 | 173/173 |
| Table queries | 75/80 | 75/80 |
| Interpretation checks, first run | 623/624 | 623/624 |
| Interpretation checks, repeat | 624/624 | 624/624 |

All 182 paired passes were retained. Six HumanEval predictions and nine MBPP predictions changed. One incorrect HumanEval submission became an abstention. There were no reported inference errors or grader timeouts. The separate interpretation sandbox timed out on one shared execution in the first run. The repeat used identical programs and inputs and passed every check. The local suite passed all 418 tests with Docker enabled.

Single-run wall time for inference over all 542 prompts was 13.87 seconds before and 11.69 seconds after, excluding grading and replay. Timing can vary between runs.

The [prior trial](composition.md) recorded 95 MBPP+ passes. Only `Mbpp/589` changed verdict on identical code with the same grading image and dataset. This program has [varied in earlier trials](program-construction.md) too. The reason is unresolved. The current paired result includes that failure on both sides. Both suites have informed development, so this comparison measures regressions on familiar prompts.

## Reproduce

Follow the [HumanEval+](humaneval-plus.md) and [MBPP+](mbpp-plus.md) setup for the frozen public data, the Python environment with PyArrow (`PY`) and Docker images. Use a fresh absolute output directory `OUT` containing the HumanEval+ release at `official.jsonl` and MBPP+ at `mbpp/official.jsonl`. Run the graders and sandbox checks sequentially.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
git worktree add --detach "$OUT/before-engine" 47e1e01
git worktree add --detach "$OUT/refined-engine" 06a0c4d
for arm in before refined
do
    python3 -BS tools/rulelab_trial.py "$OUT" --probe "$arm"
    "$PY" -B tools/rulelab_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/rulelab_trial.py "$OUT" --infer mbpp "$arm"
done
"$PY" -B tools/rulelab_trial.py "$OUT" --replay > "$OUT/replay.json"
python3 -BS tools/rulelab_trial.py "$OUT" --grade-mbpp
python3 -BS tools/rulelab_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/rulelab_trial.py "$OUT" --contrasts > "$OUT/contrasts.json"
python3 -BS tools/rulelab_trial.py "$OUT" --contrasts > "$OUT/recheck.json"
python3 -BS tools/rulelab_trial.py "$OUT" > "$OUT/summary.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```
