# How much of Python search can we remove?

[Paired results](../benchmarks/composition/results.json) · [Passes by winning path](../benchmarks/composition/dependencies.json) · [Composer](../src/rulelab/composition.py) · [Contract tests](../tests/test_shared_composer.py)

This is the historical ablation at `6b4b168`. The [subsequent RuleLab migration](rulelab-discovery.md) removed the standalone Python planner and measured the same tasks again.

The experiment separates two questions. Can Cawl express an answer in the shared tree? Can the interpreter find that answer without Python-specific search? The first is necessary for the second. Search can still supply a specialized operation or discover an expression by testing examples.

## Removing one source of programs at a time

| Policy | HumanEval+ / 164 | MBPP+ / 378 | Full-build passes retained / 183 | Lost | New |
|---|---:|---:|---:|---:|---:|
| Before, `5269eea` | 88 | 95 | 183 | 0 | 0 |
| Full refactor, `6b4b168` | 88 | 95 | 183 | 0 | 0 |
| Require trees, keep search | 55 | 77 | 130 | 53 | 2 |
| Disable `Search.generate` | 41 | 54 | 85 | 98 | 10 |
| Interpreter only | 9 | 51 | 52 | 131 | 8 |

The **tree requirement** admits search candidates carrying a checked expression, including typed Python primitives. The **generation switch** disables `Search.generate` altogether, including its typed sequence and beam candidates. It keeps the separate ranking, view and decomposition proposals. **Interpreter only** keeps direct readings, competing interpretations and grammar-based relation search. All runs retain Python rendering and example verification. The two middle switches remove different sets of candidates, so their losses overlap.

**131 of 183 passes (71.6%) still depend on Python proposal search.** Of those 131, **84** survive the tree requirement with search enabled (47 HumanEval+, 37 MBPP+). For these, a checked expression already exists in a search path. The remaining **47** fail both switches. Six more tasks pass with just the interpreter but fail with tree-restricted search, so the stages are not nested. The eight new interpreter-only passes are all MBPP+.

| Source of the winning program on tasks lost without Python proposals | HumanEval+ | MBPP+ |
|---|---:|---:|
| Beam over intermediate observations | 7 | 17 |
| Multiple input arguments | 11 | 12 |
| Sequence pipelines | 7 | 11 |
| Numeric programs | 8 | 4 |
| Scalar terms, partitions and coordinate results | 11 | 0 |
| Sequence views | 10 | 0 |
| Single-argument programs | 5 | 5 |
| String programs | 5 | 3 |
| Other proposals, including scatter and scaling | 6 | 0 |
| Bracket operations, recurrences and alignments | 9 | 0 |
| **Total** | **79** | **52** |

Multiple-input operations are the largest contributor to losses under the tree requirement (21 of 53). The beam and sequence paths are already using typed trees for their proposals. Moving their candidate discovery into RuleLab is a separate job from porting the remaining direct programs.

A lost pass means an answer was correct in the full build and failed or disappeared after the switch. A new pass can appear when removing a competing candidate changes the winner. The [replay](../tools/composition_paths.py) checks every reply hash before attributing each submitted program to the path that supplied it. These counts measure dependencies of the current selection policy. They do not establish that the corresponding task requires a particular algorithm.

## Inspect the same operation at two scopes

Run `python3 -BS src/solve.py` and submit each line in the same session.

```jsonl
{"text":"def metric(xs, n):\n    \"\"\"Count pairs whose sum is less than n.\n    metric([1,4,2,7], 6) == 2\n    \"\"\""}
{"text":"Select expression from synthesis_plans"}
{"text":"Select predictions from synthesis_plans"}
{"text":"Select operation from synthesis_obligations"}
```

The threshold is an operand of the comparison. Previously the grouped reader treated it as a possible sequence length. [The binder](../src/rulelab/flow/binder.py) now applies the same check to a bound item that it can apply to a whole input.

```text
whole input      <(sum(arg1), arg2)
one group        <(sum(item), arg2)
selected tree    size(filter(combinations(arg1, 2), <(sum(item), arg2)))
```

| Interpretation | Prediction | Evidence |
|---|---:|---|
| Unordered pairs | 2 | (1, 4) and (1, 2) qualify |
| Ordered pairs | 4 | Their reversals also qualify |
| Adjacent pairs | 1 | Only (1, 4) qualifies |

The example selects unordered pairs. It supplies no evidence about which layout is the usual meaning of “pairs” in another request. If several layouts fit, the [follow-up mechanism](interpretations.md) can ask for a distinguishing example.

## What changed

