# From input and world to an answer

[Architecture](assets/architecture.svg) · [Interpreter](../src/rulelab/interpreter.py) · [Executor](../src/rulelab/execution.py) · [Tests](../tests/test_rulelab_execution.py) · [Paired results](../benchmarks/rulelab-plan/results.json)

Previously, `Session` sent world requests directly to the shared world. Chat recognized Python prompts, and the Python planner and table solver each decided how to interpret the same instruction. Both could use learned rewrites. The Python search could still select an unrelated shortcut that fit the examples.

Now `interpret(world, data)` produces an ordered tuple of `Query` and `Mutation` objects. It can read the current notebook, available tables and named plans. The executor runs the operations in order. A lookup can take one step. A request that both supplies observations and asks a question takes two. When a later step raises an error, the staged observations are discarded. A valid answer of “unknown” still allows valid observations to be saved.

## Inspect a request before running it

Run from the repository root with `PYTHONPATH=src python3 -BS`.

```python
from solve import Session
from rulelab.interpreter import interpret, describe

s = Session()
request = {"world": {
    "observe": {"signals": [{"v": 2}, {"v": 4}, {"v": 6}]},
    "relation": {"from": "signals", "fields": ["v"],
                 "intent": "Square of the average", "goal": "number"}}}
print(describe(interpret(s.world, request)))
assert "signals" not in s.world.tables
reply = s.submit(request)
print(reply["rulelab"], reply["answer"])
```

The plan is `mutation observe → query relation`. The planner binds types after the observations become available. The query evaluates `square(mean(arg1))` on the column and returns 16. A Python request with examples passes the inferred argument and result types to the [same binding code](../src/rulelab/binding.py). Only the verifier needs the expected values. `query synthesize → mutation record_synthesis` publishes the evidence in the existing `synthesis_*` collections.

## Which interpretation wins?

Paste the following lines into `python3 -BS tools/trace_request.py` in one session.

```jsonl
{"teach":[["dax","square"],["zup","sum"],["dax kel zup","sum square"],["zup kel dax","square sum"]]}
{"text":"def score(entries):\n    \"\"\"Dax kel average.\n    score([2,4,6]) == 12\n    score([3,1]) == 4\n    \"\"\""}
{"text":"Select expression from synthesis_obligations"}
```

The lesson binds `dax` to square and `kel` to right-first application. The interpreter sees a function request. Its query asks the planner for a program consistent with the instruction and examples.

| Input | Requested output | Square of the average | Sum |
|---|---:|---:|---:|
| [2, 4, 6] | 12 | 16 | 12 |
| [3, 1] | 4 | 4 | 4 |

The earlier version returned `sum(a)`. The current version keeps the taught expression, records `checks = "01"` and asks for clarification. The last query returns `mean(arg1)` and `square(mean(arg1))`. Changing the first expected value to 16 lets the function pass. This is a deliberate policy choice for bound session rules. A lesson can itself be wrong.

For an inferred expression, failed checks still allow other candidates. The trace now records the failed example indices and whether the search returned an alternative. The distinction matters in the measured runs.

| Task | Rejected reading | Alternative | Extended tests |
|---|---|---|---|
| HumanEval/4 | Mean of absolute values | Mean of distances from the mean | Pass |
| Mbpp/412 | Keep odd numbers | Keep even numbers | Pass |
| Mbpp/166 | Count even items | Sum each even value minus one | Fail |

The last task asks for pairs whose XOR is even. The selected shortcut matched the supplied example, but it never formed pairs. A [later trial with competing interpretations](interpretations.md) revisits this failure and measures the effect of retaining the grouping constraint.

## Scope and measurements

The request interpreter uses explicit protocol and syntax rules. Operation meanings and operand order come from the [existing grammar and typed operations](typed-flow.md). Python still has specialized candidate generators. The executor handles ordered steps with conditional fallbacks. It does not autonomously invent an arbitrary procedure or run external actions. The host handles resets, tool calls and their replies. [Named plans](plan-progress.md) remain separate records for tracking longer procedures.

We froze `aa0eafc` and `b720219` and ran each on the same public prompts. All 542 replies and both prediction files matched byte for byte. We reused EvalPlus grades only after matching the problem and solution hashes. HumanEval+ stayed at **88/164**, MBPP+ at **94/378** and the targeted [composition probes](typed-flow.md) at **75/80**, with five abstentions. No task-specific rules were added. The differences in 153 HumanEval and 354 MBPP traces disappear after removing the new `rulelab` and `conflict` fields. The [original six samples](headline-rerun.md) also kept their previous outcomes.

To repeat the comparison, use the data, grading image and environment from the [typed expression trial](typed-flow.md#replay). Use a fresh output directory. The following commands include fresh grading, which can vary across runs.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before-engine" aa0eafc
git worktree add --detach "$OUT/interpreted-engine" b720219
for arm in before interpreted
do
    python3 -BS tools/typed_flow_trial.py "$OUT" --rulelab --probe "$arm"
    "$PY" -B tools/typed_flow_trial.py "$OUT" --rulelab --infer he "$arm"
    "$PY" -B tools/typed_flow_trial.py "$OUT" --rulelab --infer mbpp "$arm"
done
python3 -BS tools/typed_flow_trial.py "$OUT" --rulelab --grade-he "$OUT/official.jsonl"
python3 -BS tools/typed_flow_trial.py "$OUT" --rulelab --grade-mbpp
python3 -BS tools/typed_flow_trial.py "$OUT" --rulelab > "$OUT/results.json"
```

To verify the saved evidence in the extracted archive, run `python3 -BS tools/typed_flow_trial.py . --rulelab > check.json` followed by `cmp check.json results.json`.
