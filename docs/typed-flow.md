# Typed expressions in Flow

[Expression evaluator](../src/rulelab/flow/expression.py) · [Grammar binder](../src/rulelab/flow/binder.py) · [Tests](../tests/test_typed_flow.py) · [Results](../benchmarks/typed-flow/results.json)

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

* The existing grammar supplies phrase readings and connector directions. The [five additional order demonstrations](../src/rulelab/flow/flow_lessons.json) cover cases without a connector. The learner tries both orders and requires exactly one to match. It transfers the observed precedence by input and output types. Explicit connectors take priority. For example, the grammar can use `then` to apply a second scan or to transform a completed calculation.
* Each expression has operands and an inferred type. A scalar transform can act on a computed number or be mapped across a sequence. Predicates can filter a sequence or produce flags for a quantifier. Both sides of a comparison can be computed independently. The binder rejects type mismatches and unresolved ordering before checking examples.
* The evaluator, Python and JavaScript renderers, and omission checks consume the same tree. Removing a step requires a type-compatible replacement or a remaining Boolean condition. The old role names are annotations for existing trace queries. They no longer dispatch execution. The [shared relation algebra](../src/rulelab/relational/algebra.py) supplies primitive meanings and the retrieved programs still carry their evidence.
* The input interface remains one sequence plus an optional numeric parameter. The grammar limits input to fewer than 160 tokens, at most 32 readings and 16 terms in a stream. Mixed Boolean connectives are unresolved. JavaScript covers the safe-integer subset and declines unsupported operations such as learned compound scans. The tests execute 60 Python and 50 JavaScript examples against the evaluator.

## Where RuleLab fits

The original [rewrite learner](../src/rulelab/rewrite.py) learns token substitutions and how to order arguments. It has no concept of a numeric sequence or a Python example. The first versions of the [relation grammar](../src/rulelab/relational/grammar.py) handled those types and also stored their own connector directions. This kept the [release checksums](../benchmarks/core.sha256) intact, but teaching the notebook a connector had no effect on a typed plan.

Starting with `39de5ae`, the typed evaluator tries both orders in each [demonstration](../src/rulelab/relational/relation_lessons.json). It passes the unique matching order to [RuleLab composition](../src/rulelab/composition.py). The original `Grammar` learns how `of`, `then`, `after` and `followed by` arrange two operands. Flow calls `Grammar.reduce` on distinct operand positions when it binds a connector. The world records the actual rewrite alongside the expression. No file listed in the release manifest changed.

