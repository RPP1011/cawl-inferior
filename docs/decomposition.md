# Decomposing RuleLab programs

[Paired scores and all 81 before/after expressions](../benchmarks/decomposition/results.json) · [Reproduction tool](../tools/decomposition_trial.py) · [Tests](../tests/test_rulelab_decomposition.py)

## What changed

The [previous measurement](rulelab-discovery.md) identified 81 submissions in which the root was a specialized primitive applied directly to the arguments. **58 now use at least two shared operations, with no opaque primitive anywhere in the tree.** Another 13 use one shared operation.

| Where each of the 81 ended up | HumanEval+ | MBPP+ | Total |
|---|---:|---:|---:|
| Multiple shared operations | 36 | 22 | 58 |
| One shared operation | 1 | 12 | 13 |
| Mixed tree containing a primitive | 0 | 1 | 1 |
| Still a single primitive | 6 | 1 | 7 |
| Abstained | 1 | 1 | 2 |

Of the 81, 68 passed their plus tests before the change. All 68 still pass. Of those, 51 now use multiple shared operations, 11 use one and six still use a single specialized primitive.

The operation count excludes arguments, literals, local bindings and packing values into lists, flags or records. For example, taking the minimum of three arguments now uses `low(stack(arg1, arg2, arg3))`. That counts as one operation. Of the 39 single-primitive programs implicated in the [earlier ablation](composition.md), 30 became compositions, six became single shared operations and three remain specialized.

The 81 programs used 72 distinct Python templates. Nine of those templates still appear somewhere in the selected trees, including two inside mixed programs. The other 63 disappeared from these traces. This measures usage. A rule may produce multiple templates, and an unused template may still be reachable on a different prompt.

## One program, two consumers

The old mean absolute deviation rule hid an entire calculation in a Python spelling and a separate evaluator. The same phrase now proposes this tree through [RuleLab discovery](../src/rulelab/discovery/collections.py).

```text
mean(map(center mean(arg1), abs(item)))
```

Given `[1, 2, 6]`, the mean is 3. Centering gives `[-2, -1, 3]`. Mapping absolute value gives `[2, 1, 3]`. The final mean is 2. A different calculation can reuse the mapped values and replace the last operation with `high`, giving 3.

The [interpreter and Python renderer](../src/rulelab/flow/expression.py) read the same tree. The [composer](../src/rulelab/composition.py) can bind a value in a fresh scope. That lets a scalar divisibility test run inside a filter without confusing the candidate number with a trial divisor. Two further operators support several consumers.

* `segments(values, flags)` cuts the series at each true boundary and returns complete groups. Bracket extraction uses a mask where running depth reaches zero. The tests also sum batches of sensor readings using the same operator.
* `roll(seed, length, step)` applies a typed expression to the previous fixed-width window. A sum produces additive recurrences. The tests also generate a series using the difference between the last and first values.

The original phrase cues and public example checks still guide candidate construction. RuleLab supplies operation and composition rules. The planner does not learn these algorithms from scratch. No task IDs, hidden examples, reference implementations or benchmark-specific selection rules were added to the engine.

## Paired evaluation

The engine revisions were `1c935c7` and `25f2323`. Both used the same 542 public prompts, raw MBPP+ with the first assertion, and three seconds per prompt. EvalPlus 0.3.1 ran offline in Docker after inference. Each distinct pair of task and source received one verdict shared across revisions. Abstentions count as failures.

| Suite | Before | After | Passes gained | Passes lost |
|---|---:|---:|---:|---:|
| HumanEval+ | 88/164 (53.66%) | 88/164 (53.66%) | 0 | 0 |
| MBPP+ | 94/378 (24.87%) | 95/378 (25.13%) | 1 | 0 |
| HumanEval base | 94/164 | 94/164 | 0 | 0 |
| MBPP base | 122/378 | 123/378 | 1 | 0 |

All 182 previous plus passes were retained. The Python predictions changed on 48 HumanEval prompts and 47 MBPP prompts. There were no inference errors or grader timeouts.

An intermediate build (`3834318`) lost one HumanEval+ pass. It expressed a four-factor product as `a * product([b, c, d])`. Floating-point arithmetic can give different results from `((a * b) * c) * d`. A left fold in the shared composer now preserves operand order. Neither the phrase cue nor the underlying formula changed. After a full inference rerun, only the generated code for `HumanEval/71` differed. We regraded all HumanEval+ pairs and verified every MBPP+ source byte for byte before reusing its grade.

