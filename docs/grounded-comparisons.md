# What Cawl learned from comparison judgments

The [frozen comparison](../benchmarks/grounding/results.json) improved the existing paraphrase test from **0/18 to 12/18**. All gains were for requests that made order relevant or irrelevant. The six requests about neighboring positions still failed. MBPP and HumanEval predictions stayed byte-identical.

| Single response | Baseline `2a4afee` | Candidate `82b6991` |
| --- | ---: | ---: |
| Reworded requests, both runs | 0/18 | 12/18 |
| Familiar compositions, runs 1 and 2 | 63, 62 of 63 | 63, 62 of 63 |
| MBPP | 120/378 | 120/378 |
| MBPP+ | 94/378 | 94/378 |
| HumanEval | 89/164 | 89/164 |
| HumanEval+ | 84/164 | 84/164 |
| HumanEval+ with at most one parsed example | 56/164 | 56/164 |

Both arms shared one sandbox timeout on an identical program for an empty-input composition in the repeat. All 18 paraphrase outcomes reproduced. Each task requires all 20 additional inputs. EvalPlus 0.3.1 graded identical programs jointly, with 378 distinct task and source pairs on MBPP+ v0.2.0 and 219 on HumanEval+ v0.1.10 including the single-example control. Inference used one fresh CPU session per prompt with a three-second deadline. No official timeouts, missing grades or inference errors occurred. All 300 project tests passed with Docker tests enabled. The rootless Docker host reported no cgroup driver.

## Learning and its boundaries

The [lessons](../src/rulelab/relational/comparison_lessons.json) are 16 deliberately written catalog instructions with 32 judgments on pairs of label lists. The benchmark failures were known when designing this curriculum. The new text shares individual words with the 18 reworded requests but **no adjacent word pair** with any of them. No challenge prompt, task name, test input or assignment from a phrase to a layout entered the learner. These are controlled transfer tests, and neither public coding benchmark is a new blind holdout.

1. The [learner](../src/rulelab/relational/constructions.py) executes eight comparison policies built from three existing operations. It can lower the text of each item, remove duplicate values, and sort. Each instruction narrows the compatible policies. Only an observation that forces exactly one decision contributes language evidence.
2. It keeps an attribute when a word indicates the same transformation across both outcomes. A phrase with a slot must support a single outcome across at least two different transformations. A second check removes topical words that did not fill learned slots under both outcomes. The small curriculum yields six attributes and six frames. Evidence IDs and smoothed support are inspectable. The confidence field is a heuristic.
3. For a comparison it applies the selected normalizations to both inputs. For groups it [tests the generators](../src/rulelab/relational/goals.py) on neutral arrangements. It seeks one representative for every equivalence class. Sorting merges reorderings and leads to combinations. Preserving positions leaves every permutation separate. An effect that cannot distinguish arrangements supplies no grouping answer.
4. Both world tables and Python synthesis use those bindings. An unknown phrase can fall through to older heuristics. The operators, grouping search, context length, evidence requirements and selection procedure are programmed. Vocabulary and frame meanings come from the judgments. This small learner only handles local one-slot patterns.

Run `python3 -BS src/solve.py` and submit each JSON line separately.

```json
{"world":{"collection":"comparison_rules"}}
{"world":{"observe":{"log":[{"v":"a"},{"v":"a"},{"v":"a"},{"v":"a"}]},"relation":{"from":"log","fields":["v"],"goal":"number","intent":"Count matching triples. Sequence makes no difference."}}}
{"world":{"relation":{"from":"log","fields":["v"],"goal":"number","intent":"Count matching triples. Pay attention to sequence."}}}
{"world":{"contrasts":[["shelfA","Omit sequence.",[[["x","y"],["y","x"],true]]],["shelfB","Omit case.",[[["N"],["n"],true]]]]}}
{"world":{"collection":"comparison_evidence"}}
```

The two counts are 4 and 24. The last update teaches a new frame in one session. A reset clears added lessons. Demonstration IDs must be unique, and contradictory comparisons with no matching policy are rejected atomically.

## Transfer on independent records

The [evaluation](../tools/grounding_transfer.py) reads 24 horizontal object sequences from Synthetic Spatial Map and 24 sequences of tool names from TaskBench DailyLifeAPIs. Each domain contributes the first 12 eligible records with repeated categories and 12 with distinct categories. The columns came from real datasets. The questions and perturbations are controlled and do not measure either benchmark's original tasks or image perception.

Each set of comparison tests requires six correct answers on both permissive and strict wording with changed, identical and replacement inputs. The grouping test requires four exact answers counting pairs and triples of different shapes or action prefixes. Scores below count records passing every question in that condition.

| Condition | Maps | Tool records | Baseline in each domain |
| --- | ---: | ---: | ---: |
| Reordered labels | 24/24 | 24/24 | 0/24 |
| Capitalization | 24/24 | 24/24 | 0/24 |
| Repetition | 24/24 | 24/24 | 0/24 |
| Counting groups | 24/24 | 24/24 | 0/24 |
| Entirely unfamiliar constructions | 0/24 | 0/24 | 0/24 |

