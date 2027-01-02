# HumanEval results from decomposing Python tasks

**Cawl gained 19 solves on both HumanEval and HumanEval+.** Every gain came from a previous abstention. Two full grades of each frozen revision agreed on every task. There were no lost passes, inference errors, missing grades or reported timeouts.

| One attempt per prompt | Baseline `02de544` | Candidate `696342c` | Goal |
| --- | ---: | ---: | ---: |
| HumanEval | 70/164 (42.68%) | **89/164 (54.27%)** | 82/164 |
| HumanEval+ | 65/164 (39.63%) | **84/164 (51.22%)** | 75/164 |
| Submitted | 111 | 127 | |
| Abstained | 53 | 37 | |

Both gains are **11.59 percentage points**. Among the 127 submissions, 38 failed the original suite and five more passed only the original suite. Parsing more examples also caused three earlier answers to be withdrawn and two to change. None of these five had passed before, and none passed afterward.

These public benchmarks have informed development for several rounds. I inspected public prompts and Cawl's outputs, including previously unanswered prompts, to decide which operations to add. The scores measure development progress. They cannot establish blind generalization. The solver contains no dispatch by benchmark ID or problem name. No benchmark examples, tests, reference solutions or grades were used to train the policy. Cawl sees only each public prompt during inference.

## What changed

The changes are explicit, interpretable Python synthesis mechanisms. The [learned ranker](operator-learning.md) and its training data were unchanged. Regular expressions help parse examples and score phrases. A typed search assembles programs from operations whose evaluator and Python spelling are defined together.

* The [parser](../src/rulelab/planner.py) accepts comment-style outputs and prose with named arguments. It rejects malformed strings such as a doubled opening quote followed by unquoted text.
* The [expression search](../src/rulelab/discovery/terms.py) separates a tuple into per-coordinate goals or splits examples by a testable condition. Both branches need evidence. Leaves can compute expressions, filter and reduce values, or convert numbers. It recombines the results and checks the whole function.
* The [pair operations](../src/rulelab/discovery/pairs.py) align sequences, neighbors, reflected positions or indices with values. Other plans group by value and filter counts, or apply statistics of a list to each element.
* The [world planner](../src/rulelab/planner.py) tries the additional candidates when prior stages have no solution and no unresolved exact match. It considers up to 128 complete plans in this stage. Every selected plan must agree with every parsed example. Ties for best support leave the query unanswered. All operations on examples use bounded literal data. Generated Python is evaluated separately in an isolated container.

Of the 19 new passes, 17 have a chosen plan in the new stage. The other two came through the earlier grammar after parsing and wording changes. This breakdown describes which path supplied each answer. It does not isolate the causal contribution of each edit.

## Two decisions visible in the shared world

**HumanEval/69** had three public examples. Of 11 candidates in the final stage, two matched all three. Both count occurrences of each value, retain some keys and return the largest retained key or −1. The phrase “greater than or equal” gave `n >= x` a support score of 2, versus 1 for `n == x`. For the illustrative input `[2, 2, 2, 1]`, the chosen expression returns 2 and the other returns 1.

**HumanEval/161** had two exact plans for three examples. Both swapped case on one branch and reversed the string on the other. The phrase “no letters” favored checking for any letter (support 3) over checking for a lowercase letter (support 2). An uppercase-only input distinguishes the plans. For `"AB7"`, the former returns `"ab7"` and the latter `"7BA"`.

After submitting either public prompt in a fresh session, inspect the two matching rows with these follow-up requests.

```text
Select steps from synthesis_plans where matched = 3
Select support from synthesis_plans where matched = 3
```

The [machine-readable results](../benchmarks/humaneval-growth/results.json) include both pairs of grades, changed IDs, timing replays, transfer scores and selected traces for the gains. A trace records the last planner stage. If the earlier grammar supplied the answer, a later unsuccessful ranking attempt can have an empty selection.

## Transfer and timing

**External transfer was small.** Only two of 378 raw MBPP prompts changed the submitted program. Both had been abstentions. Aligning two lists and counting equal pairs passed both suites on Mbpp/723. Picking the largest key among those tied for highest frequency matched the public example on Mbpp/130 but failed the grader.

| Paired MBPP v0.2.0 comparison | Baseline | Candidate |
| --- | ---: | ---: |
| Original tests | 114/378 (30.16%) | 115/378 (30.42%) |
| MBPP+ | 87/378 (23.02%) | 88/378 (23.28%) |
| Submitted | 166 | 168 |

