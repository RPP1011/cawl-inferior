# Why the HumanEval gain transferred poorly to MBPP+

**Cawl relied heavily on multiple examples to narrow the search. Its shared world could check a proposed program, but often had no program to check.** Both effects show up in a replay of the [original comparison](humaneval-growth.md). Every one of the 542 candidate replies, routes and final traces matched the saved run. The solver and learned weights stayed frozen.

## Test the role of examples

All 354 MBPP requests the parser recognized yielded one example each. Of 164 HumanEval requests, 117 yielded at least two. Seventeen of the 19 new HumanEval+ passes had multiple parsed examples.

I reran both revisions with only the first parsed example passed to the search. Prompts, signatures, descriptive cues and routing stayed the same. Requests without examples still had none. EvalPlus graded the four sets together, once for each of 241 distinct task and program pairs. Every original verdict reproduced. No timeouts or inference errors occurred.

| HumanEval+ condition | Before | After | Net gain |
| --- | ---: | ---: | ---: |
| All parsed examples | 65/164 | 84/164 | +19 |
| At most one parsed example | 49/164 | 56/164 | +7 |

**Twelve of the 19 new passes disappeared.** Ten became wrong submissions and two became abstentions. On HumanEval/161, the first example made reversing the string look sufficient. Additional examples required a branch that swaps case if any letter is present. On the original HumanEval tests the corresponding comparison was 70 → 89 versus 53 → 60.

This isolates sensitivity to parsed examples on HumanEval. It cannot tell us how many MBPP+ tasks would pass with more examples. The datasets differ in task mix, wording and signatures. The earlier development work also used HumanEval abstentions to choose new operations. Both benchmarks had already been studied.

## Where the 290 MBPP+ misses occurred

| Last outcome | Tasks | Evidence |
| --- | ---: | --- |
| No parsed request | 24 | Examples include assertions wrapped in `set` or `math.isclose`. |
| Parsed, no world plan checked | 156 | The grammar supplied no answer. None of the three world stages sent a candidate to verification. |
| Checked plans, none fit | 27 | Every checked plan failed the public example. |
| Tied best plans | 3 | Multiple plans explained the example equally well. |
| Submitted, failed original tests | 53 | A Python function was emitted but failed at least one base check. |
| Passed original tests only | 27 | The extended tests exposed a failure. |

These rows are disjoint. The remaining 88 tasks passed both suites. A missing world plan does **not** imply no computation. On 151 of those 156 requests, the earlier grammar offered at least one expression to its own scoring routine.

The new composition stage runs late. Of 212 previous MBPP abstentions, 24 never reached it. On the other 188, it generated no complete plan on 169, found no match on 14, tied on three, and selected two. One passed. On HumanEval it selected 17 plans, all of which passed. The other two gains came through the earlier grammar.

All 79 previous MBPP submissions that failed either suite were unchanged. Running composition separately on those requests produced only four unique selections, three unresolved ties, ten searches with no fit and 62 empty searches. These alternatives were ungraded. Moving the new stage earlier would leave most of the gap intact.

## Read the traces

* **Mbpp/723 and Mbpp/142.** Cawl found one plan for two lists, `align / x == y / sum(@)`. It passed both suites. With three lists the parser recovered all three arguments and one example. The shared world received zero plans. The [alignment generator](../src/rulelab/discovery/pairs.py) explicitly stops beyond two inputs. The relation “all values at this position agree” has no general representation there.
* **Mbpp/90.** The ranker checked `length / argmax`, which returns a word. The example requires the integer 7. A separate scan of the existing key catalog found `length / highest`, which returns that integer. Changing “the length of the longest word” to “the maximum length among the words” elicited `max(len(x) for x in a)`. The return type can help choose between an object and its measured property.
* **Mbpp/257.** Eight coordinate plans satisfied `(10,20) → (20,10)`, including a swap and a descending sort. Adding `(8,3) → (3,8)` left only `(b,a)`. The prompt already specified the order, but the scoring gave those words insufficient influence.
* **Mbpp/64.** Of ten learned candidates, two matched. “Value” gave the magnitude operation extra weight. Cawl sorted by `abs(x[1])` instead of the signed field. Positive example scores concealed the difference. For scores −8 and 1, sorting by magnitude puts 1 first.
* **Mbpp/74.** The two plans checked equality between raw items in corresponding positions. The example pairs colors with letters. Cawl needed to compare which positions repeat within each list. Matching values and matching repetition patterns are distinct relations.

The reworded and additional examples were separate, ungraded probes. Removing language filters from the existing key catalog found at least one public-example match on just three of 210 abstentions. One was a coincidental numerical fit. Widening that catalog's search alone offers little coverage.

## What to test next

1. Represent variable numbers of aligned inputs, same-position equality, repeated-value groups, and projections as typed relations. Check these on unseen list counts and renamed inputs.
2. Carry expected output type and role into planning. Distinguish an item, its index and its measured value before ranking. Let the grammar and learned ranker propose alternatives to a shared verifier.
3. Preserve ambiguity when evidence is incomplete. Use the description to distinguish hypotheses, or ask for an example where they disagree. A generated input can expose disagreement. It cannot supply the correct answer on its own.

Measure the next change on a preselected independent one-example suite. Track empty searches, incorrect submissions and extended-test passes together. Avoid using the cases above as training data or as a fresh holdout.

## Reproduce

The [summary data](../benchmarks/transfer-diagnosis/results.json) contain the counts and paired comparisons. For a new run, first follow the [HumanEval growth setup](humaneval-growth.md#reproduction). Use its `OUT` directory and Python environment. No changes to either solver worktree are required.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
DIAG=$(mktemp -d)
for arm in baseline candidate; do
  "$PY" -B tools/growth_ablation.py "$OUT" "$DIAG/one" --infer "$arm"
done
"$PY" -B tools/growth_trace.py "$OUT" "$OUT/transfer/public.jsonl" "$DIAG/replay.json"
python3 -BS tools/growth_ablation.py "$OUT" "$DIAG/one" --grade "$OUT/official.jsonl"
python3 -BS tools/growth_breakdown.py "$OUT" "$DIAG" --html "$DIAG/explorer.html" > "$DIAG/results.json"
```

To check the saved data offline, run `python3 -BS tools/growth_breakdown.py frozen diagnostic --html explorer.html` from the extracted diagnosis archive. The report reads frozen trace and submission hashes, the diagnostic replay and recorded grades. It does not execute submitted code.
