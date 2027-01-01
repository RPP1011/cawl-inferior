# How far to prune Cawl's program search

**Keep two to four distinct programs active per question and retain the others for new evidence.** Four leaves more opportunities to find useful disagreements. Two is the most aggressive setting that preserved the same example coverage as four in this trial. The setting is opt-in. The [replay](../benchmarks/obligations/beam-summary.json) covers 164 HumanEval and 378 raw MBPP prompts.

| Working set per prompt | Active programs | Possible pairs within prompts | Public example coverage |
| --- | ---: | ---: | ---: |
| Original review | 823 | 2,564 | 52/52 |
| Group, at most 16 | 531 | 630 | 51/52 |
| At most 8 | 524 | 559 | 51/52 |
| At most 4 | 473 | 313 | 51/52 |
| At most 2 | 383 | 95 | 51/52 |
| At most 1 | 288 | 0 | 50/52 |

The [CPU timing run](../benchmarks/obligations/cost.json) alternated request order over two complete sweeps, each with a fresh session per prompt and up to eight passes. Mean process time per request was **12.44 ms** with all candidates, **12.18 ms** at width four and **12.67 ms** at width two. The difference between four and all changed sign across sweeps. There is no reliable speed gain here. A larger saving would require eliminating invalid partial programs before evaluating every candidate on the probe set.

The first two columns total all reviewed full prompts. A pair is one pair of candidates for one request. These are counts of potential comparisons. The final column uses a separate HumanEval control. We passed only the first parsed example to search and left the public description intact. Of 105 reviewed requests with further examples, 52 contained at least one retained evaluator that matched every additional observation. The column measures whether any such evaluator was still active, regardless of which one won. The other 53 have no such program in the original reviewed set. Evaluator errors or out-of-budget returns do not count as matches. This is a diagnostic on public examples.

HumanEval/18 illustrates the cost of grouping. Counting a matching character and checking for a substring at each starting position agreed on the available probes. Only the latter fit both remaining examples. The latter was in reserve even at width 16. In a separate replay the [same transition](../src/rulelab/discovery/loop.py) received the remaining public observations as evidence after all working sets were frozen. It reactivated the useful alternative at width four, restoring 52/52. This simulated a later observation. Neither that observation nor the replay result entered the scored answer.

## One shared update

Run `python3 -BS src/solve.py` and submit the following JSON lines in one session.

```jsonl
{"text":"def f(xs):\n    \"\"\"Is any running total negative?\n    f([1,-2]) == True\n    \"\"\"","passes":8,"beam":4}
{"text":"Select inputs from synthesis_rounds"}
{"text":"Select body from synthesis_hypotheses where status = active"}
{"text":"Select prediction from synthesis_votes where step = 1"}
{"text":"def f(xs):\n    \"\"\"Return the maximum or sum.\n    f([1,1,-1]) == 1\n    \"\"\"","passes":4,"beam":2,"invariant":"additive"}
```

The recurrent state is a set of live programs, pairs with no known difference and inputs already considered. The same symbolic update selects the next available input that exposes the most contract violations, then the most new differences. It stops at a fixed point, full separation, exhaustion of candidates or the requested limit of one to eight passes. The program grammar stays fixed. There are no neural weights, recursive model calls or votes used as truth.

- [Review](../src/rulelab/discovery/review.py) keeps up to 16 hypotheses for inspection. It samples up to 12 fresh inputs. Fixed local evaluators produce predictions while their grammar bindings are valid. Later passes use those cached predictions. This limits the search to the available probes and hypotheses.
- With `beam`, the current choice is first. A known omitted step, agreement on all available probes with at least two defined predictions, or the capacity limit can put a program in reserve. The status and representative are queryable. An undefined result alone cannot disprove a hypothesis. The cap applies after generation and prediction.
- With `invariant`, the caller asserts a property of small single-sequence inputs. `additive` means concatenating inputs adds their integer answers. `permutation` preserves the answer under rearrangement. `prefix` requires a length-preserving transformation whose output prefix depends only on the matching input prefix. Cawl derives up to 12 examples from observations, records the parent indices, and checks the reserve too. An inconsistent declaration can invalidate a correct program. Without a supplied law, synthetic inputs are unlabeled.
- The running total example has 16 programs before pruning. With no beam, successive rounds leave 56, 29, 18 and 15 of the original 120 pairs unresolved. In the additive example, concatenating the given sequence with itself requires 2. A maximum of 1 fails this check.

[One versus eight passes](../benchmarks/obligations/loop-summary.json) separated 205 versus 246 of 568 HumanEval pairs and 1,114 versus 1,304 of 1,996 MBPP pairs. Extra passes separated more pairs on 41 prompts. Neither run had extra labels. The full replies on all 542 prompts matched the frozen candidate. The four-program replay also matched all replies. The default path leaves recurrence off.