Removing lessons or inverting all judgments eliminated every complete pass. This supports transfer of learned constructions to different data and operations. There were very few wording patterns, repeated across many records. A new construction such as “The arrangement is significant” still defeated the model.

## Why HumanEval+ stayed flat

[All 164 replies, routes and final traces](../tools/grounding_failures.py) matched the frozen run. No prompt activated the new comparison constructions. We sampled five per outcome using ascending SHA-256 of `cawl-trace-v1/` followed by the task ID. The [failure summary](../benchmarks/grounding/failure-summary.json) and [case notes](../benchmarks/grounding/sample-notes.json) distinguish measured behavior from interpretation.

| Outcome | Tasks | Where to investigate |
| --- | ---: | --- |
| No submission for the target | 37 | 5 had no parsed examples, 15 had no plans reach the world verifier, 17 checked plans without a fit. |
| Submitted, failed base | 38 | 16 had no parsed example and 22 matched the parsed examples. |
| Base pass only | 5 | All matched their parsed examples. Whitespace, punctuation, grouping and Python type boundaries deserve closer checks. |
| Passed both | 84 | 54 from the expression stage, 17 from composition and 13 from sequence views. |

All 43 incorrect submissions matched the expression stage’s answer. On 37 of them no world plan reached verification. Six had ranking checks that failed to replace the answer. We also [graded a separate run](../benchmarks/grounding/bypass-results.json) that suppressed `Search.generate` for every prompt. The remaining world planner submitted 40 programs and passed 37/164 on HumanEval+. It recovered zero misses and lost 47 passes. That result argues for improving how competing interpretations are judged while retaining the existing search.

**HumanEval/3** asks whether a running bank balance ever becomes negative. The correct prefix-sum program led with priority 6.363. Testing whether any single operation was negative overtook it with 6.861. Both fit the public examples. The scores come from lexical support and a length penalty. For `[5,-2]` the balance stays positive. Adding the separate example `[8,-1] → False` restored the prefix-sum plan. It passed 29/29 independent checks versus 23/29 before.

**HumanEval/122** needs an upper bound on digit length, a prefix and a sum. The digit lengths of the example prefix multiply to the same answer as the requested sum. On `[5,99,134]` with `k = 3`, Cawl returned 6 instead of 104. A second example led to abstention. This is a missing or inaccessible composition in this search.

**HumanEval/10** selected the helper `is_palindrome` instead of `make_palindrome`. Supplying just the target definition and its original docstring recovered all three examples and passed 32/32 diagnostic inputs. On /74, /84, /125 and /151, making the visible examples parseable led to abstention. Better parsing exposed the need for a richer program search.

**HumanEval/142** tested 34 world plans across four stages. Plain summation matched the first two examples. No plan combined the required index-dependent branches with their precedence. On /118 four examples were parsed but no world plan reached verification.

All supplementary checks took place after grading. The recorded counterexamples illustrate behavior under the public specifications. The private failing inputs are unknown. One supplementary call on /84 timed out on the first extended run and raised a type error on repetition. Neither diagnostic prompt edits nor additional tests entered the model. The next experiment should preserve multiple matching expression candidates, enforce the requested operand and state, and test whether additional observations distinguish the finalists.

## Replay

Prepare the Python environment, images, data and public projection as in the [previous study](semantic-goals.md#reproduce-the-study) in a fresh `OUT` directory, substituting the two revisions below. The transfer script uses the two pinned parquet files listed in `tools/grounding_transfer.py` under `data/`. The source locations are recorded in `tools/benchmark_vision.py` and `tools/benchmark_instructions.py`.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
git worktree add --detach "$OUT/baseline-engine" 2a4afee
git worktree add --detach "$OUT/candidate-engine" 82b6991
for suite in mbpp he first; do
  for arm in baseline candidate; do
    "$PY" -B tools/grounding_trial.py "$OUT" --generate "$suite" "$arm"
  done
done
python3 -BS tools/grounding_trial.py "$OUT" --grade-mbpp
python3 -BS tools/grounding_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
for name in probes probes-confirm; do
  python3 -BS tools/grounding_trial.py "$OUT" --probes > "$OUT/$name.json"
done
"$PY" -B tools/grounding_transfer.py "$OUT" > "$OUT/transfer.json"
python3 -BS tools/grounding_trial.py "$OUT" > "$OUT/results.json"
"$PY" -B tools/grounding_failures.py "$OUT" --replay > "$OUT/replay-he.json"
python3 -BS tools/grounding_failures.py "$OUT" > "$OUT/failures.json"
"$PY" -B tools/grounding_bypass.py "$OUT" --infer
python3 -BS tools/grounding_bypass.py "$OUT" --grade "$OUT/official.jsonl"
python3 -BS tools/grounding_bypass.py "$OUT" > "$OUT/bypass-results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```

The separate evidence archive contains `check_sample.py` and the recorded executions. The script is a diagnostic fixture. Run it in `OUT` with `PYTHONPATH=tools` from the repository root after inference. To regenerate the interactive review, pass the evidence directory and destination HTML file to `tools/grounding_viewer.py`.