On `Mbpp/414`, a single negative example had allowed `b in a` for two numeric lists. The new membership type check rejects a list where a number is expected. The existing planner then selected `any(x in b for x in a)`. The inner predicate remains a primitive, so this gain is in the mixed category. `HumanEval/80` and `Mbpp/69` changed from single primitives to abstentions. `Mbpp/616` changed from a mixed tree to an abstention.

| All submitted programs | Before | After |
|---|---:|---:|
| Shared operations only | 70 | 153 |
| Mixed | 142 | 130 |
| Single specialized primitive | 81 | 7 |
| Total submissions | 293 | 290 |
| Primitive occurrences across submitted trees | 359 | 246 |
| Unknown root type | 84 | 13 |

Six submissions before and five after had no labeled example. Replaying the selected programs after discovery reproduced all 499 public examples before and all 497 after. Twelve previously mixed trees also moved entirely to shared operations.

The seven remaining standalone primitives cover greatest common divisor, factorization, base conversion, modular exponentiation, formatting, regex tokenization and tuple conversion. The mixed trees still contain 239 primitive occurrences. Two older templates for case swapping and bit counting survive there. The changes added 655 lines and deleted 312 across 11 RuleLab source files. Explicit operand types, evaluation, rendering and construction of the trees account for much of the added code.

The local suite passed all 424 tests with Docker enabled, including interpreter and Python parity on new inputs. Both revisions passed 75 of 80 table checks and generated identical Python across 26 interpretation probes. Of 624 shared sandbox executions, 619 passed immediately and five timed out. All five passed on an [isolated retry](../benchmarks/decomposition/timeout-recheck.json) of the same programs and inputs. These timeouts occurred outside EvalPlus.

Both benchmarks have informed development. This is a regression check on familiar prompts. The graded runs overlapped with other work, so we also measured inference separately after grading. Both repetitions reproduced the exact graded predictions. Across all 542 prompts, the mean time increased about 3%. The faster revision changed with run order, so two runs give limited evidence about speed.

| CPU inference time for both suites | Before | After |
|---|---:|---:|
| Before ran first | 11.83 s | 13.22 s |
| After ran first | 12.30 s | 11.64 s |
| Average | 12.07 s | 12.43 s |

## Reproduce

Use the [existing data, PyArrow and Docker setup](rulelab-discovery.md#reproduce). Set `PY` to the Python interpreter with PyArrow and `OUT` to a fresh absolute directory containing `official.jsonl` and `mbpp/official.jsonl`.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
git worktree add --detach "$OUT/before-engine" 1c935c7
git worktree add --detach "$OUT/refined-engine" 25f2323
for arm in before refined
do
    python3 -BS tools/decomposition_trial.py "$OUT" --probe "$arm"
    "$PY" -B tools/decomposition_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/decomposition_trial.py "$OUT" --infer mbpp "$arm"
    "$PY" -B tools/decomposition_trial.py "$OUT" --replay "$arm" > "$OUT/$arm-replay.json"
done
python3 -BS tools/decomposition_trial.py "$OUT" --grade-mbpp
python3 -BS tools/decomposition_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/decomposition_trial.py "$OUT" --contrasts > "$OUT/contrasts.json"
python3 -BS tools/decomposition_trial.py "$OUT" > "$OUT/summary.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```

The report can also include separate timing runs. Run the following after grading and the test suite finish. The reporting tool verifies the revision and prediction digest for every run.

```sh
for pair in one two
do
    dir="$OUT/time-$pair"
    mkdir -p "$dir/mbpp"
    cp "$OUT/mbpp/public.jsonl" "$dir/mbpp/"
    order="before refined"
    if test "$pair" = two
    then
        order="refined before"
    fi
    for arm in $order
    do
        ln -s "$OUT/$arm-engine" "$dir/$arm-engine"
        "$PY" -B tools/decomposition_trial.py "$dir" --infer he "$arm"
        "$PY" -B tools/decomposition_trial.py "$dir" --infer mbpp "$arm"
    done
done
python3 -BS tools/decomposition_trial.py "$OUT" > "$OUT/summary.json"
```
