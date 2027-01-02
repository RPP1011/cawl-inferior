# Testing competing interpretations

Cawl can run different readings of the same request on the same inputs. It can show where they disagree, ask for a label and use that observation in the current session. The [table planner](../src/rulelab/planner.py) and the Python synthesizer share the [binder](../src/rulelab/binding.py), [verifier](../src/rulelab/verification.py) and [probe selection](../src/rulelab/discovery/review.py).

## Try two meanings

Install the [optional WordNet index](resources.md#build-and-audit-the-english-dictionary), run `python3 -BS src/solve.py` and send the first request.

```jsonl
{"world":{"observe":{"data":[{"v":4},{"v":-3},{"v":7},{"v":0}]},"relation":{"from":"data","fields":["v"],"goal":"number","intent":"Enumerate the values"}}}
```

The request asks for a number. The dictionary links *enumerate* to *count* and *number*. Those words are overloaded in the grammar. This gives Cawl two candidates, including a questionable reading as addition. It returns a null answer and two finalists. The generated `probe` contains a shorter input that makes the difference visible.

| Reading | Observed column `[4,-3,7,0]` | Probe `[2,-1]` |
|---|---:|---:|
| `size(arg1)` | 4 | 2 |
| `sum(arg1)` | 8 | 1 |

Now supply the expected value for the **probe**. Each element of `args` is one example column, in field order. The session retains the original table.

```jsonl
{"world":{"relation":{"from":"data","fields":["v"],"goal":"number","intent":"Enumerate the values","examples":[{"args":[[2,-1]],"expected":2}]}}}
```

The answer is **4**. Count matched the independent example and sum failed. Change the label to 1 in a fresh run and the answer becomes **8**. A label of 2 on `[1,1]` leaves both candidates open. The verifier records a match as `1`, a contradiction as `0` and a missing label or undefined calculation as `?`. A generated prediction never supplies a training label. A table request accepts up to 12 examples. Resend earlier examples when you need to constrain the current comparison with them.

### Learn and retract a phrase

Continue the count example in the same session.

```jsonl
{"world":{"relation":{"from":"data","fields":["v"],"goal":"number","intent":"Enumerate the values","examples":[{"args":[[5,1,3]],"expected":3},{"args":[[7]],"expected":1}]}}}
{"text":"Select operation from grammar_bindings where phrase = enumerate"}
{"world":{"relation":{"from":"data","fields":["v"],"goal":"number","intent":"Enumerate the values","examples":[{"args":[[7,4]],"expected":11}]}}}
{"text":"Select operation from grammar_bindings where phrase = enumerate"}
```

The first inspection returns `["size"]`. The counterexample retracts the binding and the last inspection returns `[]`. The [induction rule](../src/rulelab/relational/induction.py) requires at least three distinct inputs and two different outputs. The earlier inputs must already distinguish a winner. The last independent input checks it. Only a single proposed phrase with one typed input and comparable candidate programs qualifies. There is a limit of 32 lessons and 16 examples per lesson. Explicit teaching has priority. Resetting or starting a new session clears this evidence.

Table queries and Python requests both consult the session grammar. Inspect `grammar_evidence` for pending and withdrawn lessons, `grammar_bindings` for verified bindings and `synthesis_meanings` for proposals considered during program construction. [Tests](../tests/test_lexical_induction.py) cover transfer, ties, inconsistent labels, invalid inputs, session isolation and explicit overrides.

## Other kinds of ambiguity

Order and grouping work without a dictionary. For *Count pairs whose product is negative* on `[3,-1,2,6]`, unordered pairs give 3, ordered pairs give 6 and adjacent pairs give 2. Labeling the independent input `[1,-1,1]` with 4 picks ordered pairs.

```jsonl
{"world":{"observe":{"data":[{"v":3},{"v":-1},{"v":2},{"v":6}]},"relation":{"from":"data","fields":["v"],"goal":"number","intent":"Count pairs whose product is negative.","examples":[{"args":[[1,-1,1]],"expected":4}]}}}
```

Similarly, *Running maximum running sum* has two possible orders. On `[3,-1]`, a running maximum followed by a running sum gives `[3,6]`. Reversing the operations gives `[3,3]`. [Python examples](interpretations.md) can resolve the same choices.

## What the dictionary contributes

WordNet is Princeton's English lexical database. Its groups of words sharing a sense are called synsets. The [lexical reader](../src/rulelab/relational/lexical.py) considers uncovered spans of up to six words and matches noun or verb synsets to existing grammar entries. It tries at most three distinct phrases, twelve senses per span and eight combinations. Each candidate goes through a temporary grammar and ordinary typed binding. A noun or verb definition can also supply a complete numerical expression. For example, *expected value* yields `/(sum(arg1), size(arg1))`. The [arithmetic reader](../src/rulelab/flow/infix.py) handles a single binary link between two expressions over the same input. Dictionary text never executes as code.

A single weak synonym needs example support. Incomplete table instructions can produce abstentions, even when a familiar word suggests a calculation. For example, *count inversions* requires an operation on pairs. Returning the length would silently discard *inversions*. When every optional reading of a Python request contradicts its examples, ordinary bounded discovery can resume. This restored a submission lost during development on Mbpp/398. Unresolved ties and explicit requirements are preserved.

## Measurements

[Paired results](../benchmarks/senses/results.json) · [Individual diagnostic predictions](../benchmarks/senses/examples.json)

| Stage | Aliases | Definitions and arithmetic | Correct abstentions | HumanEval+ | Raw MBPP+ |
|---|---:|---:|---:|---:|---:|
| Previous dictionary audit | 1/8 | 0/6 | 4/7 | 89/164 | 98/378 |
| Synonym proposals | 8/8 | 0/6 | 4/7 | 89/164 | 98/378 |
| Definition reading | 8/8 | 6/6 | 5/7 | 89/164 | 98/378 |
| Combined verifier and session learning | 8/8 | 6/6 | 7/7 | 89/164 | 98/378 |

The [21 diagnostics](../tools/sense_probes.py) were written before implementation and used during development. Each must work on all four columns in independent sessions without labels. One question exercises a dictionary definition directly and five exercise arithmetic descriptions. These targeted checks measure the intended behavior. They give no estimate of performance on unseen prose.

All four revisions generated fresh predictions with the dictionary installed. The files were byte-identical to those graded in the [previous trial](typed-binding.md). We reused the pinned EvalPlus grades after checking every task and solution hash. The 119 HumanEval and 170 MBPP submissions all replayed against their public evidence. The 80 existing table queries held at 75 correct and five abstentions. All four revisions passed 8/8 order and 18/18 layout contrasts in this run.

**Why didn't program accuracy improve?** On the final revision, 20 HumanEval prompts and 28 MBPP prompts generated 64 dictionary proposals. Unresolved surrounding text blocked 58, and type or binding checks rejected five. Only one reached verification. For *aggregate* on Mbpp/299, the reading `flatten` could not produce a defined result on the example. Each benchmark prompt starts a fresh session, so no example from one task can teach another.

## Reproduce

Follow the [dataset and grader setup](rulelab-discovery.md#reproduce). Set `DATA` to the directory with the pinned WordNet archive, `PY` to a Python interpreter with PyArrow and `OUT` to a fresh absolute output directory with `official.jsonl` and `mbpp/official.jsonl`. The following commands include a fresh isolated grade.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
for arm in before synonyms definitions refined
do
    revision=$(python3 -BS -c 'from sense_trial import REVISIONS; import sys; print(REVISIONS[sys.argv[1]])' "$arm")
    git worktree add --detach "$OUT/$arm-engine" "$revision"
    python3 -B "$OUT/$arm-engine/tools/resources.py" dictionary "$DATA"
    python3 -BS tools/sense_probes.py "$OUT/$arm-engine" > "$OUT/$arm-senses.json"
    python3 -BS tools/sense_trial.py "$OUT" --probe "$arm"
    "$PY" -B tools/sense_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/sense_trial.py "$OUT" --infer mbpp "$arm"
done
"$PY" -B tools/sense_trial.py "$OUT" --replay refined > "$OUT/refined-replay.json"
python3 -BS tools/sense_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/sense_trial.py "$OUT" --grade-mbpp
python3 -BS tools/sense_trial.py "$OUT" --contrasts > "$OUT/contrasts.json"
python3 -BS tools/sense_trial.py "$OUT" > "$OUT/results.json"
```
