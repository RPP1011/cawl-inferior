# Learning how to rank Python programs

**Learned guidance added one MBPP+ solve, from 87 to 88 of 378, with no lost passes.** Recognizing requests written as Python assertions accounted for the other 87 solves on raw prompts. There was no change on HumanEval+. Both benchmarks had been studied earlier. The gain on the public suites is too small to conclude that the policy generalizes broadly.

| Run on original prompts | Submitted | Abstained | Passed base | Passed base and extra |
| --- | ---: | ---: | ---: | ---: |
| MBPP, previous solver | 0 | 378 | 0 | 0 |
| MBPP, new parser only | 164 | 214 | 112 | 87 (23.02%) |
| MBPP, uniform search | 164 | 214 | 112 | 87 (23.02%) |
| MBPP, learned search | 166 | 212 | 114 | 88 (23.28%) |
| HumanEval, all four configurations | 111 | 53 | 70 | 65 (39.63%) |

With the earlier external signature adapter, the previous solver passed 87/378 and the learned version passed 88/378. That isolates the same single gain. The two versions submitted 169 and 171 functions respectively. All grades were complete, with zero inference errors and zero reported timeouts. The full [paired results](../benchmarks/operator-learning/results.json) include hashes and gains and losses for each control.

On the [20 targeted composition tests](../benchmarks/operator-learning/transfer.json), disabled and uniform search each solved 10 tasks. Learned search solved 18. It still missed choosing a row with the smallest sum and ordering by distance from ten. None of those cases was used to adjust the frozen policy.

### Two decisions in the trace

* **Mbpp/12 passed both suites.** The old program sorted rows directly. The term “sum” favored the sum projection and “ascending”, “order” and “sort” favored ascending sort. Cawl selected `sorted(a, key=lambda x: sum(x))`. The new key changes the order when the first value and row total disagree.
* **Mbpp/64 passed base only.** Two paths matched the public demonstration. “Second” favored the right field, but “value” also favored taking its magnitude. The chosen `abs(x[1])` is wrong for signed ordering. For instance, −8 belongs before 1, while sorting by magnitude places 1 first. This counterexample illustrates the problem independently of any private grader input.

The [recorded traces](../benchmarks/operator-learning/traces.json) show which terms contributed and which programs passed the example check. These two cases illustrate both the value and the risk of re-ranking programs using a small vocabulary of demonstrations.

On the raw MBPP run, the new layer checked 182 programs and selected seven. Five changed the submitted source. Uniform search checked 720 programs and selected none. Whole-loop CPU-host elapsed times were 1.57 seconds with the new layer disabled, 1.64 with uniform weights and 2.04 with learned guidance. They are single-run timings, including serialization. The two pooled grades took 253.40 seconds for MBPP and 85.79 seconds for HumanEval.

## What's learned

The [operator catalog](../src/rulelab/discovery/keys.py) defines 15 transformations and eight ways to use their results. A path applies one or two transformations to each item, then selects, sorts, maps or reduces. The candidate interpreter evaluates bounded literal values. It never runs Python supplied in the request.

The [policy](../src/rulelab/discovery/ranking.py) fits once per process from [28 small, hand-authored demonstrations](../src/rulelab/discovery/operator_lessons.json). Each supplies phrases, inputs and expected outputs. No operator names are supplied as answers. It tries every applicable catalog entry for that role and records success and failure, including incompatible operations. These 364 trials identify 20 transformation demonstrations and eight finishing demonstrations. A lesson is rejected unless exactly one operation fits.

* For each word and adjacent word pair, Cawl estimates how much more often it occurs with successful executions than unsuccessful ones. The log likelihood ratio uses a half-count for smoothing. The model retains positive associations and adds a smoothed log success prior for the input shape.
* Search enumerates paths from observed types. In learned mode, each step needs language support. Each word or pair contributes at most once. The path scores are normalized by softmax before checking expected outputs. These probabilities are relative search preferences. They are **not calibrated probabilities of passing tests**.
* The system checks at most 24 of these paths against all parsed examples, stores the results in `synthesis_plans` and queries the shared world for a unique highest-scoring exact match. To replace an existing grammar answer, the top path must have more than half the search probability and match every public example. Earlier verified world plans and unresolved ties retain their existing behavior.
* Explicit grammar rules, regex cues, parsing, type checks, operation definitions, and these search limits remain hand-written. The model learns preferences over this vocabulary. It does not invent arbitrary new Python operations, learn from hidden grades, or treat its own answers as supervision.

## Teach two words in a session

Start `python3 -BS src/solve.py` and paste these lines in order. The first lesson identifies a projection by trying all 15 transformations. The second uses a key vector to teach an operation on whole records.

