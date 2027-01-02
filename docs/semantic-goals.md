# Checking what a program counts

**Cawl solved one additional MBPP+ task and lost no passes.** The gain came from Mbpp/564, the development example that motivated this change. HumanEval predictions were identical. On separate probes, Cawl recombined familiar words accurately but failed every reworded request.

| One attempt per prompt | Before | After |
| --- | ---: | ---: |
| MBPP | 119/378 | 120/378 |
| MBPP+ | 93/378 (24.60%) | 94/378 (24.87%) |
| HumanEval | 89/164 | 89/164 |
| HumanEval+ | 84/164 | 84/164 |
| HumanEval+ with at most one parsed example | 56/164 | 56/164 |
| Grouping compositions | 2/63 | 63/63 |
| Reworded count prompts | 0/18 | 0/18 |

[Paired scores and changed plans](../benchmarks/semantic-goals/results.json) compare `71d6983` with `2fc0848`. The [previous study](typed-relations.md) reported 92 MBPP+ passes. The unchanged Mbpp/589 program failed the extended tests in that run and passed in both current gradings. Baseline predictions reproduced the previous files byte for byte. Only the paired increase of one is attributable to this change.

Three MBPP submissions changed. Mbpp/564 passed both suites. On Mbpp/103 and Mbpp/801 Cawl now abstains after previously submitting wrong programs. Coverage fell from 175 to 173 submissions. An intermediate build, `36576a7`, also withdrew a correct answer on Mbpp/766. Its trace showed a recognized grouping and no action. The final build allows a sequence goal to return the constructed rows directly, restoring the original answer. This decision used the prediction difference before grading. The final comparison includes the full denominator.

## The MBPP/564 trace

The public example gives `[1, 2, 1]`, a second argument of `3` and the expected count `2`. The request specifies unordered pairs of unequal elements. A single example leaves many possibilities open.

1. The grammar binds “unordered” to combinations of positions and “pairs” to a width of two. It learned those properties separately. The grouping lessons pair “unordered” with triples and quadruples. The word “pairs” occurs with other layouts.
2. Cawl binds the list as the source. It hypothesizes that the other input gives the list length, and checks this against every example. The prompt alone leaves that role uncertain. Rendered code uses the corresponding prefix. Behavior for inconsistent lengths is unverified.
3. The three index pairs produce `(1, 2)`, `(1, 1)` and `(2, 1)`. The distinctness predicate gives `[True, False, True]`. Counting the flags gives 2. Repeated values can contribute through multiple positions.
4. Six typed plans were checked. Both `stack / size` and `input 1 / combinations 2 / map distinct / sum` returned 2. The first plan counts arguments and omits the required domain and predicate. Only the second survived the world query.

The old answer returned 2 on every input. It passed one of ten new checks. The new function passed all ten, including empty, singleton, uniform and repeated-value inputs. Adding one of three extra examples to the original prompt changed the old program each time. The new program stayed byte-identical. The extra examples and checks were separate diagnostics and were never passed to the official benchmark run.

## What was learned

[Six contrastive demonstrations](../src/rulelab/relational/relation_lessons.json) teach [width and layout](../src/rulelab/relational/domains.py) by finding attributes shared across a word's uses. A separate demonstration grounds inequality in the existing distinctness operator. The set of operations, role constraints, unknown-condition checks and rendering rules are hand-written. No ID, function name, reference solution or benchmark-specific phrase selects an operation.

The [goal checker](../src/rulelab/relational/goals.py) applies to explicit groupings with both a recognized width and a layout. It runs before short Python expressions can claim an accidental match. Unresolved roles or unsupported conditions can lead to abstention. Other requests continue through the previous pipeline. The typed relation stage now also rejects counting a fixed argument stack and using a flag-only sense of “count” to sum numbers. These checks do not protect every older synthesis route.

The same typed operations run over [world columns](../src/shared_world.py) and [Python examples](../src/rulelab/planner.py). Python generation keeps example values in the verifier. Selection requires a unique top-scoring candidate with both full example coverage and semantic eligibility. The interpreter caps group expansion at 2,048 rows per observation. Generated predicate counts stream through the groups, but the number of groups can still grow rapidly with input size.

