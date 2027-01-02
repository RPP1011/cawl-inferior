# How a question reaches RuleLab

This report describes revision `8ceddcf`. The [subsequent derivation audit](language-derivations.md) covers removal of the direct answer paths described below.

[Routing audit](../benchmarks/language-routing/routes.json) · [Scores and changed IDs](../benchmarks/language-routing/report.json) · [Behavioral tests](../tests/test_language_gate.py)

The public session and the standalone chat console now enter the [same interpreter](../src/rulelab/interpreter.py). Each request becomes operations that run in [RuleLab execution](../src/rulelab/execution.py). Python synthesis, explicit world programs, action plans and tool continuations have their own operations. A general language request must end with the two queries `bind → resolve`. The executor rejects a partial pair, an appended fallback and the former direct chat operation.

The [binder](../src/rulelab/language/reading.py) selects a way to answer before execution. An unresolved record query cannot switch to the choice ranker, arithmetic, chat or a suggested tool. The resolver can return `unknown` or expose several live predictions as `ambiguous`. An explicit tool command remains available. Host tool results, terminal jobs and temporary contexts keep their existing session semantics.

## Follow a calculation

Run `python3 -BS tools/trace_request.py` and send these lines in order.

```jsonl
{"world":{"observe":{"sensors":[{"heat":4,"pressure":2},{"heat":6,"pressure":7},{"heat":8,"pressure":1}]}}}
{"text":"How many sensors have heat above 4 and pressure no less than 3?"}
{"question":"How many sensors are above 4?","options":["1","2"]}
{"text":"How many sensors have heat above 4 and toxicity below 10?"}
```

The first question produces a count plan. Its graph has four nodes, with observed values 3 → 2 → 1 → 1. The next question leaves the field unspecified. Heat gives 2 and pressure gives 1. Both match available options, so the answer stays open. The final question has an unknown field. Dropping its condition would produce a misleading answer of 2.

The [record reader](../src/rulelab/language/records.py) binds fields against the current schema, uses the existing grammar and identifies comparison operators from [small labeled demonstrations](../src/rulelab/language/measurements.json). It evaluates up to eight candidate bindings using the existing [world program evaluator](../src/world_program.py). A request can also supply a delimited table or a [counted inventory](../src/rulelab/language/inventory.py). Those observations are private to the current question. Use `world.observe` for data that should survive into later turns.

## What is still specialized?

The public routing constraint does not turn every operation into a learned expression. The parser still uses explicit conventions for table syntax, units, adjectives and inventory phrases. Dates, geometric shapes and several other tasks use named primitives. Unbound choices may use ranking. Open conversation can use retrieval. Paired sentences still use the existing similarity and entailment algorithms through a RuleLab query, with their evidence returned to the caller. Internal Python functions remain callable by library users.

## Measured change

The [audit](../tools/route_audit.py) independently replayed all 1,620 language requests. It required `bind → resolve` on every request and verified every judgment against the saved run. SCAN trains RuleLab's grammar directly. HumanEval uses the synthesis plan.

| Suite | Before 4148186 | Current 8ceddcf |
|---|---:|---:|
| BBH | 194/276 | 198/276 |
| bAbI | 320/320 | 320/320 |
| SCAN | 128/128 | 128/128 |
| SICK | 411/512 | 411/512 |
| PAWS-Wiki | 406/512 | 406/512 |
| HumanEval | 95/164 | 95/164 |

BBH used 16 record queries, 164 named primitives, 60 option queries, 24 binary judgments and 12 inference queries. Two table and four inventory items improved. Two calendar items previously answered correctly by a fallback now abstain. Both require interpreting ordinals in calendar descriptions. We inspected these examples during development. The comparison measures regression and coverage on known inputs. Generalization to fresh tasks is unmeasured.

The previous run supplied the baseline. The new revision regenerated all six suites using the same full resources and seeds. HumanEval predictions were byte-identical. We graded the 119 distinct submissions in the pinned isolated OpenAI checker. The separate project grader scored 94 on both versions, with the [known disagreement on task 33](headline-rerun.md).

## Reproduce

Use the [original suite setup](headline-rerun.md) and its data and grader images. Prepare clean worktrees named `before` and `current` at the two commits above under a fresh absolute path `OUT`. Use the full 448,728-entry library built from the current WordNet and Wikipedia archives for both worktrees. Keep science passages, PyBot and semantic tables identical. Set `PY` to the interpreter with PyArrow and `HE` to the pinned HumanEval checkout.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
for arm in before current
do
    for suite in HumanEval bAbI SCAN SICK PAWS BBH
    do
        "$PY" -B tools/route_audit.py "$OUT" --run "$arm" "$suite"
    done
    dest="$OUT/$arm-results"
    "$PY" -B "$OUT/$arm/tools/clarify.py" > "$dest/clarify.json"
    "$PY" -B "$OUT/$arm/tools/scan.py" "$OUT/input/SCAN" > "$dest/scan-full.json"
    python3 -BS tools/grade_base_code.py "$dest/predictions.jsonl" "$dest/grades.json" "$OUT/input/HumanEval.jsonl.gz"
done
python3 -BS tools/route_audit.py "$OUT" --openai "$HE/human_eval/execution.py"
python3 -BS tools/route_audit.py "$OUT" --report > "$OUT/report.json"
"$PY" -B tools/route_audit.py "$OUT" > "$OUT/routes.json"
```

To audit saved grades in the standalone archive, extract it and run `python3 -BS tools/route_audit.py . --report > verified.json` and `cmp verified.json report.json`. This reads saved records without running generated Python.