```json
{"teach_operator":{"phrase":"dax","items":[[2,7,1],[9,3,5]],"expected":[7,3]}}
{"teach_operator":{"phrase":"wug","items":["b","c","a"],"keys":[7,2,6],"expected":["c","a","b"]}}
{"text":"def f(a):\n    \"\"\"Wug by dax.\n    f([(2,9),(3,5),(0,8)]) == [(3,5),(0,8),(2,9)]\n    \"\"\""}
{"text":"Select operation from operator_history"}
{"text":"Select steps from synthesis_plans where matched = 1"}
```

The session learns `field1` and `ascending`. Cawl then writes `return sorted(a, key=lambda x: x[1])`. The trace shows the terms, learned priors, proposed path, public example matches and selection query. Lessons are local to this session, capped at 64 and cleared by reset. The first request to teach an operation copies the default model. An ambiguous or invalid lesson leaves the previous revision intact.

## Comparison design

The [frozen trial](../tools/operator_trial.py) uses `ab911de` for the previous solver and `25e3deb` for the new one. The later teaching revision `95de1b7` was replayed in fresh sessions. The audit compares every prediction and all trace fields except timing. Each prompt receives one fresh CPU session with a three-second deadline. Every task stays in the denominator. Invalid Python and missing requested functions count as abstentions.

* **Frozen** uses the original unmodified prompt and previous engine.
* **Disabled** adds support for inferring a header from a literal assertion or doctest in chat but disables the new projection search.
* **Uniform** enables the new paths with equal scores and fixed enumeration order, retaining the same cap and ambiguity checks. Since equal scores seldom give a unique choice, this measures the whole learned search policy, including candidate filtering and order.
* **Learned** uses the same parser and operations with learned guidance. The two **adapted** arms use the earlier external [MBPP+ signature adapter](mbpp-plus.md) to control for the parser change separately. The in-chat parser is more conservative and requires a parseable example.

MBPP+ and HumanEval+ are previously studied public suites. Neither was input to training. Their earlier results informed the choice of operations, so this is a development comparison. Full upstream EvalPlus 0.3.1 grades each distinct task and source once across all arms using the same tests. Plus requires passing base and extended tests. Identical submissions share the same status. The scorer runs offline in disposable containers. The host's rootless Docker daemon reports no cgroup driver, so requested container CPU and memory limits cannot be assumed enforced.

The targeted tests were authored after freezing the engine to check new combinations of the taught primitives. Each prompt contains one example. A solution must pass 24 generated inputs without changing its input in Cawl's isolated sandbox. These tests share vocabulary with training and do not establish broad transfer to unrelated tasks.

## Reproduce

Start in a Git clone with the listed revisions. Follow the [MBPP+ setup](mbpp-plus.md) to prepare the `cawl-evalplus:0.3.1` Docker image and the [HumanEval+ setup](humaneval-plus.md) to install PyArrow and cache the pinned public prompts. Use Python 3.12 with PyArrow for `PY`. The two official reference datasets enter the grader only after inference, apart from the whitelisted public MBPP+ projection.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
PY=python3.12
OUT=$(mktemp -d)
git worktree add --detach "$OUT/start" ab911de
git worktree add --detach "$OUT/engine" 25e3deb
mkdir "$OUT/replay"
git worktree add --detach "$OUT/replay/engine" 95de1b7
curl -fLsS --retry 2 https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz -o "$OUT/mb.gz"
curl -fLsS --retry 2 https://github.com/evalplus/humanevalplus_release/releases/download/v0.1.10/HumanEvalPlus.jsonl.gz -o "$OUT/he.gz"
gzip -cd "$OUT/mb.gz" > "$OUT/mb.jsonl"
gzip -cd "$OUT/he.gz" > "$OUT/he.jsonl"
"$PY" -BS tools/mbpp_inputs.py project "$OUT/mb.jsonl" "$OUT/public.jsonl"
cp "$OUT/public.jsonl" "$OUT/replay/"
for dataset in mbpp humaneval; do
  "$PY" -B tools/operator_trial.py "$OUT" "$dataset"
  for arm in disabled uniform learned; do
    "$PY" -B tools/operator_trial.py "$OUT/replay" "$dataset" --arm "$arm"
  done
done
"$PY" -B tools/operator_trial.py "$OUT/replay" mbpp --arm adapted-learned
"$PY" -BS tools/operator_trial.py "$OUT" mbpp --grade "$OUT/mb.jsonl"
"$PY" -BS tools/operator_trial.py "$OUT" humaneval --grade "$OUT/he.jsonl"
"$PY" -BS tools/operator_report.py "$OUT"
"$PY" -BS tools/operator_transfer.py "$OUT/engine"
CAWL_DOCKER_TESTS=1 "$PY" -BS -m unittest discover -s tests -v
```

For an offline audit of the supplied evidence bundle, use `python3 -BS tools/operator_report.py .` in its extracted directory. This reads recorded statuses and hashes without executing submissions.