## Where the score changed

| Frozen engine | HumanEval | HumanEval+ | HumanEval+ with at most one example | MBPP | MBPP+ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline `79d4403` | 89 | 84 | 56 | 120 | 94 |
| Keep alternatives `4233564` | 89 | 84 | 56 | 120 | 94 |
| Required operations and state `b222f37` | 92 | 86 | 58 | 120 | 94 |
| Mixed examples and target selection `a18d3ac` | 93 | 87 | 59 | 120 | 94 |
| Total tasks | 164 | 164 | 164 | 378 | 378 |

[Paired results](../benchmarks/obligations/results.json) use EvalPlus 0.3.1, HumanEval+ v0.1.10 and MBPP+ v0.2.0. We froze one reply per prompt, including abstentions, before the offline grader pooled identical task and program pairs. The two HumanEval conditions used 241 distinct pairs together and MBPP used 378. No inference errors, grader timeouts or lost passes occurred. Familiar compositions stayed at 63/63 and rewordings at 12/18 on both repeats. Earlier failures influenced the design, so the public benchmarks are development data. The solver has no benchmark-ID dispatch.

On HumanEval/3, the phrase “balance” supplies a running sum. On `[2, -1]` the intermediate states are 2 and 1, so a negative individual change gives the wrong interpretation. HumanEval/122 combines a prefix, an upper bound on digit count and summation. HumanEval/10 now selects the documented unfinished function after a helper. These three passed the extended suite. HumanEval/151 gained a base pass only. The model still submitted only 173 of 378 MBPP answers and changed none of them.

The [numeric grammar](../src/rulelab/flow/binder.py) learns phrase associations from [nine authored demonstrations](../src/rulelab/flow/flow_lessons.json). The operator library, roles, composition order, scope and negation rules are programmed. A plan must fit all observed examples before it can replace an earlier choice. Unknown words may still be missed and a matched interpretation can be incomplete.

## Beyond Python

[Controlled transfer](../benchmarks/obligations/transfer.json) tested 12 authored instructions on tables and Python with 24 new inputs each. The baseline solved two in Python and zero in both settings. The candidate solved ten in both with identical obligations. Two unfamiliar descriptions about stock and elevation failed. The sample was written to test these capabilities and is small.

[JavaScript source analysis](javascript-source.md) shares its static tables with Python. A separate [rendering test](../benchmarks/obligations/parity.json) requested the same numeric plan in both output languages. For the ten supported requests, generated Python and JavaScript matched an independent reference on 250/250 inputs including the empty list. Two unsupported requests produced no paired programs. The JavaScript emitter requires dense arrays of safe integers with safe intermediate arithmetic. Rendering and source reading cover different subsets. This does not establish that the source reader can parse the emitted programs.

```json
{"world":{"observe":{"meter":[{"v":2},{"v":-1}]},"relation":{"from":"meter","fields":["v"],"goal":"flag","intent":"Is any running total negative?","render":"javascript"}}}
```

Use `"render":"python"` to inspect the other implementation. Both responses include the same intermediate states. The [HTML study](html-world.md) tests a separate path for joining labels and image geometry.

## Reproduction

Use the data, Python environment and offline Docker images from [the prior evaluation](semantic-goals.md#reproduce-the-study). Place the pinned public MBPP projection and official release in `$OUT/mbpp/`. Start with a new output directory and the repository root. The JavaScript execution check uses Node 24 on closed, locally authored fixtures.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
for pair in baseline:79d4403 frontier:4233564 flow:b222f37 candidate:a18d3ac loop:199ad03 beam:40f3301; do
  git worktree add --detach "$OUT/${pair%:*}-engine" "${pair#*:}"
done
for suite in mbpp he first; do
  for arm in baseline frontier flow candidate; do
    "$PY" -B tools/obligation_trial.py "$OUT" --generate "$suite" "$arm"
  done
done
python3 -BS tools/obligation_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/obligation_trial.py "$OUT" --grade-mbpp
for name in probes probes-confirm; do
  python3 -BS tools/obligation_trial.py "$OUT" --probes > "$OUT/$name.json"
done
python3 -BS tools/obligation_trial.py "$OUT" > "$OUT/results.json"
python3 -BS tools/obligation_transfer.py "$OUT" > "$OUT/transfer.json"
python3 -BS tools/flow_parity.py > "$OUT/parity.json"
"$PY" -B tools/loop_trial.py "$OUT" --generate
python3 -BS tools/loop_trial.py "$OUT" > "$OUT/loop-summary.json"
"$PY" -B tools/beam_trial.py "$OUT" --generate > "$OUT/beam.json"
python3 -BS tools/beam_trial.py "$OUT" > "$OUT/beam-summary.json"
"$PY" -B tools/beam_cost.py "$OUT" > "$OUT/cost.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```