The scorer graded all 380 distinct task and source pairs once. Identical submissions share one grade. No regressions, timeouts or missing grades were recorded in this paired comparison. The [previous trial](operator-learning.md) reported 88 MBPP+ baseline passes. Comparing all 378 baseline source hashes found one different verdict on the same code for Mbpp/589. It passed both suites previously and passed only the original tests here. The cause is unknown. The paired gain of one is too small to infer a broad improvement.

**Targeted transfer was stronger.** I wrote [12 new prompts](../tools/growth_probes.py) after freezing the solver. The baseline solved 4 and the candidate solved 11. Each solution had to pass 24 additional generated inputs in the sandbox without changing its arguments. The candidate abstained when the sign of the first reading had to choose between two reductions. Both versions solved 7 of the 8 earlier controls with 20 inputs each. These tests probe related operations and share vocabulary with the solver.

**CPU timing.** Four fresh-process replays per revision alternated order on a shared AMD EPYC 9V74 host. Every replay reproduced the original prediction file byte for byte. Median wall time for all 164 prompts was 6.29 seconds before and 6.23 seconds after. Across the four runs, the median of the per-run median prompt latencies increased from 10.46 to 14.87 ms. Whole runs varied from 4.67 to 12.22 seconds, so these data do not establish a speedup. The loop includes session creation and serialization and excludes loading the dataset and running the grader.

The project suite passed all 269 tests, including the optional Docker tests.

## Evaluation protocol

Each revision received one fresh CPU session per prompt, with one response and a three-second deadline. The 164 prompts were matched by hash to HumanEval+ v0.1.10. The registered entry points agreed with the runner's submission decisions. Abstentions remain in every denominator. The original score requires passing the base tests. Plus requires passing both base and extra tests. The manifest pins every response before grading. EvalPlus 0.3.1 ran offline, using the same image for both revisions and both repetitions. Only the scorer reads the reference data and tests. The rootless Docker daemon reports no cgroup driver, so requested per-container resource limits may be unenforced.

### Reproduction

Use a clone with the two frozen revisions or clone the supplied Git bundle. From its root, follow the [setup for HumanEval+](humaneval-plus.md#replay-from-git-history) through the Docker build. This prepares a fresh `OUT`, a Python 3.12 environment `PY` with PyArrow, the public prompt cache, the pinned `official.jsonl`, and the grader image. Then run the following in the same shell.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
git worktree add --detach "$OUT/start" 02de544
git worktree add --detach "$OUT/candidate-engine" 696342c
"$PY" -B tools/plus_run.py "$OUT/start" "$OUT/baseline"
"$PY" -B tools/plus_run.py "$OUT/candidate-engine" "$OUT/candidate"
for arm in baseline candidate; do
  mkdir -p "$OUT/recheck/$arm"
  cp "$OUT/$arm/inference.json" "$OUT/$arm/"*.jsonl "$OUT/recheck/$arm/"
  for group in "$OUT" "$OUT/recheck"; do
    python3 -BS tools/plus_grade.py "$group/$arm" "$OUT/official.jsonl"
  done
done
"$PY" -B tools/plus_timing.py "$OUT/start" "$OUT/candidate-engine" "$OUT" > "$OUT/timing.json"
python3 -BS tools/growth_probes.py "$OUT/start" > "$OUT/probes-baseline.json"
python3 -BS tools/growth_probes.py "$OUT/candidate-engine" > "$OUT/probes-candidate.json"

mkdir -p "$OUT/transfer"
curl -fLsS --retry 2 https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz -o "$OUT/mb.gz"
gzip -cd "$OUT/mb.gz" > "$OUT/transfer/official.jsonl"
python3 -BS tools/mbpp_inputs.py project "$OUT/transfer/official.jsonl" "$OUT/transfer/public.jsonl"
for arm in baseline candidate; do
  python3 -BS tools/growth_report.py "$OUT" --mbpp-infer "$arm"
done
python3 -BS tools/growth_report.py "$OUT" --mbpp-grade
python3 -BS tools/growth_report.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```

To check the recorded scores offline, set `OUT` to the extracted evidence directory and run `python3 -BS tools/growth_report.py "$OUT"`. This checks the frozen prediction and trace hashes, matches the recorded grades and recomputes aggregate pass rates without running submitted code. The optional `transfer/previous-grades.json` is the earlier operator-learning grade log. It enables the historical comparison and has no effect on the paired scores.