The [shared world](../src/shared_world.py) also gives both planners access to the current notebook through `relation_grammar()`. A new lowercase word can name an existing, unambiguous operation. A learned connector must preserve each of its two arguments exactly once. Session lessons cannot override existing operations, supply arbitrary Python or change the trained grammar for other sessions. The [opposite-order experiment](../tests/test_rulelab_flow.py) checks that reversing the lesson changes both answers with identical public examples. [Try it in the README](../README.md#teach-one-rule-and-use-it-twice).

The first integration still rejected a learned connector inside a comparison. In `5710acb`, each side checks whether the same grammar connects its two neighboring operands before it attempts a scalar calculation. “Is dax kel average greater than 17?” now returns false for the first lesson and true for the second. An unrelated word in the gap still prevents the comparison. The existing item-by-item interpretation stays available for questions such as “Are any readings greater than n?”

RuleLab supplies the rewrite. The typed evaluator still defines execution, the binder handles implicit precedence, and the Python planner checks candidate programs. This integration covers these paths. Other solvers still have their own rules.

## What changed in testing

We froze `8a687fd` and `0ceefd2` before writing [16 targeted table questions](../tools/typed_flow_trial.py). Each question ran on the same five lists through a fresh world session. Cawl saw the table, request text, field and goal type. Expected answers stayed in the scorer. These are targeted development probes with repeated inputs. They do not measure general coding ability.

| Revision | Correct out of 80 | Wrong answers | Abstentions | Questions correct on all five lists |
|---|---:|---:|---:|---:|
| Before | 37 | 23 | 20 | 7/16 |
| Typed expressions | 75 | 5 | 0 | 15/16 |
| After inspecting the misses, `5f60d93` | 75 | 0 | 5 | 15/16 |
| With RuleLab, `ad3818f` | 75 | 0 | 5 | 15/16 |
| With RuleLab inside comparisons, `5710acb` | 75 | 0 | 5 | 15/16 |

All five misses were **cumulative sums of running minima**. On the first list, the grammar read only `cumulative sums` and returned `[5,-1,2,4]`. The required running minima are `[5,-6,-6,-6]`, which give cumulative sums of `[5,-1,-7,-13]`. Changing the phrase to [running minimum](../benchmarks/typed-flow/singular.json) gave five correct answers with the same engine. The follow-up checks whether an explicit link leads to an incomplete known phrase. It abstains on this example. The plural is still unresolved. No benchmark ID, plural alias or task solution was added to the model.

The [original six samples](headline-rerun.md) also ran on all four later builds. The five non-code outcomes and all 164 original HumanEval replies matched `8a687fd`. The original HumanEval score remains 94/164.

### Did tests or documentation affect the results?

For a [separate check](../benchmarks/typed-flow/source-audit.json), we extracted only `src/` from the release, `8a687fd`, `5f60d93` and `5710acb` using `git archive`. We ran isolated Python processes with the public prompts and no project tests, scorer or README in the extracted tree. The HumanEval reply hashes matched each revision's full run on all 164 prompts. The three versions supporting table queries reproduced 37, 75 and 75 correct. With `compile_flow` temporarily disabled in those processes, each got 7/80. The profiler recorded `rulelab.rewrite.Grammar.reduce` when answering “cube of the total” only in the integrated revision.

The 37 to 75 gain came with typed expressions. Sharing RuleLab preserved those results and made the outcome controllable by teaching. The probes exercise composition repeatedly, so the gain is specific to that capability.

## Transfer to Python coding

| Task | Before | Typed expressions | Operand check | With RuleLab | Inside comparisons |
|---|---:|---:|---:|---:|---:|
| HumanEval+ | 88/164 | 88/164 | 88/164 | 88/164 | 88/164 |
| MBPP+ with raw prompts | 94/378 | 94/378 | 94/378 | 94/378 | 94/378 |

An intermediate build dropped a submission on `Mbpp/564`. The grouping parser had begun to treat “integers” as an extra filter. We restricted grouping to its own vocabulary plus relevant session lessons and added a [test with two nouns and a taught predicate](../tests/test_rulelab_flow.py). This suite informed development.

All five reported revisions produced byte-identical prediction files on both suites. Seven HumanEval traces and ten MBPP traces changed relative to the first build. The richer records made the derivations visible without changing the submitted code on these prompts. There is no measured coding gain.

EvalPlus 0.3.1 graded each distinct problem and solution once in a network-disabled container. We reused the grades for identical solutions after checking the prediction hashes. The [previous trial](operand-binding.md) reported 93 MBPP+ passes. Only `Mbpp/589` flipped from fail to pass on the extended tests with identical source, evaluator image and data. This [variation occurred before](retrieved-grammar.md). Its cause remains unknown and the extra pass is shared by all five builds.

## Replay

Use the [EvalPlus setup](retrieved-grammar.md) and a fresh absolute `OUT` directory containing `official.jsonl` plus `mbpp/public.jsonl` and `mbpp/official.jsonl`. Run from the project root with a Python environment containing PyArrow, the frozen public projections, and the grading image.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before-engine" 8a687fd
git worktree add --detach "$OUT/typed-engine" 0ceefd2
git worktree add --detach "$OUT/checked-engine" 5f60d93
git worktree add --detach "$OUT/integrated-engine" ad3818f
git worktree add --detach "$OUT/bound-engine" 5710acb
for arm in before typed checked integrated bound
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

With the standalone evidence archive, run the following commands in its extracted root. They check the saved predictions, grades, table answers, source-only runs and outcomes with Flow disabled. They do not execute generated code.

```sh
python3 -BS tools/typed_flow_trial.py . > check.json
cmp check.json results.json
python3 -IBS source-audit/verify.py
```

To repeat the source-only runs, use an empty directory for `AUDIT` and set `BUNDLE` to the extracted archive root. Set `HUMANEVAL` to the original [HumanEval.jsonl.gz](headline-rerun.md) and run from the Git checkout.

```sh
set -eu
cp "$BUNDLE/source-audit/tables.json" "$AUDIT/"
python3 -IBS - "$HUMANEVAL" > "$AUDIT/prompts.json" <<'PY'
import gzip, json, sys
with gzip.open(sys.argv[1]) as f:
    print(json.dumps([json.loads(row)['prompt'] for row in f]))
PY
for rev in 47884e0 8a687fd 5f60d93 ad3818f 5710acb
do
    mkdir "$AUDIT/$rev"
    git archive "$rev" src | tar -x -C "$AUDIT/$rev"
    (cd "$AUDIT/$rev" && python3 -IBS "$BUNDLE/source-audit/inspect_run.py")
done
```

Each resulting JSON file contains reply hashes. The later builds also include table answers and call profiles. Compare the `he`, `tables` and `no_flow` fields with the archived files. Profiler call counts may vary with the Python version.