- [RuleLab](../src/rulelab/composition.py) owns learned order, lifting an operator over items, filtering, keyed selection, and composing a result. Grouping supplies a source of rows. A learned comparison can return the original qualifying rows, count them, or test a quantifier.
- The [expression tree](../src/rulelab/flow/expression.py) checks operand scope and types and drives evaluation and rendering. Relation programs and ranked keys no longer implement separate evaluators and Python emitters. A verified, fully bound Flow skips unrestricted Python search. Typed contrasts and omissions still support review.
- Sequence search, numeric views, aligned rows, scalar arithmetic, branches, product outputs and beam prefixes now use that tree. The beam caches observed values and substitutes an expression into the next operation. Specialized leaves can still use fixed Python spellings and local evaluators. Some result types are inferred from observed values or remain unknown.
- Candidate discovery remains split. The [short-program generator](../src/rulelab/planner.py) still offers direct programs for numeric, string, recurrence and multi-argument cases. The [proposal planner](../src/rulelab/planner.py) still has independent candidate sources and scoring. Several operations such as scatter, original-position lookup, grouped counts and scaling still emit multi-statement programs. The code can represent more expressions than RuleLab can infer from language.

Between `5269eea` and `6b4b168`, the old binder, relation modules, key-program module and `compositional_code.py` shrank by 435 lines together. Across all of `src/`, Git reports 968 deleted and 1,160 inserted lines, a **net increase of 192**. This includes moved logic, new expression operations and trace support. It is not a count of independent rules removed.

## Priorities identified at the time

1. **Operand binding.** Infer the roles of several inputs before scoring a program. Examples from the lost HumanEval+ set include a collection and a requested size (120), two strings with different roles (18), and three side lengths (157). A rule matching a function name would hide this gap.
2. **Candidate discovery.** The same expression can be discovered by ranking, decomposition or a beam over intermediate observations. Let RuleLab propose those operations from typed operands and carry their example evidence in one search. The verifier must still distinguish contradictions, undefined operations and ties.
3. **Unsupported operations.** Replace opaque programs with operators whose types, intermediate values and failure conditions are visible. Record scatter and original indices are examples. Keep an operation only if it transfers across differently worded requests and fresh examples.
4. **Exit test.** Disable the external generators and check every previously passing task, including the single-assertion cases. A gain elsewhere does not erase a lost pass. Check the table and interpretation probes too.

## Checks and limits

The refactor changed submissions on 39 HumanEval+ and 43 MBPP+ prompts. It retained **every baseline pass** on the extended tests, with no new extended passes. Base-test totals held at 94/164 and 122/378. The pooled grader checked 338 distinct HumanEval pairs and 598 MBPP pairs, including abstentions. No inference errors or EvalPlus timeouts were recorded. An intermediate build had lost a grouped request after a trailing `assert` became part of the instruction. Separating the example marker at the parser restored that pass.

Both builds answered 75/80 table queries correctly. [All 26 interpretation prompts](../benchmarks/composition/contrasts.json) passed on all 24 inputs each in the isolated run. A simultaneous run with EvalPlus had six sandbox timeouts per build. Repeating separately used identical programs and produced 624/624 correct executions per build. The 410 local tests passed with the Docker tests enabled, including a check of the evaluator and rendered Python against 45 independently computed grouped comparisons.

The [repeat run](../benchmarks/composition/repeat.json) reproduced all ten prediction files byte for byte. The full build was slower. In this CPU replay, HumanEval+ inference rose from 4.31 to 9.88 seconds and MBPP+ from 2.58 to 3.79 seconds. That is about **2× the total inference time** across the 542 prompts. These are single-run wall times excluding grading. Profiling should separate the cost of type checking, evaluating candidate prefixes and rendering from the number of candidates tried.

The suites have informed development. These are regression and dependency measurements on familiar prompts. The model sees the public prompt and examples. There are no task identifiers in the production changes. EvalPlus 0.3.1 checks the distinct task and source pairs in a network-disabled container. An abstention remains in the denominator. MBPP+ uses the raw public prompt with its first assertion. All modes use a three-second deadline per prompt.

## Reproduce

Follow the [HumanEval+](humaneval-plus.md) and [MBPP+](mbpp-plus.md) setup for the pinned releases, PyArrow interpreter `PY`, and local Docker images. Set `OUT` to a fresh absolute directory containing the HumanEval+ release at `official.jsonl` and MBPP+ at `mbpp/official.jsonl`. Run each command from the repository root. Only the runner changes search dispatch for the diagnostic modes.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
git worktree add --detach "$OUT/before-engine" 5269eea
git worktree add --detach "$OUT/refined-engine" 6b4b168
for arm in before refined
do
    python3 -BS tools/composition_trial.py "$OUT" --probe "$arm"
done
for arm in refined_typed refined_trees refined_no_generate
do
    ln -s "$OUT/refined-engine" "$OUT/$arm-engine"
done
for arm in before refined refined_typed refined_trees refined_no_generate
do
    "$PY" -B tools/composition_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/composition_trial.py "$OUT" --infer mbpp "$arm"
done
python3 -BS tools/composition_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/composition_trial.py "$OUT" --grade-mbpp
python3 -BS tools/composition_trial.py "$OUT" > "$OUT/results.json"
"$PY" -B tools/composition_paths.py "$OUT" > "$OUT/paths.json"
python3 -BS tools/composition_paths.py "$OUT" --summary > "$OUT/dependencies.json"
python3 -BS tools/interpretation_probes.py "$OUT" --composition > "$OUT/replay.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```