Run `python3 -BS src/solve.py` and enter one request per line.

```json
{"world":{"observe":{"log":[{"label":"x"},{"label":"x"},{"label":"y"},{"label":"y"}]},"relation":{"from":"log","fields":["label"],"goal":"number","intent":"Count adjacent equal pairs"}}}
{"text":"def survey(labels):\n    \"\"\"Count adjacent equal pairs.\n    survey(['a','b','b','a']) == 1\n    \"\"\""}
{"text":"Select layout from synthesis_goals"}
{"text":"Select steps from synthesis_plans where semantic = true"}
```

The table answer is 2. The synthesis trace shows the same plan, `input 1 / windows 2 / map agree / sum`. The goal table records the input, layout, width, length hypothesis, predicate, action, evidence and unresolved roles. The plans table separates example matches from semantic eligibility and records why each hypothesis fell short.

## What transferred

The [synthetic test](../tools/semantic_probes.py) crosses three layouts, three widths and seven operations. Every prompt uses the same function name and one example. Each program must pass all 20 further inputs, including repeated values, empty lists and text labels. The oracle enumerates index vectors independently. The sandbox checks for mutation and serializes tuples as arrays. These tasks deliberately exercise the new vocabulary. They measure recombination within that vocabulary.

On 18 paired count requests we replaced the layout cue with a short separate instruction such as “Use neighboring positions only” or “Ignore order”. Both versions scored **0/18**. Cawl could combine known concepts but routinely missed equivalent wording. Neither synthetic suite establishes performance on unseen natural-language tasks.

An initial trial recorded four execution errors across three candidate compositions, giving 60/63. Two further runs reused one result per distinct program and input within each run. Both gave 63/63 for the candidate and 2/63 for the baseline. Two calls on one incorrect arithmetic program timed out in the repeat. The affected tasks already failed on other inputs. All solve sets were identical between the paired runs.

## Reproduce the study

The model had already been developed using these public benchmarks. This is a regression test. Inference used one fresh CPU session per prompt, a three-second deadline, raw MBPP prompts and no external signature adapter. Grader inputs were kept separate. EvalPlus 0.3.1 evaluated 381 unique task and program pairs for MBPP+ v0.2.0 and 219 for HumanEval+ v0.1.10 including the first-example condition. Identical submissions for a task shared one grade. Both grading runs agreed on all shared pairs. There were no reported official timeouts, missing grades or inference errors. Offline Docker containers used a rootless host reporting no cgroup driver. All 292 project tests passed with the optional Docker tests enabled.

Follow the [HumanEval+ setup](humaneval-plus.md#replay-from-git-history) through the Docker build. Use a fresh `OUT` directory, the public prompt cache, the HumanEval+ reference file at `$OUT/official.jsonl` and a Python 3.12 environment `PY` with PyArrow. Use a Git checkout with both commits.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
git worktree add --detach "$OUT/baseline-engine" 71d6983
git worktree add --detach "$OUT/candidate-engine" 2fc0848
mkdir -p "$OUT/mbpp"
curl -fLsS --retry 2 https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz -o "$OUT/mb.gz"
gzip -cd "$OUT/mb.gz" > "$OUT/mbpp/official.jsonl"
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
for suite in mbpp he first; do
  for arm in baseline candidate; do
    "$PY" -B tools/semantic_trial.py "$OUT" --generate "$suite" "$arm"
  done
done
python3 -BS tools/semantic_trial.py "$OUT" --grade-mbpp
python3 -BS tools/semantic_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/semantic_probes.py "$OUT" > "$OUT/probes.json"
python3 -BS tools/semantic_probes.py "$OUT" > "$OUT/probes-confirm.json"
python3 -BS tools/semantic_trial.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```

To audit the evidence archive offline, run `python3 -BS tools/semantic_trial.py .` from the extracted directory. It recomputes the paired results and checks probe records without executing any generated programs.
