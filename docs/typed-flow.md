# Typed expressions in Flow

[Expression evaluator](../src/flow/expression.py) · [Grammar binder](../src/flow/binder.py) · [Tests](../tests/test_typed_flow.py) · [Results](../benchmarks/typed-flow/results.json)

## What Cawl represents

On `[5, -6, 3, 2]`, ask for the **cube of the total**. The previous build fell back to `input / sum` and returned 4. The new plan reads the same table, computes the total and applies a scalar operation to it. The following fields come from the actual obligations.

| Phrase | Expression | Operand types | Result type | Value |
|---|---|---|---|---:|
| total | `sum(arg1)` | `sequence[number]` | `number` | 4 |
| cube | `cube(sum(arg1))` | `number` | `number` | 64 |

Change the wording to **total of cubes** and the plan becomes `sum(map(arg1, cube(item)))`. Cubing each value produces `[125, -216, 27, 8]`. Their sum is **−56**.

Try both in one session with `python3 -BS src/solve.py`.

```jsonl
{"world":{"observe":{"signals":[{"value":5},{"value":-6},{"value":3},{"value":2}]},"relation":{"from":"signals","fields":["value"],"intent":"Cube of the total","goal":"number","render":"python"}}}
{"world":{"relation":{"from":"signals","fields":["value"],"intent":"Total of cubes","goal":"number","render":"javascript"}}}
```

A synthesis task that uses Flow records the same fields in `synthesis_obligations`. Ask `Select expression from synthesis_obligations` after a code request to see the successive subexpressions.

## How it works

* The existing grammar supplies phrase readings and connector directions. The [five additional order demonstrations](../src/flow/flow_lessons.json) cover cases without a connector. The learner tries both orders and requires exactly one to match. It transfers the observed precedence by input and output types. Explicit connectors take priority. For example, the grammar can use `then` to apply a second scan or to transform a completed calculation.
* Each expression has operands and an inferred type. A scalar transform can act on a computed number or be mapped across a sequence. Predicates can filter a sequence or produce flags for a quantifier. Both sides of a comparison can be computed independently. The binder rejects type mismatches and unresolved ordering before checking examples.
* The evaluator, Python and JavaScript renderers, and omission checks consume the same tree. Removing a step requires a type-compatible replacement or a remaining Boolean condition. The old role names are annotations for existing trace queries. They no longer dispatch execution. The [shared relation algebra](../src/relations/algebra.py) supplies primitive meanings and the retrieved programs still carry their evidence.
* The input interface remains one sequence plus an optional numeric parameter. The grammar limits input to fewer than 160 tokens, at most 32 readings and 16 terms in a stream. Mixed Boolean connectives are unresolved. JavaScript covers the safe-integer subset and declines unsupported operations such as learned compound scans. The tests execute 60 Python and 50 JavaScript examples against the evaluator.

## What changed in testing

We froze `8a687fd` and `0ceefd2` before writing [16 targeted table questions](../tools/typed_flow_trial.py). Each question ran on the same five lists through a fresh world session. Cawl saw the table, request text, field and goal type. Expected answers stayed in the scorer. These are targeted development probes with repeated inputs. They do not measure general coding ability.

| Revision | Correct out of 80 | Wrong answers | Abstentions | Questions correct on all five lists |
|---|---:|---:|---:|---:|
| Before | 37 | 23 | 20 | 7/16 |
| Typed expressions | 75 | 5 | 0 | 15/16 |
| After inspecting the misses, `5f60d93` | 75 | 0 | 5 | 15/16 |

All five misses were **cumulative sums of running minima**. On the first list, the grammar read only `cumulative sums` and returned `[5,-1,2,4]`. The required running minima are `[5,-6,-6,-6]`, which give cumulative sums of `[5,-1,-7,-13]`. Changing the phrase to [running minimum](../benchmarks/typed-flow/singular.json) gave five correct answers with the same engine. The follow-up checks whether an explicit link leads to an incomplete known phrase. It abstains on this example. The plural is still unresolved. No benchmark ID, plural alias or task solution was added to the model.

The [original six samples](headline-rerun.md) also ran on both new builds. The five non-code outcomes and all 164 original HumanEval replies matched `8a687fd`. The original HumanEval score remains 94/164.

## Transfer to Python coding

| Task | Before | Typed expressions | With the additional operand check |
|---|---:|---:|---:|
| HumanEval+ | 88/164 | 88/164 | 88/164 |
| MBPP+ with raw prompts | 94/378 | 94/378 | 94/378 |

All three revisions produced identical prediction files on both suites. Seven HumanEval traces and ten MBPP traces changed. The richer records made the derivations visible without changing the submitted code on these prompts. There is no measured coding gain.

EvalPlus 0.3.1 graded each distinct problem and solution once in a network-disabled container. We used the resulting grades for the follow-up after checking the prediction hashes. The [previous trial](operand-binding.md) reported 93 MBPP+ passes. Only `Mbpp/589` flipped from fail to pass on the extended tests with identical source, evaluator image and data. This [variation occurred before](retrieved-grammar.md). Its cause remains unknown and the extra pass is shared by all three builds.

## Replay

Use the [EvalPlus setup](retrieved-grammar.md) and a fresh absolute `OUT` directory containing `official.jsonl` plus `mbpp/public.jsonl` and `mbpp/official.jsonl`. Run from the project root with a Python environment containing PyArrow, the frozen public projections, and the grading image.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before-engine" 8a687fd
git worktree add --detach "$OUT/typed-engine" 0ceefd2
git worktree add --detach "$OUT/checked-engine" 5f60d93
for arm in before typed checked
do
    python3 -BS tools/typed_flow_trial.py "$OUT" --probe "$arm"
    "$PY" -B tools/typed_flow_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/typed_flow_trial.py "$OUT" --infer mbpp "$arm"
done
python3 -BS tools/typed_flow_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/typed_flow_trial.py "$OUT" --grade-mbpp
python3 -BS tools/typed_flow_trial.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```

With the standalone evidence archive, use `python3 -BS tools/typed_flow_trial.py . > check.json` in its extracted root and run `cmp check.json results.json`. This audits the saved records without executing generated code.
