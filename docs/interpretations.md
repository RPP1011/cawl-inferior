# When several meanings fit

[RuleLab binding](../src/rulelab/binding.py) · [Verification](../src/rulelab/verification.py) · [Tests](../tests/test_interpretations.py) · [EvalPlus results](../benchmarks/interpretations/results.json) · [Transfer checks](../benchmarks/interpretations/contrasts.json)

## Try a disagreement

Run `python3 -BS src/solve.py` and paste these lines into one session.

```jsonl
{"text":"def score(xs):\n    \"\"\"Count pairs whose sum is even.\n    score([1,2]) == 0\n    \"\"\""}
{"text":"Select binding from synthesis_plans where status = supported"}
{"text":"Select prediction from synthesis_disagreements"}
{"text":"assert score([1, 0, 1]) == 0"}
{"text":"Select layout from synthesis_goals"}
```

All three interpretations return zero on the first input. Cawl asks what `score([1, 0, 1])` should return. The two ones have an even sum and sit at different, nonadjacent positions.

| Binding | Pairs considered | Prediction | After the reply |
|---|---|---:|---|
| combinations | Each pair once | 1 | Contradicted |
| permutations | Both orders | 2 | Contradicted |
| windows | Adjacent only | 0 | Supported |

The assertion labels the probe. Cawl checks both examples and returns a function using `zip(a, a[1:])`. The last query returns `["windows"]`. In a fresh session, change only the asserted result to 1 or 2 to select either of the other programs.

## What changed inside RuleLab

1. The [goal reader](../src/rulelab/relational/goals.py) retains a quantified group's width even when its layout is missing. The grammar can supply a reduction of each group and a test of that reduction. A count over the resulting flags is a separate operation. The same rule works with words taught in the current notebook.
2. [Flow](../src/rulelab/flow/binder.py) can keep several orders for a sequence of typed operations. Connectors and learned precedence constrain the possible orders before execution. For example, “running maximum running sum” on `[3,-1,2]` predicts `[3,6,9]` or `[3,3,4]`. An explicit “then” fixes the order. If more than eight orders need checking, Cawl abstains.
3. [RuleLab](../src/rulelab/planner.py) supplies complete candidate expressions to the same verifier for both kinds of ambiguity. A table query can show their predictions without a label. During synthesis, the [world query](../src/rulelab/planner.py) keeps semantically complete candidates without a contradiction. A winner must be the sole survivor and match every example. A budget error leaves a question mark and can block selection.
4. A `record_synthesis` mutation publishes the results. Inspect `synthesis_plans` for the variable, each binding, predictions, checks and status. The unresolved request remains in the trace's `requirements` when present. The resulting binding goes into `synthesis_goals`. A tie can produce an unlabeled question in `synthesis_disagreements`. The [interpreter](../src/rulelab/interpreter.py) can join an assertion for the proposed function and arguments to the existing examples. The next query reevaluates the goal. This does not retrain the grammar or set a session default for the word “pairs.”

Follow-up assertions apply to the current unresolved goal. Cawl offers the shortcut for the default review when it can retain the signature, description and public observations within table limits and there is space for another example. For longer tasks, submit the function description with its examples together. The system can still miss an operation or bind the wrong predicate. It currently branches on one variable at a time.

## The original failure

Mbpp/166 asks for the count of pairs whose XOR is even. The previous build lost the grouping and returned a shortcut that happened to fit the one example. In this trial the [new demonstrations](../src/rulelab/relational/relation_lessons.json) identify a general integer XOR fold. Its evaluator uses the standard bitwise operator. There is no rule for XOR parity, pair counting on a specific input or a particular function name.

On `[5,4,7,2,1]` the plans for combinations, permutations and windows predict **4, 8 and 0**. The public example specifies 4. The selected plan is `input 1 / combinations 2 / map xor / map even / sum`. It passes both EvalPlus test sets. The implementation enumerates pairs, so its running time is quadratic. Local verification caps grouping at 2,048 rows per layout.

## Measurements

| Frozen build | HumanEval+ | MBPP base | MBPP+ | Existing table questions | New layout tasks | New order tasks |
|---|---:|---:|---:|---:|---:|---:|
| Before, `82f6945` | 88/164 | 120/378 | 94/378 | 75/80 | 0/18 | 0/8 |
| XOR alone, `9fccf6b` | 88/164 | 120/378 | 94/378 | 75/80 | 0/18 | 0/8 |
| Layout alternatives, `61a04b7` | 88/164 | 122/378 | 95/378 | 75/80 | 18/18 | 0/8 |
| Flow alternatives and follow-up, `6e23ccc` | 88/164 | 122/378 | 95/378 | 75/80 | 18/18 | 8/8 |

The XOR-only build submitted byte-identical predictions to the baseline. Layout reasoning was triggered on four MBPP prompts, and Flow order alternatives on none of the 542 benchmark prompts. Only Mbpp/166 gained an extended pass. Mbpp/556 gained a base pass and failed the extended tests. Its extra numeric argument was interpreted as a length because it matched the supplied list length. The aggregate grade does not identify the failing input. HumanEval/147 and Mbpp/757 changed from incorrect submissions to abstentions. No previously passing solution was lost.

These suites have informed development, including the choice of XOR. EvalPlus 0.3.1 graded each distinct task and submitted source once in network-disabled containers. The final follow-up build reproduced the prediction files of `f7ddb5c` byte for byte on both suites. Scores use checked solution hashes, including for that replay.

The [targeted experiment](../tools/interpretation_probes.py) was written after freezing the engines. Ten descriptions yield 26 tasks by changing only one example's label within each family. The example was deliberately chosen to separate the interpretations. Each generated function must pass all 24 calls, including repeated small inputs, in a separate execution sandbox. This tests composition under known vocabulary. It gives little evidence about unfamiliar wording. The first run alongside EvalPlus had two execution errors on negative-average triples, giving 16/18 for layouts and 8/8 for order. That run did not record error types. A standalone rerun with error recording and identical sources and inputs produced the numbers in the table.

## Replay the measurements

Use the [EvalPlus setup](retrieved-grammar.md) and the pinned Python sandbox image from [world execution](../src/world_execution.py). Set `PY` to a Python interpreter with PyArrow. Use a new absolute `OUT` directory with the pinned `official.jsonl`, `mbpp/public.jsonl` and `mbpp/official.jsonl` files. Run from the repository root.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before-engine" 82f6945
git worktree add --detach "$OUT/atom-engine" 9fccf6b
git worktree add --detach "$OUT/layout-engine" 61a04b7
git worktree add --detach "$OUT/refined-engine" 6e23ccc
for arm in before atom layout refined
do
    python3 -BS tools/typed_flow_trial.py "$OUT" --interpretations --probe "$arm"
    "$PY" -B tools/typed_flow_trial.py "$OUT" --interpretations --infer he "$arm"
    "$PY" -B tools/typed_flow_trial.py "$OUT" --interpretations --infer mbpp "$arm"
done
python3 -BS tools/typed_flow_trial.py "$OUT" --interpretations --grade-mbpp
python3 -BS tools/typed_flow_trial.py "$OUT" --interpretations --grade-he "$OUT/official.jsonl"
python3 -BS tools/typed_flow_trial.py "$OUT" --interpretations > "$OUT/results.json"
python3 -BS tools/interpretation_probes.py "$OUT" > "$OUT/contrasts.json"
```
